# nlp.az · Mətnin sentiment analizi (demo page)

Static page for the "Mətnin sentiment analiz" card on [nlp.az](https://nlp.az): the visitor types an Azerbaijani sentence and sees
**Müsbət / Neytral / Mənfi** with the class probabilities. Design rules: [`DESIGN.md`](DESIGN.md).

## Files
| File | What it is |
|---|---|
| `index.html` | the page (Azerbaijani) |
| `styles.css` | all styles; tokens at the top match `DESIGN.md` |
| `app.js` | input checks, states, request to the API, demo mode |
| `config.js` | the only file to edit when deploying: API URL, limits, model figures shown on the page |

No build step and no dependencies: fonts come from Google Fonts, the partner logos and favicon from nlp.az.

## Run locally
```
python -m http.server 5178
```
then open http://localhost:5178.

## Demo mode (Phase 1)
With `API_URL: ""` in `config.js` the page answers with a tiny keyword rule, **not the model**, and shows a "Demo rejimi" badge and a
"demo" note on every result. It exists only so the design and all states can be reviewed before the model is deployed.

## API contract (Phase 2)
`POST {API_URL}/predict` with JSON `{"text": "<sentence>"}` (≤ 500 characters). Response:
```json
{
  "label": "positive",
  "probs": {"negative": 0.04, "neutral": 0.09, "positive": 0.87},
  "model": "Qwen3-8B · neutral-aware v2"
}
```
- `label` is one of `negative` / `neutral` / `positive` and equals the class with the highest probability.
- `probs` are the softmax over the three class-token scores after the DEV-selected Neutral bias, exactly as in evaluation, and sum to 1.
- Errors: any non-200 status; the page then tells the visitor to retry.
- The server must allow CORS from the page's domain, must not store submitted text, and should limit requests per IP.
- The first request after idle can take up to ~1 minute (GPU wake-up); the page shows a "Model oyanır" message after 4 s.

## Figures on the page
"Necə işləyir" shows TEST accuracy 71,1% and macro-F1 0,676 for Qwen3-8B neutral-aware v2 (benchmark_1776, 1,776 sentences;
`results/benchmark_1776/neutral_improvement_v2/` in the AzSST repository). If the deployed model changes, update `MODEL` in `config.js`.

## Backend (Phase 2): `backend/modal_app.py`
Serves the frozen AzSST model **Qwen3-8B + neutral-aware v2 adapter (`E_aug_wce`)** on a Modal L4 GPU that sleeps when idle
(`scaledown_window` 180 s, at most 1 container, so at most one GPU is ever billed).
- Exactly the evaluation recipe: same prompt (checked byte-for-byte against `nv2_train.py`), 4-bit NF4, scores of the tokens "0"/"1"/"2",
  log-softmax + 0.2 on Neutral, argmax. The adapter's directory hash must equal `FROZEN_CONFIG.json`, or the server refuses to start.
- `POST /predict` (3–500 characters), `GET /health`. CORS only for nlp.az and the local preview; 30 requests/minute per IP; no text is logged or stored.
- The trained adapter lives in a private Modal Volume (`nlpaz-sentiment-weights`), never in git.

One-time setup (in `backend/`, using `backend/.venv`):
```
modal token new                                   # opens the browser to log in to Modal
modal volume create nlpaz-sentiment-weights
modal volume put nlpaz-sentiment-weights C:\Users\Farid\Downloads\AzSST_neutral_v2\results_from_vast\runs\E_aug_wce\adapter /E_aug_wce
modal run modal_app.py::verify                    # all 1,776 TEST sentences vs the saved evaluation
modal deploy modal_app.py                         # prints the public URL -> put it in config.js API_URL
```

## Deployment status (6 Dec 2026)
- Live endpoint: `https://faridapril1982--nlpaz-sentiment-sentiment-web.us-east.modal.run` (`/health`, `POST /predict`), set in `config.js`.
- **Verification** (`modal run modal_app.py::verify`, all 1,776 TEST sentences on the deployed L4 setup):
  served accuracy **0.7095**, macro-F1 **0.6753** vs published 0.7111 / 0.6759; same prediction on 1,751 / 1,776 (98.6%).
  The 25 differences are bf16 rounding on a different GPU: scores differ by at most 0.25 (two bf16 steps at these magnitudes, 17–27),
  and 121 TEST sentences are closer to a tie than one step. Prompt, adapter hash, class tokens and bias are identical to the evaluation.
  The page shows the published figures (71,1% / 0,676).
- Public demo: https://faridmammaddli.github.io/nlpaz-sentiment/ (GitHub Pages).
- Checks done: CORS allows only nlp.az / www.nlp.az / aspiringg.github.io / local preview (other origins → 400); empty and > 500-character text → 422;
  no `/docs`; first request after idle ≈ 35 s, then ≈ 0.9 s per sentence.
- To host the page on another domain, add it to `ALLOWED_ORIGINS` in `backend/modal_app.py` and run `modal deploy modal_app.py` again.
