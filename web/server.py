"""Live web demo for AgentX: type, play an example, or speak a request and watch the agent.

    python web/server.py            # opens http://127.0.0.1:8000 in your browser
    python web/server.py --port 8080 --no-browser

Standard library only. The page sends the words heard so far; the server replays them
through the real Agent (agent.py) one word at a time, exactly as kit/evaluate.py does, and
returns what the agent thought after every word.
"""
import argparse
import difflib
import json
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kit"))
sys.path.insert(0, str(ROOT))

from agent import Agent  # noqa: E402
from evaluate import Tools  # noqa: E402

PAGE = Path(__file__).with_name("index.html")
LOCK = threading.Lock()          # one agent instance, used by one request at a time
TOOLS = Tools()
AGENT = Agent(TOOLS)
BRANDS = sorted(AGENT.lex.brands)                  # lower-case brand names
KNOWN = {w for key in AGENT.lex.phrases for w in key}
PRODUCT_KEYS = ("product_id", "title", "brand", "category", "colour", "size", "price")


def fix_spoken_brands(words):
    """Speech-to-text often splits or misspells made-up brand names ("pace evo").
    Snap close matches to the catalogue's brands. Used for microphone input only."""
    out, i = [], 0
    while i < len(words):
        w = words[i].lower().strip(",.?!")
        pair = (w + words[i + 1].lower().strip(",.?!")) if i + 1 < len(words) else None
        if pair and pair not in KNOWN and w not in KNOWN:
            m = difflib.get_close_matches(pair, BRANDS, n=1, cutoff=0.8)
            if m:
                out.append(AGENT.lex.brands[m[0]])
                i += 2
                continue
        if len(w) >= 5 and w not in KNOWN:
            m = difflib.get_close_matches(w, BRANDS, n=1, cutoff=0.75)
            if m:
                out.append(AGENT.lex.brands[m[0]] + words[i][len(words[i].rstrip(",.?!")):])
                i += 1
                continue
        out.append(words[i])
        i += 1
    return out


def word_kind(parse, word_index, why, committed):
    """How to colour a word in the page."""
    if committed:
        return "commit"
    if any(t.word_index == word_index and t.raw in parse.unknown for t in parse.tokens):
        return "unknown"
    roles = {r for t, r in zip(parse.tokens, parse.roles) if t.word_index == word_index}
    if roles & {"content", "attach"} and why != "a slot changed":
        return "filter"
    # before any filter has been heard, nothing can be corrected or closed ("I need ...")
    heard_before = any(t.word_index < word_index for st, en, _, _ in parse.history
                       for t in parse.tokens[st:en])
    if not heard_before:
        return "other"
    if roles & {"marker", "negation"} or why in ("correction open", "a slot changed"):
        return "correction"
    if "safe_tail" in roles:
        return "closing"
    return "other"


def product(p):
    return {k: p.get(k) for k in PRODUCT_KEYS} if p else None


def run(words, finish):
    with LOCK:
        TOOLS.searches = 0
        AGENT.start("web")
        steps, committed, committed_at = [], None, None
        t0 = time.perf_counter()
        for i, w in enumerate(words):
            out = AGENT.observe(w)
            st = AGENT.states[-1]
            _, why, n, conf = AGENT.log[-1]
            if out.get("commit"):
                committed_at = i + 1
                committed = next((c for c in st["cands"] or [] if c["product_id"] == out["commit"]), None)
                if committed is None:      # the decisive set was the previous word's
                    committed = next(c for s in AGENT.states for c in (s["cands"] or [])
                                     if c["product_id"] == out["commit"])
            steps.append({
                "word": w,
                "filters": out["filters"],
                "pending": st["parse"].pending,
                "candidates": n,
                "confidence": conf,
                "why": "committed" if out.get("commit") else why,
                "kind": word_kind(st["parse"], i, why, bool(out.get("commit"))),
                "searches": TOOLS.searches,
                "only": st["cands"][0]["product_id"] if st["cands"] and len(st["cands"]) == 1 else None,
                "typos": st["parse"].typos,
                "unknown": st["parse"].unknown,
                "excluded": {k: sorted(v) for k, v in st["parse"].excluded.items() if v},
                "sort": st["parse"].sort,
            })
        if AGENT.states:                       # "nike" is only known to be a brand once "shoes" follows
            unknown = set(AGENT.states[-1]["parse"].unknown)
            for st in steps:
                if st["word"].strip(",.?!") in unknown and st["kind"] != "commit":
                    st["kind"] = "unknown"
        last = AGENT.states[-1]["cands"] if AGENT.states else None
        result = {
            "steps": steps,
            "words": len(words),
            "committed": product(committed),
            "committed_at": committed_at,
            "shortlist": [product(p) for p in (last or [])[:4]] if last and len(last) <= 6 else [],
        }
        if finish and words:
            final_id = AGENT.finish()
            pool = [c for s in AGENT.states for c in (s["cands"] or [])]
            pool += [p for _, res, _ in AGENT.cache for p in res]
            final = next((p for p in pool if p["product_id"] == final_id), None)
            result["final"] = product(final) if final else {"product_id": final_id}
            result["final_matches_commit"] = bool(committed) and final_id == committed["product_id"]
        result["searches"] = TOOLS.searches
        result["ms"] = round(1000 * (time.perf_counter() - t0), 2)
        return result


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if urlsplit(self.path).path in ("/", "/index.html"):
            self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        else:
            self._send(404, "not found", "text/plain")

    def do_POST(self):
        if self.path != "/api/run":
            return self._send(404, "not found", "text/plain")
        try:
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            words = [w for w in req.get("words", []) if w.strip()][:60]
            if req.get("spoken"):
                words = fix_spoken_brands(words)
            res = run(words, bool(req.get("finish")))
            res["heard"] = words
            self._send(200, json.dumps(res, ensure_ascii=False), "application/json")
        except Exception as e:  # keep the demo alive and show the problem in the page
            self._send(500, json.dumps({"error": f"{type(e).__name__}: {e}"}), "application/json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{args.port}"
    print(f"AgentX demo running at {url}  (Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
