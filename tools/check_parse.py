"""Development aid: compare the parser's reading of each full dev request with the gold filters.

    python tools/check_parse.py [--all]
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from agent import load_vocabulary  # noqa: E402
from agentx.nlu import Lexicon, Parser, split_word  # noqa: E402

parser = Parser(Lexicon(load_vocabulary()))
show_all = "--all" in sys.argv
bad = 0
reqs = [json.loads(l) for l in open(ROOT / "kit" / "dev.jsonl", encoding="utf-8")]
for r in reqs:
    toks = []
    for i, w in enumerate(r["words"]):
        toks += split_word(w, i)
    P = parser.parse(toks)
    got = P.report()
    gold = r["filters"]
    diff = {k: (got.get(k), gold.get(k)) for k in gold if str(got.get(k)).lower() != str(gold.get(k)).lower()}
    if diff or show_all:
        bad += bool(diff)
        print(r["id"], r["tags"], r["text"])
        for k, (g, want) in diff.items():
            print(f"     {k}: got {g!r}  want {want!r}")
        if show_all:
            print("     ", " ".join(f"{t.text}/{role}" for t, role in zip(P.tokens, P.roles)))
print(f"\n{bad} of {len(reqs)} requests with a filter mismatch")
