"""Schijnserver: een OpenAI-compatibele nep-server voor zelftests en voorbeelden, zonder GPU.

Elke suite levert een 'responder': een functie die het verzoek (dict) krijgt en een dict
teruggeeft met wat het nepmodel antwoordt. Zo kan een suite bewijzen dat hij een perfect
antwoord als perfect scoort, en dat hij typische fouten (leeg antwoord, afkapping, vreemd
schrift, onterechte toolcall) echt vangt.

Responder-uitvoer (alle velden optioneel):
  content, reasoning           tekst
  tool_calls                   [{"name": str, "arguments": str | dict}]
  finish_reason                standaard "tool_calls" als er toolcalls zijn, anders "stop"
  status, fout_tekst           HTTP-fout simuleren (bijv. status 400)
  stream_fout                  foutobject midden in een stream
  prompt_tokens, completion_tokens   anders geschat als tekens / 4
  usage_extra                  extra velden in usage, bijv. {"completion_tokens_details": {"reasoning_tokens": 120}}
  vertraging                   seconden wachten voor het antwoord (doorvoertests)
  tokens_per_s                 bij streaming: delta's uitsmeren over de tijd
"""
import json
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def _tekst_van(messages):
    uit = []
    for m in messages or []:
        c = m.get("content")
        if isinstance(c, str):
            uit.append(c)
        elif isinstance(c, list):
            uit.extend(p.get("text", "") for p in c if isinstance(p, dict) and p.get("type", "text") == "text")
    return "\n".join(uit)


def _stukken(s, n=12):
    return [s[i:i + n] for i in range(0, len(s), n)] if s else []


class SchijnServer:
    def __init__(self, responder, model="schijnmodel", max_model_len=32768, metrics=None):
        self.responder = responder
        self.model = model
        self.max_model_len = max_model_len
        self.metrics = metrics  # str of functie() -> str
        self.verzoeken = []      # ontvangen bodies, voor controles in zelftests
        self._srv = None

    def __enter__(self):
        server = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _stuur(self, code, data, soort="application/json"):
                raw = data if isinstance(data, bytes) else json.dumps(data).encode()
                self.send_response(code)
                self.send_header("Content-Type", soort)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                if self.path.endswith("/models"):
                    self._stuur(200, {"object": "list", "data": [
                        {"id": server.model, "object": "model", "max_model_len": server.max_model_len}]})
                elif self.path.endswith("/metrics"):
                    m = server.metrics() if callable(server.metrics) else server.metrics
                    if m is None:
                        self._stuur(404, {"error": "geen metrics"})
                    else:
                        self._stuur(200, m.encode(), "text/plain")
                elif self.path.endswith("/health"):
                    self._stuur(200, {"status": "ok"})
                else:
                    self._stuur(404, {"error": "onbekend pad"})

            def do_POST(self):
                lengte = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(lengte) or b"{}")
                server.verzoeken.append(body)
                if not self.path.endswith("/chat/completions"):
                    return self._stuur(404, {"error": "onbekend pad"})
                if body.get("model") != server.model:
                    return self._stuur(404, {"error": {"message": f"model {body.get('model')} bestaat niet"}})
                r = server.responder(body) or {}
                if r.get("vertraging"):
                    time.sleep(r["vertraging"])
                if r.get("status"):
                    return self._stuur(r["status"], {"error": {"message": r.get("fout_tekst", "schijnfout")}})
                content = r.get("content") or ""
                reasoning = r.get("reasoning") or ""
                tools = []
                for i, t in enumerate(r.get("tool_calls") or []):
                    args = t.get("arguments", "")
                    if not isinstance(args, str):
                        args = json.dumps(args, ensure_ascii=False)
                    tools.append({"id": f"call_{i}", "type": "function",
                                  "function": {"name": t["name"], "arguments": args}})
                fin = r.get("finish_reason") or ("tool_calls" if tools else "stop")
                pt = r.get("prompt_tokens") or max(1, len(_tekst_van(body.get("messages"))) // 4)
                ct = r.get("completion_tokens") or max(1, (len(content) + len(reasoning)) // 4)
                usage = {"prompt_tokens": pt, "completion_tokens": ct, "total_tokens": pt + ct}
                usage.update(r.get("usage_extra") or {})
                rid = "schijn-" + uuid.uuid4().hex[:8]
                if body.get("stream"):
                    return self._stream(rid, content, reasoning, tools, fin, usage, body, r)
                msg = {"role": "assistant", "content": content if (content or not tools) else None}
                if reasoning:
                    msg["reasoning_content"] = reasoning
                if tools:
                    msg["tool_calls"] = tools
                self._stuur(200, {"id": rid, "object": "chat.completion", "model": server.model,
                                  "choices": [{"index": 0, "message": msg, "finish_reason": fin}],
                                  "usage": usage})

            def _stream(self, rid, content, reasoning, tools, fin, usage, body, r):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Connection", "close")
                self.end_headers()
                tps = r.get("tokens_per_s")

                def zend(o):
                    self.wfile.write(b"data: " + json.dumps(o, ensure_ascii=False).encode() + b"\n\n")
                    self.wfile.flush()

                def delta(d, fin_=None):
                    zend({"id": rid, "object": "chat.completion.chunk", "model": server.model,
                          "choices": [{"index": 0, "delta": d, "finish_reason": fin_}]})

                delta({"role": "assistant"})
                for s in _stukken(reasoning):
                    delta({"reasoning_content": s})
                    if tps:
                        time.sleep(3 / tps)
                for i, s in enumerate(_stukken(content)):
                    delta({"content": s})
                    if tps:
                        time.sleep(3 / tps)
                    if r.get("stream_fout") and i == 1:
                        zend({"error": {"message": r["stream_fout"]}})
                for i, t in enumerate(tools):
                    a = t["function"]["arguments"]
                    half = len(a) // 2
                    delta({"tool_calls": [{"index": i, "id": t["id"], "type": "function",
                                           "function": {"name": t["function"]["name"], "arguments": a[:half]}}]})
                    delta({"tool_calls": [{"index": i, "function": {"arguments": a[half:]}}]})
                delta({}, fin)
                if (body.get("stream_options") or {}).get("include_usage"):
                    zend({"id": rid, "object": "chat.completion.chunk", "choices": [], "usage": usage})
                self.wfile.write(b"data: [DONE]\n\n")
                self.wfile.flush()
                self.close_connection = True

        self._srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._srv.daemon_threads = True
        self.base_url = f"http://127.0.0.1:{self._srv.server_address[1]}/v1"
        threading.Thread(target=self._srv.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *a):
        self._srv.shutdown()
        self._srv.server_close()


def laatste_gebruikerstekst(body):
    """Tekst van het laatste user-bericht (handig in responders)."""
    for m in reversed(body.get("messages") or []):
        if m.get("role") == "user":
            return _tekst_van([m])
    return ""


def alle_tekst(body):
    return _tekst_van(body.get("messages"))
