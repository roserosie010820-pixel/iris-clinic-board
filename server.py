"""ClinicSign Board server (IRIS 5). Stdlib only.

Env: SIGN_SPEAK_API_KEY (secret, server-side only), PORT (default 8787),
SIGN_SPEAK_MODEL (default iris.5.glance).
Without key: DEMO mode, clearly labeled, never fakes recognition.
"""
import os, json, base64, time, uuid, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY = os.environ.get("SIGN_SPEAK_API_KEY", "").strip()
MODEL = os.environ.get("SIGN_SPEAK_MODEL", "iris.5.glance")
PORT = int(os.environ.get("PORT", "8787"))
MAX_BODY = 30 * 1024 * 1024  # base64 clip cap; reject larger with 413
HTML = open(os.path.join(os.path.dirname(__file__), "index.html"), encoding="utf-8").read()


def extract_text(out):
    """Normalize Sign-Speak response shapes to plain caption text."""
    pred = (out.get("prediction") or out.get("predictions") or out.get("text")
            or out.get("transcript") or out.get("result") or "")
    if isinstance(pred, str):
        return pred
    if isinstance(pred, list):
        parts = []
        for p in pred:
            if isinstance(p, str):
                parts.append(p)
            elif isinstance(p, dict):
                parts.append(str(p.get("prediction") or p.get("text") or ""))
        return " ".join(x for x in parts if x).strip()
    return str(pred or "")


class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path in ("/healthz", "/health"):
            return self._send(200, {"ok": True, "demo": not KEY, "model": MODEL,
                                    "build": "v1-translations+legacy-fallback"})
        if self.path in ("/", "/index.html"):
            return self._send(200, HTML.encode(), "text/html; charset=utf-8")
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/recognize":
            return self._send(404, {"error": "not found"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n <= 0:
            return self._send(400, {"error": "empty body"})
        if n > MAX_BODY:
            return self._send(413, {"error": "clip too large (max ~22MB video)"})
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
            payload = body.get("payload", "")
            if not payload:
                return self._send(400, {"error": "missing payload (base64 video)"})
            clip = base64.b64decode(payload, validate=True)
        except Exception as e:
            return self._send(400, {"error": f"bad request: {e}"})
        if not KEY:
            return self._send(200, {"demo": True, "text":
                "DEMO MODE: set SIGN_SPEAK_API_KEY for live IRIS 5 recognition."})
        t0 = time.time()
        # Official v1: POST /v1/sign/translations, Bearer secret key, JSON
        # input.data (base64 inline) + mime_type; 202 queued, then poll
        # GET /v1/sign/translations/{id} until terminal status.
        # Sniff container so mime_type matches the actual clip.
        if clip[4:8] == b"ftyp":
            mime = "video/mp4"
        elif clip[:4] == b"\x1a\x45\xdf\xa3":
            mime = "video/webm"
        else:
            mime = "video/mp4"
        payload_out = json.dumps({
            "model": MODEL,
            "input": {"data": base64.b64encode(clip).decode(),
                      "mime_type": mime},
            "response_format": "json",
        }).encode()
        headers = {"Authorization": f"Bearer {KEY}",
                   "Content-Type": "application/json"}
        req = urllib.request.Request(
            "https://api.sign-speak.com/v1/sign/translations",
            data=payload_out, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                out = json.loads(r.read())
            tid = out.get("id")
            deadline = time.time() + 100
            while tid and out.get("status") in ("queued", "in_progress") \
                    and time.time() < deadline:
                time.sleep(2)
                poll = urllib.request.Request(
                    f"https://api.sign-speak.com/v1/sign/translations/{tid}",
                    headers={"Authorization": f"Bearer {KEY}"})
                with urllib.request.urlopen(poll, timeout=30) as r:
                    out = json.loads(r.read())
        except urllib.error.HTTPError as e:
            detail = e.read()[:300].decode("utf-8", "replace")
            if e.code != 401:
                return self._send(502, {"error": f"Sign-Speak HTTP {e.code}",
                                        "detail": detail})
            # Legacy fallback: older keys authenticate via X-api-key on
            # POST /recognize-sign (JSON payload, BLOCKING). Only on v1 401.
            legacy = json.dumps({
                "payload": base64.b64encode(clip).decode(),
                "single_recognition_mode": True,
                "request_class": "BLOCKING",
                "model": MODEL,
            }).encode()
            req2 = urllib.request.Request(
                "https://api.sign-speak.com/recognize-sign",
                data=legacy,
                headers={"X-api-key": KEY,
                         "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req2, timeout=120) as r:
                    out = json.loads(r.read())
            except urllib.error.HTTPError as e2:
                return self._send(502, {
                    "error": f"Sign-Speak HTTP {e2.code} (legacy fallback)",
                    "detail": e2.read()[:300].decode("utf-8", "replace")})
            except Exception as e2:
                return self._send(502, {
                    "error": f"Sign-Speak legacy unreachable: {e2}"})
            return self._send(200, {"demo": False, "model": MODEL,
                                    "latency_s": round(time.time() - t0, 2),
                                    "status": "completed-legacy",
                                    "text": extract_text(out), "raw": out})
        except Exception as e:
            return self._send(502, {"error": f"Sign-Speak unreachable: {e}"})
        if out.get("status") == "failed":
            return self._send(502, {"error": "Sign-Speak translation failed",
                                    "detail": json.dumps(out.get("error"))[:300]})
        return self._send(200, {"demo": False, "model": MODEL,
                                "latency_s": round(time.time() - t0, 2),
                                "status": out.get("status"),
                                "text": extract_text(out), "raw": out})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print(f"ClinicSign Board on :{PORT} demo={not KEY} model={MODEL}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
