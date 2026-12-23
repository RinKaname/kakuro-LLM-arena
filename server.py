"""
Kakuro-LLM Arena Local Server (Pure Python stdlib — zero pip dependencies!)
===========================================================================
- Serves `web/` (Nixie Tube Kakuro + Rust WASM SIMD128 engine + Live CoT UI)
- Reads Google AI Studio API key server-side from `key.toml` (NEVER exposed to browser!)
- Streams `gemma-4-31b-it` and `gemma-4-26b-a4b-it` live via SSE with `includeThoughts: true`
"""

import http.client
import json
import mimetypes
import os
import pathlib
import re
import ssl
import sys
import tomllib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"
KEY_PATH = ROOT / "key.toml"

ALLOWED_MODELS = {
    "gemma-4-31b-it",
    "gemma-4-26b-a4b-it",
    "gemini-2.5-flash",
}

mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("application/octet-stream", ".safetensors")


def load_api_key() -> str:
    """Safely parse Google AI Studio API key from key.toml (never logged or returned)."""
    if not KEY_PATH.exists():
        return os.environ.get("GEMINI_API_KEY", "") or os.environ.get("GOOGLE_API_KEY", "")
    raw = KEY_PATH.read_text(encoding="utf-8", errors="ignore").strip()
    if not raw:
        return ""
    # Try standard TOML first (supports top-level or nested section like [google] api_key = "...")
    try:
        data = tomllib.loads(raw)
        def _find_key(obj):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if isinstance(v, str) and v.strip():
                        if any(tok in k.lower() for tok in ("key", "token", "secret", "api")) or v.startswith("AIza"):
                            return v.strip()
                    res = _find_key(v)
                    if res:
                        return res
            return ""
        found = _find_key(data)
        if found:
            return found
    except Exception:
        pass
    # Fallback: quoted string or bare AIza... key
    m = re.search(r'(AIza[0-9A-Za-z_\-]{20,})', raw)
    if m:
        return m.group(1)
    m2 = re.search(r'=\s*["\']([^"\']+)["\']', raw)
    if m2:
        return m2.group(1).strip()
    return raw.splitlines()[0].strip().strip('"').strip("'")


class ArenaHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        # Keep terminal clean and NEVER log query strings
        path = self.path.split("?", 1)[0]
        sys.stderr.write(f"[Arena] {self.command} {path}\n")

    def _send_json(self, code: int, obj: dict):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        rel = self.path.split("?", 1)[0]
        if rel == "/api/health":
            self._send_json(200, {
                "ok": True,
                "has_key": bool(load_api_key()),
                "models": ["gemma-4-31b-it", "gemma-4-26b-a4b-it"],
            })
            return

        if rel == "/" or rel == "":
            rel = "/index.html"
        target = (WEB_DIR / rel.lstrip("/")).resolve()
        if not str(target).startswith(str(WEB_DIR.resolve())) or not target.is_file():
            self.send_error(404, "Not found")
            return

        data = target.read_bytes()
        ctype, _ = mimetypes.guess_type(str(target))
        if target.suffix == ".wasm":
            ctype = "application/wasm"
        elif not ctype:
            ctype = "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if path != "/api/llm/stream":
            self.send_error(404, "Unknown endpoint")
            return

        clen = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(clen)
        try:
            req = json.loads(raw_body.decode("utf-8"))
        except Exception:
            self._send_json(400, {"error": "Invalid JSON body"})
            return

        model = str(req.get("model", "gemma-4-31b-it")).strip()
        if model not in ALLOWED_MODELS:
            self._send_json(400, {"error": f"Unsupported model: {model}"})
            return

        api_key = str(req.get("api_key", "")).strip() or load_api_key()
        if not api_key:
            self._send_json(400, {"error": "No Google AI Studio API key found in key.toml"})
            return

        contents = req.get("contents")
        if not contents:
            prompt = str(req.get("prompt", ""))
            contents = [{"role": "user", "parts": [{"text": prompt}]}]

        include_thoughts = bool(req.get("include_thoughts", True))
        temperature = float(req.get("temperature", 0.2))
        max_tokens = int(req.get("max_output_tokens", 8192))

        gen_cfg = {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
        }
        if include_thoughts:
            gen_cfg["thinkingConfig"] = {"includeThoughts": True}

        upstream_obj = {
            "contents": contents,
            "generationConfig": gen_cfg,
        }
        sys_text = str(req.get("system", "")).strip()
        if sys_text:
            upstream_obj["systemInstruction"] = {"parts": [{"text": sys_text}]}
        upstream_payload = json.dumps(upstream_obj).encode("utf-8")

        # Stream SSE directly to browser
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()

        def emit(obj: dict):
            line = f"data: {json.dumps(obj, ensure_ascii=False)}\n\n".encode("utf-8")
            self.wfile.write(line)
            self.wfile.flush()

        conn = None
        try:
            ctx = ssl.create_default_context()
            conn = http.client.HTTPSConnection("generativelanguage.googleapis.com", 443, timeout=180, context=ctx)
            url_path = f"/v1beta/models/{model}:streamGenerateContent?alt=sse&key={api_key}"
            conn.request(
                "POST",
                url_path,
                body=upstream_payload,
                headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
            )
            resp = conn.getresponse()
            if resp.status != 200:
                err_txt = resp.read().decode("utf-8", errors="replace")
                # Redact any accidental key echo
                err_txt = err_txt.replace(api_key, "[REDACTED]")
                clean_msg = err_txt[:600]
                try:
                    err_obj = json.loads(err_txt)
                    if isinstance(err_obj, dict) and isinstance(err_obj.get("error"), dict):
                        m = err_obj["error"].get("message", "")
                        if m:
                            clean_msg = f"HTTP {resp.status}: {m}"
                except Exception:
                    pass
                emit({"type": "error", "status": resp.status, "message": clean_msg})
                return

            # Parse upstream SSE lines incrementally
            while True:
                raw_line = resp.readline()
                if not raw_line:
                    break
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line.startswith("data:"):
                    continue
                payload_str = line[5:].strip()
                if not payload_str or payload_str == "[DONE]":
                    continue
                try:
                    chunk = json.loads(payload_str)
                except Exception:
                    continue

                if "error" in chunk:
                    msg = json.dumps(chunk["error"]).replace(api_key, "[REDACTED]")
                    emit({"type": "error", "message": msg[:600]})
                    return

                for cand in chunk.get("candidates", []):
                    content = cand.get("content") or {}
                    for part in content.get("parts", []):
                        txt = part.get("text", "")
                        if not txt:
                            continue
                        if part.get("thought", False):
                            emit({"type": "thought", "text": txt})
                        else:
                            emit({"type": "text", "text": txt})

                usage = chunk.get("usageMetadata")
                if usage:
                    emit({
                        "type": "usage",
                        "prompt_tokens": usage.get("promptTokenCount", 0),
                        "thought_tokens": usage.get("thoughtsTokenCount", 0),
                        "output_tokens": usage.get("candidatesTokenCount", 0),
                        "total_tokens": usage.get("totalTokenCount", 0),
                    })

            emit({"type": "done"})
        except Exception as e:
            msg = str(e).replace(api_key, "[REDACTED]")
            try:
                emit({"type": "error", "message": msg})
            except Exception:
                pass
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8088
    has_key = bool(load_api_key())
    print("=========================================================================")
    print(" KAKURO-LLM ARENA — GEMMA 4 (31B / 26B MoE) vs AMADEUS 1.09 MB WASM")
    print(f" Open in browser:  http://127.0.0.1:{port}")
    print(f" Google AI Studio key.toml loaded: {'YES' if has_key else 'NO (add key.toml)'}")
    print("=========================================================================")
    srv = ThreadingHTTPServer(("127.0.0.1", port), ArenaHandler)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")


if __name__ == "__main__":
    main()
