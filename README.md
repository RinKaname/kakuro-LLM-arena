# Kakuro-LLM Arena

Interactive head-to-head arena comparing **Google Gemma 4 (`gemma-4-31b-it` & `gemma-4-26b-a4b-it`)** with live streaming **Chain-of-Thought (CoT)** against a **`1.09 MB` Zero-Backprop Amadeus-Lagrange-Kakuro** neural solver compiled to pure-Rust **WebAssembly SIMD128** — plus exact symbolic solvers (**Pure AC-3** and **Exact MRV**).

---

## Real Head-to-Head Highlights

### 6×6 Board (13 cells) — Fast Parallel Intuition vs Text Scratchpad
| Solver | Status | Cells | Time | Tokens / Steps |
| :--- | :---: | :---: | :---: | :---: |
| **`Amadeus 1.09 MB` (ZeroBP WASM)** | **SOLVED** | `13/13` | **`9.6 ms`** | `Try 1, K=8` |
| `gemma-4-26b-a4b-it` (26B MoE) | **SOLVED** | `13/13` | `233.13 s` | `10,873 think + 137 out` |

> **24,284× faster** and **~50,000× smaller** on parallel-relaxable boards!

### 10×10 Hard Board (32 cells, 4 backtracks) — Algebraic CoT Backtracking vs Parallel Intuition
| Solver | Status | Cells | Time | Tokens / Steps |
| :--- | :---: | :---: | :---: | :---: |
| `Algo: Exact MRV` | **SOLVED** | `32/32` | `0.20 ms` | `61 nodes, 4 bt` |
| **`gemma-4-31b-it` (31B Dense)** | **SOLVED** | `32/32` | `324.00 s` | `10,877 think + 327 out` |
| `Algo: Pure AC-3` | FAIL | `17/32` | `0.40 ms` | `10 passes` |
| `Amadeus 1.09 MB` (`Erase&Retry`) | FAIL | `14/32` | `525.4 ms` | `T10, K=480` |

> Even where `Pure AC-3` stalled at `17/32`, `gemma-4-31b-it` used algebraic substitution + self-verification backtracking inside its scratchpad to crack all `32/32` cells on Turn 1!

---

## Features
- **Steins;Gate Nixie Tube Kakuro UI** (`5×5` to `10×10`, Easy / Medium / Hard generator in Rust WASM).
- **Live Streaming CoT Box**: watches `gemma-4-26b-a4b-it` and `gemma-4-31b-it` reason token-by-token (`includeThoughts: true`) with live elapsed timer and thought/output token counters.
- **Zero-Cheat Rule Feedback Loop**: click **Send Rule Errors → Retry** to send only broken Kakuro row/column rules back to the LLM (never leaking the solution).
- **100% Standalone**: includes the precompiled `783 KB` `amadeus_kakuro.wasm` engine and `1.09 MB` `amadeus_lagrange_kakuro_online_c2_cls.safetensors` weights — zero `pip install` or Rust build needed.
- **Safe Key Handling (Local OR Static Web / Vercel)**:
  - **Local (`python server.py`)**: reads your Google AI Studio key from `key.toml` server-side only (never exposed to browser JS, never committed).
  - **Online / Static Hosting (Vercel, etc. with root `web/`)**: visitors can paste their own free Google AI Studio key in the **Bring Your Own Key (BYOK)** box (stays strictly in their browser and streams directly to Google AI Studio). Amadeus 1.09 MB WASM + AC-3 + MRV work with zero key!

---

## Quick Start

1. Get a free API key from [Google AI Studio](https://aistudio.google.com/apikey).
2. Copy `key.toml.example` to `key.toml` and paste your key:
   ```toml
   api_key = "YOUR_GOOGLE_AI_STUDIO_KEY_HERE"
   ```
   *(Alternatively set environment variable `GEMINI_API_KEY`.)*
3. Run the pure-stdlib Python server (Python 3.11+):
   ```bash
   python server.py
   ```
4. Open **http://127.0.0.1:8088** in your browser.

---

## Credits
- **Amadeus-Lagrange-Kakuro (Zero-Backprop e-prop + Rust WASM SIMD128)**: [RinKaname/Amadeus-lagrange-kakuro](https://github.com/RinKaname/Amadeus-lagrange-kakuro)
- **LLM Backbone**: Google AI Studio (`gemma-4-26b-a4b-it`, `gemma-4-31b-it`)
