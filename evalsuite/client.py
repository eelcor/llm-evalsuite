"""OpenAI-compatibele client met alleen de standaardbibliotheek.

Bewaart content en denktekst (reasoning) altijd APART. Een taalmeting op samengeplakte tekst
meet de denkstap, niet het antwoord: een model kan in het Engels denken en in het Nederlands
antwoorden. Een <think>-blok dat in de content lekt, wordt eruit gehaald en gemarkeerd.

De sleutel komt uit een env-variabele of uit config.lokaal.json en wordt nooit gelogd.
"""
import json
import os
import re
import socket
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field

STANDAARD_CONFIG = "config.lokaal.json"


@dataclass
class Arm:
    """Eén te testen configuratie: endpoint + model + vaste extra parameters."""
    naam: str
    base_url: str
    model: str
    sleutel: str | None = field(default=None, repr=False)
    extra: dict = field(default_factory=dict)
    timeout_s: float = 600.0

    def publiek(self):
        """Wat er in resultaten mag: geen sleutel, geen endpoint-adres."""
        return {"naam": self.naam, "model": self.model, "extra": self.extra}


@dataclass
class Antwoord:
    content: str = ""
    reasoning: str = ""
    tool_calls: list = field(default_factory=list)   # [{"name": str, "arguments": str}]
    finish_reason: str | None = None
    usage: dict = field(default_factory=dict)
    latency_s: float = 0.0
    ttft_s: float | None = None                       # alleen bij streaming
    token_tijden: list = field(default_factory=list)  # alleen bij streaming: s na start per delta
    fout: str | None = None
    http_status: int | None = None
    denk_in_content: bool = False

    def to_dict(self, met_tijden=False):
        d = asdict(self)
        if not met_tijden:
            d.pop("token_tijden", None)
        return d


def laad_armen(pad=None):
    """Leest armen uit config.lokaal.json, of maakt arm 'standaard' uit EVAL_BASE_URL/EVAL_MODEL/EVAL_API_KEY.

    Configformaat (zie config.voorbeeld.json):
      {"armen": {"naam": {"base_url": "...", "model": "...", "sleutel_env": "ENV_NAAM", "extra": {...}}},
       "beoordelaar": {...zelfde velden...}, "instellingen": {...}}
    """
    cfg = {}
    pad = pad or STANDAARD_CONFIG
    if os.path.isfile(pad):
        with open(pad, encoding="utf-8") as fh:
            cfg = json.load(fh)
    armen = {}
    for naam, a in (cfg.get("armen") or {}).items():
        armen[naam] = _arm_uit(naam, a)
    if os.environ.get("EVAL_BASE_URL"):
        armen["standaard"] = Arm(naam="standaard", base_url=os.environ["EVAL_BASE_URL"],
                                 model=os.environ.get("EVAL_MODEL", "model"),
                                 sleutel=os.environ.get("EVAL_API_KEY") or None)
    beoordelaar = _arm_uit("beoordelaar", cfg["beoordelaar"]) if cfg.get("beoordelaar") else None
    return armen, beoordelaar, cfg.get("instellingen") or {}


def _arm_uit(naam, a):
    sleutel = None
    if a.get("sleutel_env"):
        sleutel = os.environ.get(a["sleutel_env"]) or None
    elif a.get("sleutel"):
        sleutel = a["sleutel"]
    return Arm(naam=naam, base_url=a["base_url"].rstrip("/"), model=a["model"], sleutel=sleutel,
               extra=a.get("extra") or {}, timeout_s=float(a.get("timeout_s", 600)))


def _headers(arm):
    h = {"Content-Type": "application/json", "User-Agent": "llm-evalsuite/1.0"}
    if arm.sleutel:
        h["Authorization"] = "Bearer " + arm.sleutel
    return h


def _schoon(tekst, arm):
    """Haalt een eventueel meegestuurde sleutel uit een foutmelding."""
    if arm.sleutel and tekst:
        tekst = tekst.replace(arm.sleutel, "***")
    return tekst


def splits_denken(content):
    """Haalt <think>…</think> uit content. Geeft (content, denktekst, gelekt)."""
    if not content:
        return content or "", "", False
    if "<think>" in content or "</think>" in content:
        denk = []
        def weg(m):
            denk.append(m.group(1))
            return ""
        nieuw = re.sub(r"<think>(.*?)</think>", weg, content, flags=re.S)
        if "</think>" in nieuw:  # opening zat in het prompt-sjabloon
            voor, _, na = nieuw.partition("</think>")
            denk.append(voor)
            nieuw = na
        nieuw = nieuw.replace("<think>", "")
        return nieuw.strip(), "\n".join(d.strip() for d in denk), True
    return content, "", False


def chat(arm, messages, stream=False, timeout=None, pogingen=3, **params):
    """Stuurt één chatverzoek. Gooit nooit: fouten staan in Antwoord.fout."""
    body = {"model": arm.model, "messages": messages}
    body.update(arm.extra)
    body.update(params)
    if stream:
        body["stream"] = True
        body.setdefault("stream_options", {"include_usage": True})
    data = json.dumps(body).encode("utf-8")
    url = arm.base_url + "/chat/completions"
    t0 = time.perf_counter()
    for poging in range(pogingen):
        req = urllib.request.Request(url, data=data, headers=_headers(arm))
        try:
            with urllib.request.urlopen(req, timeout=timeout or arm.timeout_s) as r:
                if stream:
                    a = _lees_stream(r, t0)
                else:
                    a = _lees_json(json.load(r))
            break
        except urllib.error.HTTPError as e:
            tekst = _schoon(e.read()[:400].decode("utf-8", errors="replace"), arm)
            if e.code in (429, 502, 503, 504) and poging < pogingen - 1:
                time.sleep(5 * (poging + 1))
                continue
            a = Antwoord(fout=f"HTTP {e.code}: {tekst}", http_status=e.code)
            break
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, json.JSONDecodeError) as e:
            if poging < pogingen - 1 and not isinstance(e, (socket.timeout, TimeoutError)):
                time.sleep(3 * (poging + 1))
                continue
            a = Antwoord(fout=_schoon(f"{type(e).__name__}: {e}", arm))
            break
    a.latency_s = round(time.perf_counter() - t0, 3)
    c, d, gelekt = splits_denken(a.content)
    if gelekt:
        a.content, a.denk_in_content = c, True
        a.reasoning = (a.reasoning + "\n" + d).strip()
    return a


def _lees_json(j):
    a = Antwoord()
    if "error" in j and not j.get("choices"):
        a.fout = "fout in antwoord: " + json.dumps(j["error"])[:300]
        return a
    ch = (j.get("choices") or [{}])[0]
    m = ch.get("message") or {}
    a.content = m.get("content") or ""
    a.reasoning = m.get("reasoning_content") or m.get("reasoning") or ""
    for tc in m.get("tool_calls") or []:
        f = tc.get("function") or {}
        args = f.get("arguments")
        if not isinstance(args, str):
            args = json.dumps(args, ensure_ascii=False)
        a.tool_calls.append({"name": f.get("name"), "arguments": args or ""})
    a.finish_reason = ch.get("finish_reason")
    a.usage = j.get("usage") or {}
    return a


def _lees_stream(r, t0):
    a = Antwoord()
    content, reasoning, tools = [], [], {}
    for ruw in r:
        regel = ruw.decode("utf-8", errors="replace").strip()
        if not regel.startswith("data:"):
            continue
        stuk = regel[5:].strip()
        if stuk == "[DONE]":
            break
        try:
            o = json.loads(stuk)
        except json.JSONDecodeError:
            continue
        if "error" in o:
            a.fout = "fout in stream: " + json.dumps(o["error"])[:300]
            continue
        if o.get("usage"):
            a.usage = o["usage"]
        for ch in o.get("choices") or []:
            d = ch.get("delta") or {}
            nu = time.perf_counter() - t0
            c = d.get("content") or ""
            rz = d.get("reasoning_content") or d.get("reasoning") or ""
            if c or rz:
                if a.ttft_s is None:
                    a.ttft_s = round(nu, 3)
                a.token_tijden.append(round(nu, 4))
            content.append(c)
            reasoning.append(rz)
            for tc in d.get("tool_calls") or []:
                i = tc.get("index", 0)
                t = tools.setdefault(i, {"name": "", "arguments": ""})
                f = tc.get("function") or {}
                if f.get("name"):
                    t["name"] += f["name"]
                if f.get("arguments"):
                    t["arguments"] += f["arguments"] if isinstance(f["arguments"], str) else json.dumps(f["arguments"])
            if ch.get("finish_reason"):
                a.finish_reason = ch["finish_reason"]
    a.content = "".join(content)
    a.reasoning = "".join(reasoning)
    a.tool_calls = [tools[i] for i in sorted(tools)]
    return a


def wortel(arm):
    """http://host:poort zonder /v1, voor /metrics en /health."""
    b = arm.base_url.rstrip("/")
    return b[:-3] if b.endswith("/v1") else b


def modellen(arm, timeout=30):
    """Lijst met modelbeschrijvingen van /v1/models, of None."""
    req = urllib.request.Request(arm.base_url + "/models", headers=_headers(arm))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r).get("data") or []
    except Exception:
        return None


def metrics(arm, timeout=30):
    """Prometheus-tekst van /metrics (vLLM e.a.), of None als het endpoint dat niet heeft."""
    req = urllib.request.Request(wortel(arm) + "/metrics", headers=_headers(arm))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", errors="replace")
    except Exception:
        return None


def metric_som(tekst, naam):
    """Som van alle reeksen van één metriek in Prometheus-tekst."""
    if not tekst:
        return None
    tot, gevonden = 0.0, False
    for regel in tekst.splitlines():
        if regel.startswith(naam + "{") or regel.startswith(naam + " "):
            try:
                tot += float(regel.rsplit(" ", 1)[1])
                gevonden = True
            except ValueError:
                pass
    return tot if gevonden else None


def parallel(fn, items, max_parallel=8):
    """Voert fn(item) parallel uit en geeft de uitkomsten in de oorspronkelijke volgorde."""
    items = list(items)
    if max_parallel <= 1 or len(items) <= 1:
        return [fn(x) for x in items]
    with ThreadPoolExecutor(max_workers=min(max_parallel, len(items))) as ex:
        return list(ex.map(fn, items))
