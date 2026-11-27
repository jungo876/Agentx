"""Score agent settings side by side with the kit's own scorer (evaluate.run / summarise).

    python tools/tune.py lookahead=1 lookahead=2 "lookahead=1 max_searches=2"
"""
import functools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kit"))
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

import evaluate  # noqa: E402
from agent import Agent  # noqa: E402


def parse_cfg(s):
    cfg = {}
    for part in s.split():
        k, v = part.split("=")
        cfg[k] = int(v) if v.lstrip("-").isdigit() else v
    return cfg


def main():
    data = ROOT / "kit" / "dev.jsonl"
    reqs = [json.loads(l) for l in open(data, encoding="utf-8")]
    for spec in sys.argv[1:] or [""]:
        cfg = parse_cfg(spec)
        cls = functools.partial(Agent, **cfg)
        res, _ = evaluate.run(cls, reqs)
        s = evaluate.summarise(res)
        wrong = [r["id"] for r in res if r["wrong_commits"]]
        print(f"{spec or 'default':32} score {s['score']:5.1f}  acc {s['accuracy']:.3f}  "
              f"wrong {s['wrong_commits']}  early {s['early_share']:.1%}  "
              f"searches {s['searches']:.2f}  {wrong}")


if __name__ == "__main__":
    main()
