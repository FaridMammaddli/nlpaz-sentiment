(() => {
  "use strict";
  const C = window.SENTIMENT_CONFIG;
  const $ = (id) => document.getElementById(id);
  const form = $("form"), text = $("text"), counter = $("counter"), button = $("analyze"), error = $("error");
  const result = $("result"), verdict = $("verdict"), confidence = $("confidence"), status = $("status");
  const marker = $("marker"), meta = $("meta"), bars = $("bars");
  const DEMO = !C.API_URL;

  const LABELS = { negative: "Mənfi", neutral: "Neytral", positive: "Müsbət" };
  const MOOD = { negative: "rgba(184, 50, 42, .16)", neutral: "rgba(91, 97, 120, .14)", positive: "rgba(30, 122, 85, .16)" };
  const EXAMPLES = [
    "Bu film həqiqətən möhtəşəm idi, hər kəsə tövsiyə edirəm.",
    "Xidmət çox pis idi, bir daha bu restorana getməyəcəyəm.",
    "Toplantı sabah saat onda başlayacaq.",
    "Telefonun kamerası yaxşıdır, amma batareyası tez bitir.",
    "Aktyorların oyunu zəif idi və süjet darıxdırıcı görünürdü.",
  ];

  // ---------- page setup ----------
  $("model-name").textContent = C.MODEL.name;
  $("fig-acc").textContent = C.MODEL.testAccuracy;
  $("fig-f1").textContent = C.MODEL.testMacroF1;
  $("demo-badge").hidden = !DEMO;
  text.maxLength = C.MAX_CHARS;

  const chips = $("chips");
  for (const s of EXAMPLES) {
    const b = document.createElement("button");
    b.type = "button"; b.className = "chip"; b.textContent = s;
    b.addEventListener("click", () => { text.value = s; updateCounter(); submit(); });
    chips.appendChild(b);
  }

  function updateCounter() {
    const n = text.value.length;
    counter.textContent = `${n} / ${C.MAX_CHARS}`;
    counter.classList.toggle("near", n > C.MAX_CHARS * 0.9);
  }
  text.addEventListener("input", () => { updateCounter(); showError(""); });
  text.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); submit(); }
  });
  form.addEventListener("submit", (e) => { e.preventDefault(); submit(); });

  // ---------- validation (messages say how to fix) ----------
  function validate(s) {
    if (!s) return "Cümlə daxil edin və ya aşağıdakı nümunələrdən birini seçin.";
    if (s.length < C.MIN_CHARS) return `Cümlə çox qısadır: ən azı ${C.MIN_CHARS} simvol yazın.`;
    if (s.length > C.MAX_CHARS) return `Cümlə çox uzundur: ${C.MAX_CHARS} simvola qədər qısaldın.`;
    if (!/\p{L}/u.test(s)) return "Cümlədə hərf yoxdur: Azərbaycan dilində söz yazın.";
    return "";
  }
  function showError(msg) { error.textContent = msg; error.hidden = !msg; }

  // ---------- states ----------
  let wakeTimer = 0, seq = 0;
  function setLoading() {
    result.dataset.state = "loading";
    delete result.dataset.verdict;
    document.documentElement.style.setProperty("--mood-strength", "0");
    verdict.textContent = "…"; confidence.textContent = ""; meta.textContent = "";
    status.textContent = "Model cümləni oxuyur…";
    button.setAttribute("aria-busy", "true");
    resetBars();
    clearTimeout(wakeTimer);
    wakeTimer = setTimeout(() => {
      if (result.dataset.state === "loading") status.textContent = "Model oyanır: ilk sorğu 30 saniyəyə qədər çəkə bilər.";
    }, C.WAKE_HINT_AFTER_MS);
  }
  function resetBars() {
    for (const li of bars.children) { li.querySelector(".fill").style.width = "0"; li.querySelector(".pct").textContent = "–"; }
  }
  function setIdle(msg) {
    result.dataset.state = "idle";
    delete result.dataset.verdict;
    verdict.textContent = "—"; confidence.textContent = ""; meta.textContent = "";
    status.textContent = msg;
    button.removeAttribute("aria-busy");
    resetBars();
  }
  function render(r, ms) {
    clearTimeout(wakeTimer);
    button.removeAttribute("aria-busy");
    const p = r.probs, label = r.label;
    result.dataset.state = "done";
    result.dataset.verdict = label;
    verdict.textContent = LABELS[label];
    confidence.textContent = `əminlik ${Math.round(p[label] * 100)}%`;
    status.textContent = DEMO ? "Demo cavab: model hələ qoşulmayıb." : "Modelin ən ehtimallı cavabı.";
    for (const li of bars.children) {
      const v = p[li.dataset.cls];
      li.querySelector(".pct").textContent = `${Math.round(v * 100)}%`;
      requestAnimationFrame(() => { li.querySelector(".fill").style.width = `${(v * 100).toFixed(1)}%`; });
    }
    marker.style.left = `${(50 + (p.positive - p.negative) * 50).toFixed(1)}%`;
    const root = document.documentElement.style;
    root.setProperty("--mood", MOOD[label]);
    root.setProperty("--mood-strength", "1");
    const sec = (ms / 1000).toFixed(2).replace(".", ",");
    meta.textContent = DEMO ? `demo · ${sec} san` : `${r.model || C.MODEL.label} · ${sec} san`;
  }

  // ---------- request ----------
  async function submit() {
    const s = text.value.trim();
    const msg = validate(s);
    showError(msg);
    if (msg) {                       // never leave an old verdict next to a new error
      seq++; clearTimeout(wakeTimer);
      document.documentElement.style.setProperty("--mood-strength", "0");
      setIdle("Cümlə yazın və ya nümunələrdən birini seçin.");
      text.focus();
      return;
    }
    const my = ++seq;
    setLoading();
    // on narrow screens the result sits below the examples: bring it into view
    if (matchMedia("(max-width: 900px)").matches) {
      const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
      result.scrollIntoView({ behavior: still ? "auto" : "smooth", block: "start" });
    }
    const t0 = performance.now();
    try {
      const r = DEMO ? await demoPredict(s) : await apiPredict(s);
      if (my === seq) render(r, performance.now() - t0);
    } catch (e) {
      if (my !== seq) return;
      clearTimeout(wakeTimer);
      setIdle("Nəticə alınmadı.");
      showError(e.name === "AbortError" ? "Server vaxtında cavab vermədi: bir dəqiqə sonra yenidən cəhd edin."
        : e.status === 429 ? "Çox sorğu göndərildi: bir dəqiqə gözləyin və yenidən cəhd edin."
        : e.status === 422 ? `Cümlə ${C.MIN_CHARS}–${C.MAX_CHARS} simvol olmalıdır: mətni düzəldin və yenidən cəhd edin.`
        : e.status ? "Serverdə xəta baş verdi: bir az sonra yenidən cəhd edin."
        : "Serverə qoşulmaq alınmadı: internet bağlantısını yoxlayın və yenidən cəhd edin.");
    }
  }

  async function apiPredict(s) {
    const ctl = new AbortController();
    const to = setTimeout(() => ctl.abort(), C.REQUEST_TIMEOUT_MS);
    try {
      const res = await fetch(`${C.API_URL.replace(/\/$/, "")}/predict`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: s }), signal: ctl.signal,
      });
      if (!res.ok) { const e = new Error(`HTTP ${res.status}`); e.status = res.status; throw e; }
      const j = await res.json();
      if (!j.probs || !LABELS[j.label]) throw new Error("bad response");
      return j;
    } finally { clearTimeout(to); }
  }

  // ---------- demo mode: a tiny keyword heuristic, NOT the model; labelled as demo in the UI ----------
  const POS = ["yaxşı", "əla", "möhtəşəm", "gözəl", "sevir", "sevdi", "xoş", "maraqlı", "tövsiyə", "mükəmməl", "ləzzət", "razı", "uğurlu", "parlaq", "heyran", "təsirli"];
  const NEG = ["pis", "bərbad", "dəhşət", "darıxdırıcı", "nifrət", "zəif", "səhv", "qorxunc", "yorucu", "əsəb", "narazı", "uğursuz", "biabır", "getməyəcəy", "xoşlamadı"];
  function demoPredict(s) {
    const words = s.toLocaleLowerCase("az").split(/[^\p{L}]+/u).filter(Boolean);
    let pos = 0, neg = 0;
    words.forEach((w, i) => {
      const flip = words[i + 1] === "deyil";
      const isP = POS.some((k) => w.startsWith(k)), isN = NEG.some((k) => w.startsWith(k));
      if (isP) flip ? neg++ : pos++;
      if (isN) flip ? pos++ : neg++;
    });
    if (/\bamma\b|\blakin\b/u.test(s.toLocaleLowerCase("az"))) { pos *= 0.6; neg *= 0.6; }
    const z = [neg * 1.6, 0.9 - (pos + neg) * 0.35, pos * 1.6];
    const m = Math.max(...z), e = z.map((v) => Math.exp(v - m)), t = e[0] + e[1] + e[2];
    const probs = { negative: e[0] / t, neutral: e[1] / t, positive: e[2] / t };
    const label = Object.keys(probs).reduce((a, b) => (probs[a] >= probs[b] ? a : b));
    return new Promise((ok) => setTimeout(() => ok({ label, probs }), 450 + Math.random() * 350));
  }
})();
