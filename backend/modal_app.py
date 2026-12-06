"""nlp.az sentiment backend on Modal: Qwen3-8B + neutral-aware v2 adapter (AzSST run E_aug_wce), served exactly as it was evaluated.

Inference recipe (identical to AzSST_neutral_v2/gpu/nv2_train.py + nv2_select.py, frozen config E_aug_wce+cal):
  * Qwen/Qwen3-8B, 4-bit NF4 + double quant, bf16 compute, LoRA adapter E_aug_wce (directory hash checked at start-up)
  * PROMPT_THREE in the Qwen chat template, enable_thinking=False, left padding/truncation, max_length 256
  * scores = logits of the tokens "0", "1", "2" at the last position
  * prediction = argmax(log_softmax(scores) + [0, 0.2, 0])      (DEV-selected Neutral bias 0.2)
  * shown probabilities = softmax of those biased log-probabilities (same argmax)

Commands (from this folder, with the project venv):
  modal volume create nlpaz-sentiment-weights
  modal volume put nlpaz-sentiment-weights <path to runs/E_aug_wce/adapter> /E_aug_wce
  modal run modal_app.py::verify      # all 1,776 TEST sentences vs the saved evaluation logits
  modal deploy modal_app.py           # public HTTPS endpoint: POST /predict
Privacy: submitted text is never logged or stored.
"""
import hashlib
import os
import pathlib
import threading
import time

import modal

BASE = "Qwen/Qwen3-8B"
REVISION = "b968826d9c46dd6066d109eabc6255188de91218"
ADAPTER_DIR = "/weights/E_aug_wce"
ADAPTER_SHA = "84ce07ddc8c9fd68fee6e5f73481d16902d540d65a0dd868894efe292256b1c3"   # FROZEN_CONFIG.json adapter_sha256
NEUTRAL_BIAS = 0.2
CLASS_TOKEN_IDS = [15, 16, 17]   # "0", "1", "2" in the Qwen3 tokenizer (run_config.json)
MAX_LENGTH = 256
MAX_CHARS, MIN_CHARS = 500, 3
RATE_PER_MINUTE = 30             # per client IP, per container
GLOBAL_RATE_PER_MINUTE = 240     # all callers together (one container at most)
MODEL_LABEL = "Qwen3-8B · neutral-aware v2"
ALLOWED_ORIGINS = [o for o in os.environ.get("ALLOWED_ORIGINS", "https://nlp.az,https://www.nlp.az,https://faridmammaddli.github.io,http://localhost:5178,http://127.0.0.1:5178").split(",") if o]
LABELS = ["negative", "neutral", "positive"]

PROMPT_THREE = """Classify the overall sentiment of the following Azerbaijani movie-review text.

Labels:
0 = negative
1 = neutral
2 = positive

Rules:
- negative = clearly unfavorable
- positive = clearly favorable
- neutral = factual/descriptive, mixed, ambiguous, weak sentiment, or no clearly dominant sentiment
- do not decide from an isolated sentiment word
- consider the overall meaning

Return only one digit: 0, 1, or 2.

Text:
{TEXT}"""

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("torch==2.8.0", index_url="https://download.pytorch.org/whl/cu128")
    .pip_install("transformers==5.20.2", "peft==0.21.2", "bitsandbytes==0.50.2", "accelerate==1.15.0", "fastapi[standard]")
    .env({"HF_HOME": "/weights/hf", "TOKENIZERS_PARALLELISM": "false",
          "ALLOWED_ORIGINS": ",".join(ALLOWED_ORIGINS)})
)
weights = modal.Volume.from_name("nlpaz-sentiment-weights", create_if_missing=True)
app = modal.App("nlpaz-sentiment", image=image)


def sha_dir(p):
    """Directory hash used for FROZEN_CONFIG adapter_sha256 (file name + bytes, POSIX-sorted)."""
    h = hashlib.sha256()
    for f in sorted(pathlib.Path(p).rglob("*"), key=lambda x: x.as_posix()):
        if f.is_file():
            h.update(f.name.encode())
            h.update(f.read_bytes())
    return h.hexdigest()


@app.cls(gpu="L4", volumes={"/weights": weights}, scaledown_window=180, max_containers=1, timeout=900, startup_timeout=1200)
@modal.concurrent(max_inputs=8)
class Sentiment:
    @modal.enter()
    def load(self):
        import torch
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

        got = sha_dir(ADAPTER_DIR)
        if got != ADAPTER_SHA:
            raise RuntimeError(f"adapter hash {got[:12]} does not match the frozen E_aug_wce adapter")
        tok = AutoTokenizer.from_pretrained(BASE, revision=REVISION, use_fast=True)
        tok.padding_side, tok.truncation_side = "left", "left"
        if tok.pad_token is None:
            tok.pad_token = tok.eos_token
        ids = [tok.encode(d, add_special_tokens=False) for d in ("0", "1", "2")]
        if ids != [[i] for i in CLASS_TOKEN_IDS]:
            raise RuntimeError(f"class token ids changed: {ids}")
        quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
                                   bnb_4bit_compute_dtype=torch.bfloat16)
        model = AutoModelForCausalLM.from_pretrained(BASE, revision=REVISION, quantization_config=quant, dtype=torch.bfloat16,
                                                     device_map={"": 0})
        self.model = PeftModel.from_pretrained(model, ADAPTER_DIR).eval()
        self.tok, self.torch = tok, torch
        self.lock = threading.Lock()
        self.hits = {}
        weights.commit()   # keeps the downloaded base model in the volume for the next cold start

    def _render(self, text):
        msgs = [{"role": "user", "content": PROMPT_THREE.format(TEXT=text)}]
        return self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)

    def _scores(self, texts, bs=16):
        out = []
        with self.lock, self.torch.no_grad():
            for i in range(0, len(texts), bs):
                enc = self.tok([self._render(t) for t in texts[i:i + bs]], return_tensors="pt", padding=True,
                               truncation=True, max_length=MAX_LENGTH).to(self.model.device)
                lg = self.model(**enc, logits_to_keep=1).logits[:, -1, :]
                out += lg[:, CLASS_TOKEN_IDS].float().cpu().tolist()
        return out

    @modal.method()
    def score(self, texts: list[str]) -> list[list[float]]:
        """Raw class-token scores for a batch (used by `verify`; not exposed over HTTP)."""
        return self._scores(texts)

    @modal.asgi_app()
    def web(self):
        import math

        from fastapi import FastAPI, HTTPException, Request
        from fastapi.middleware.cors import CORSMiddleware
        from pydantic import BaseModel

        api = FastAPI(title="nlp.az sentiment", docs_url=None, redoc_url=None, openapi_url=None)
        api.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["POST", "GET"], allow_headers=["Content-Type"])

        class Query(BaseModel):
            text: str

        def client_ip(req):
            # The leftmost X-Forwarded-For entry is written by the client and can be faked; the rightmost one is appended
            # by Modal's ingress proxy, so that is the address used for the per-IP limit.
            fwd = [p.strip() for p in req.headers.get("x-forwarded-for", "").split(",") if p.strip()]
            return fwd[-1] if fwd else (req.client.host if req.client else "?")

        rate_lock = threading.Lock()
        all_hits = []                            # global limit across all callers: a backstop if per-IP limits are evaded

        def allow(ip):
            now = time.time()
            with rate_lock:
                all_hits[:] = [t for t in all_hits if now - t < 60]
                q = [t for t in self.hits.get(ip, []) if now - t < 60]
                if len(q) >= RATE_PER_MINUTE or len(all_hits) >= GLOBAL_RATE_PER_MINUTE:
                    self.hits[ip] = q
                    return False
                q.append(now)
                all_hits.append(now)
                self.hits[ip] = q
                if len(self.hits) > 5000:        # keep memory bounded
                    self.hits = {k: v for k, v in self.hits.items() if v and now - v[-1] < 60}
                return True

        @api.get("/health")
        def health():
            return {"ok": True, "model": MODEL_LABEL}

        @api.post("/predict")
        def predict(q: Query, request: Request):
            text = q.text.strip()
            if not (MIN_CHARS <= len(text) <= MAX_CHARS):
                raise HTTPException(422, f"text must be {MIN_CHARS}-{MAX_CHARS} characters")
            if not allow(client_ip(request)):
                raise HTTPException(429, "too many requests, try again in a minute")
            s = self._scores([text])[0]
            m = max(s)
            lse = m + math.log(sum(math.exp(v - m) for v in s))
            lp = [v - lse for v in s]
            lp[1] += NEUTRAL_BIAS                              # nv2_select.predict_three
            m2 = max(lp)
            e = [math.exp(v - m2) for v in lp]
            z = sum(e)
            probs = {LABELS[i]: e[i] / z for i in range(3)}
            label = LABELS[max(range(3), key=lambda i: lp[i])]
            return {"label": label, "probs": probs, "model": MODEL_LABEL}

        return api


@app.local_entrypoint()
def verify(test_csv: str = r"C:\Users\Farid\Downloads\AzSST_neutral_v2\gpu\data\azsst_test_1776.csv",
           saved_logits: str = r"C:\Users\Farid\Downloads\AzSST_neutral_v2\results_from_vast\runs\E_aug_wce\test_logits.csv",
           train_script: str = r"C:\Users\Farid\Downloads\AzSST_neutral_v2\gpu\nv2_train.py"):
    """Score all TEST sentences on Modal and compare with the saved evaluation logits and the published metrics."""
    import re

    import numpy as np
    import pandas as pd

    src = pathlib.Path(train_script).read_text(encoding="utf-8")
    assert re.search(r'PROMPT_THREE = """(.*?)"""', src, re.S).group(1) == PROMPT_THREE, "prompt differs from training"
    saved = pd.read_csv(saved_logits)
    test = pd.read_csv(test_csv, encoding="utf-8-sig").set_index("phrase_id").loc[saved.phrase_id]
    assert (test.label3.values == saved.gold_label3.values).all()
    t0 = time.time()
    got = np.array(Sentiment().score.remote(test.text_az.astype(str).tolist()))
    ref = saved[["logit_0", "logit_1", "logit_2"]].to_numpy()

    def pred(lg):
        lp = lg - np.logaddexp.reduce(lg, axis=1, keepdims=True)
        lp[:, 1] += NEUTRAL_BIAS
        return lp.argmax(1)

    def macro_f1(y, p):
        f = []
        for c in range(3):
            tp = ((p == c) & (y == c)).sum(); fp = ((p == c) & (y != c)).sum(); fn = ((p != c) & (y == c)).sum()
            f.append(2 * tp / (2 * tp + fp + fn) if tp else 0.0)
        return float(np.mean(f))

    y, pg, pr = saved.gold_label3.to_numpy(), pred(got), pred(ref)
    print(f"rows {len(y)} in {time.time() - t0:.0f}s")
    print(f"max |score difference| vs saved evaluation: {np.abs(got - ref).max():.4f}")
    print(f"same prediction as the evaluation: {(pg == pr).mean() * 100:.2f}% ({(pg != pr).sum()} differ)")
    print(f"served   : accuracy {(pg == y).mean():.4f}  macro-F1 {macro_f1(y, pg):.4f}")
    print(f"published: accuracy {(pr == y).mean():.4f}  macro-F1 {macro_f1(y, pr):.4f}  (expected 0.7111 / 0.6759)")
