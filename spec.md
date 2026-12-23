# Kakuro-LLM Arena Spec (`gemma-4-31b-it` / `gemma-4-26b-a4b-it` vs `1.09 MB` Amadeus WASM)

## Architecture
1. **In-Browser Rust WASM Engine (`web/amadeus_kakuro.wasm` + `web/worker.js`)**:
   - Generates unique `5×5–10×10` Kakuro boards locally (`< 5 ms`).
   - Runs `Exact MRV`, `Pure AC-3`, and `Amadeus-Lagrange-Kakuro (online_c2_cls, 1.09 MB, 0% Backprop)` in-browser via WASM SIMD128 for live head-to-head comparison.
2. **Local Google AI Studio SSE Proxy (`server.py`, pure Python stdlib, port `8088`)**:
   - Serves `web/` and reads Google AI Studio API key server-side from `key.toml` (gitignored, never sent to browser).
   - Streams `POST /api/llm/stream` via `https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse` with `thinkingConfig: { includeThoughts: true }`.
   - Emits normalized SSE JSON events: `{"type":"thought","text":...}`, `{"type":"text","text":...}`, `{"type":"usage",...}`, `{"type":"done"}`.
3. **Interactive Nixie Tube + Live CoT UI (`web/index.html`)**:
   - Models: `gemma-4-31b-it` (31B Dense) and `gemma-4-26b-a4b-it` (26B MoE, 3.8B active).
   - Live scrolling Chain-of-Thought (`CoT`) box + Final JSON answer parser + Nixie board fill + exact sum/duplicate conflict highlighter.
   - One-click **Rule-Feedback Retry** (sends exact broken runs back to Gemma 4, zero answer key) and **Head-to-Head vs Amadeus (`1.09 MB` WASM)**.
