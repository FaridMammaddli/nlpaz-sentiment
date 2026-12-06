// Page configuration. Leave API_URL empty to run the page in demo mode (illustrative answers, clearly labelled, no model).
// Phase 2: set API_URL to the deployed endpoint; it must answer POST {API_URL}/predict as described in README.md.
window.SENTIMENT_CONFIG = {
  API_URL: "https://faridapril1982--nlpaz-sentiment-sentiment-web.us-east.modal.run",
  MAX_CHARS: 500,
  MIN_CHARS: 3,
  WAKE_HINT_AFTER_MS: 4000,     // show "model is waking up" after this long
  REQUEST_TIMEOUT_MS: 120000,
  // Shown in "Necə işləyir". TEST = benchmark_1776 (1,776 sentences); numbers from the repository results.
  MODEL: {
    name: "Qwen3-8B",
    label: "Qwen3-8B · neutral-aware v2",
    testAccuracy: "71,1%",
    testMacroF1: "0,676",
  },
};
