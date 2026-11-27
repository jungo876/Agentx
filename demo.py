"""Watch the agent think, one word at a time.

    python demo.py "black running shoes size nine under four thousand for my brother"
    python demo.py --dev dev-0274            # replay a request from kit/dev.jsonl
    python demo.py --delay 0.4 "..."         # slow it down for a screen recording
    python demo.py                           # type your own requests
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "kit"))
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from agent import Agent  # noqa: E402
from evaluate import Tools  # noqa: E402

BOLD, DIM, GREEN, YELLOW, RED, CYAN, RESET = ("\033[1m", "\033[2m", "\033[32m", "\033[33m",
                                              "\033[31m", "\033[36m", "\033[0m")


def show_filters(f):
    parts = []
    for k in ("category", "colour", "size", "brand", "max_price"):
        if f.get(k) is not None:
            v = f"₹{f[k]}" if k == "max_price" else f[k]
            parts.append(f"{k}={v}")
    return ", ".join(parts) or "-"


def run(agent, tools, words, delay=0.0, target=None):
    tools.searches = 0
    agent.start("demo")
    print()
    for t, w in enumerate(words, 1):
        out = agent.observe(w)
        word, why, n, conf = agent.log[-1]
        cands = "?" if n is None else str(n)
        colour = GREEN if "commit" in out else (YELLOW if "correction" in why or "changed" in why else DIM)
        line = (f"  {t:2d}  {BOLD}{w:<14}{RESET} {CYAN}{show_filters(out['filters']):<62}{RESET}"
                f" cands {cands:>3}  conf {conf:4.2f}  {colour}{why}{RESET}")
        print(line)
        if "commit" in out:
            pid = out["commit"]
            p = next(c for s in agent.states for c in (s["cands"] or []) if c["product_id"] == pid)
            print(f"      {GREEN}{BOLD}→ COMMIT {pid}: {p['title']} (size {p['size'] or '-'}, ₹{p['price']}) "
                  f"with {len(words) - t} words still to come{RESET}")
        time.sleep(delay)
    final = agent.finish()
    verdict = ""
    if target:
        verdict = f"  {GREEN}correct{RESET}" if final == target else f"  {RED}wrong (target {target}){RESET}"
    note = "confirmed by the full request" if final == agent.committed else "decided at the end"
    print(f"\n  final answer {BOLD}{final}{RESET} ({note}); searches used: {tools.searches}{verdict}\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("text", nargs="*")
    ap.add_argument("--dev", help="replay a dev.jsonl request by id")
    ap.add_argument("--delay", type=float, default=0.0)
    args = ap.parse_args()
    tools = Tools()
    agent = Agent(tools)
    if args.dev:
        for line in open(ROOT / "kit" / "dev.jsonl", encoding="utf-8"):
            r = json.loads(line)
            if r["id"] == args.dev:
                print(f"{BOLD}{r['id']}{RESET} {r['tags']}: {r['text']}")
                run(agent, tools, r["words"], args.delay, r["target"])
                return
        sys.exit(f"no request {args.dev}")
    if args.text:
        run(agent, tools, " ".join(args.text).split(), args.delay)
        return
    print("Type a shopping request (empty line to quit).")
    while True:
        try:
            text = input("> ").strip()
        except EOFError:
            break
        if not text:
            break
        run(agent, tools, text.split(), args.delay)


if __name__ == "__main__":
    main()
