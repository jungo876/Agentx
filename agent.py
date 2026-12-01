"""AgentX: an anticipatory shopping agent for the Techfest 2026-27 AgentX challenge.

    python kit/evaluate.py --agent agent.py

Per word:
  1. Re-parse the request so far (agentx/nlu.py): filters, plus a role for every token.
  2. Candidates: one counted search fetches the full candidate set once the request is
     specific enough; later words narrow that set locally, so a request usually costs a
     single search.
  3. Commit rule ("one clean word of lookahead"): commit to product X at word t when
       - the reading `lookahead` words ago already left exactly one product, X;
       - none of the words since then could be a correction: no correction marker
         ("sorry", "I meant", "nahi"...), no negation, no unknown word, no cue that
         re-states a slot we already have, and no slot was overwritten;
       - X still fits everything said up to word t.
     A budget or a new filter arriving after that point can only narrow the set, so it
     never invalidates X; a correction is always announced, so one clean word is the check.
finish() re-reads the whole request and returns the best match for all of it (searching
again, and relaxing filters, only if the cached set does not cover it).
"""
import csv
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from agentx.nlu import Lexicon, Parser, split_word  # noqa: E402

CATALOGUE = HERE / "kit" / "catalogue.csv"

CUE_SLOT = {"cue_brand": "brand", "cue_colour": "colour", "cue_price": "max_price",
            "cue_size": "size"}
# Token roles that may follow the decisive word without casting doubt on it.
# Words that announce an extra detail (which can only narrow the choice), not a change.
ADDITION_WORDS = {"also", "oh", "aur", "additionally", "plus", "thing"}
CLEAN = {"safe_tail", "neutral", "attach", "content"} | set(CUE_SLOT)


def _words(text):
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def _catalogue_path():
    """Prefer the catalogue the evaluator's search.py uses; fall back to our kit/ copy."""
    try:
        import search
        if Path(search.CATALOGUE_PATH).exists():
            return Path(search.CATALOGUE_PATH)
    except ImportError:
        pass
    return CATALOGUE


def load_vocabulary(path=None):
    """The catalogue is read once, for vocabulary only (brands, colours, sizes, categories).
    Products are only ever looked up through counted searches."""
    with open(path or _catalogue_path(), newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


class Agent:
    """Config knobs:
        lookahead       clean words required after the decisive word before committing (>=1)
        max_searches    cap on searches per request: the tunable "wasted search" limit
        fetch_k         products one search may return (the candidate-set page size)
        min_specific    filters (of category/colour/brand/size) needed before searching
    """

    def __init__(self, tools, lookahead=1, max_searches=4, fetch_k=50, min_specific=2,
                 commit_on="tail", close_on_addition=False, close_after_correction=True,
                 instant_after_correction=False):
        self.tools = tools
        self.lex = Lexicon(load_vocabulary())
        self.parser = Parser(self.lex)
        self.lookahead = lookahead
        self.max_searches = max_searches
        self.fetch_k = fetch_k
        self.min_specific = min_specific
        self.close_on_addition = close_on_addition
        self.close_after_correction = close_after_correction
        self.instant_after_correction = instant_after_correction
        # which kinds of word may close the lookahead and trigger the commit
        self.commit_roles = {"tail": {"safe_tail"},
                             "neutral": {"safe_tail", "neutral"},
                             "cue": {"safe_tail", "neutral"} | set(CUE_SLOT),
                             "any": CLEAN}[commit_on]

    # ------------------------------------------------------------------ lifecycle
    def start(self, request_id):
        self.request_id = request_id
        self.tokens = []
        self.n_words = 0
        self.cache = []          # (filters used, results, complete?)
        self.searches = 0
        self.committed = None
        self.states = []         # per word: dict(parse, cands, clean)
        self.log = []

    def observe(self, word):
        new = split_word(word, self.n_words)
        self.tokens += new
        self.n_words += 1
        P = self.parser.parse(self.tokens)
        prev = self.states[-1]["parse"] if self.states else None
        clean, closing, why = self.read_word(P, prev, len(new))
        cands = self.candidates(P, allow_search=clean or not self.states)
        self.states.append({"parse": P, "cands": cands, "clean": clean, "closing": closing})

        out = {"filters": P.report(), "confidence": round(self.confidence(), 3)}
        x = self.decision()
        if x and self.committed is None:
            self.committed = x
            out["commit"] = x
            why = "commit"
        self.log.append((word, why, None if cands is None else len(cands), out["confidence"]))
        return out

    def finish(self):
        P = self.parser.parse(self.tokens)
        text = " ".join(t.raw for t in self.tokens)
        return self.best_for(P, text) or self.committed

    # ------------------------------------------------------------------ the policy
    def read_word(self, P, prev, n_new):
        """Classify the word just heard -> (clean, closing, reason).

        clean:   it cannot be (the start of) a correction, so whatever was pinned down
                 before it still stands;
        closing: it is also the kind of word allowed to trigger a commit (commit_on).
        """
        if P.open_marker:
            return False, False, "correction open"
        if P.pending_marker:
            return False, False, "could start a correction"
        first_new = len(P.tokens) - n_new
        if any(st < first_new < en for st, en, _, _ in P.history):
            return False, False, "continues the last filter"      # "navy| blue", "size 9| UK"
        if prev is not None and P.overwrites > prev.overwrites:
            return False, False, "a slot changed"
        for k in range(first_new, len(P.tokens)):
            role = P.roles[k]
            if role not in CLEAN:
                return False, False, f"'{P.tokens[k].text}' is {role}"
            if role in CUE_SLOT and prev is not None and prev.filters.get(CUE_SLOT[role]) is not None:
                return False, False, f"'{P.tokens[k].text}' re-states {CUE_SLOT[role]}"
        roles = {P.roles[k] for k in range(first_new, len(P.tokens))}
        closing = bool(roles & self.commit_roles)
        # Once a correction has been made and resolved, shoppers do not correct again:
        # plain filler is then enough to close.
        if not closing and P.corrections and roles <= {"neutral", "safe_tail"}:
            closing = True
        if not closing and self.close_after_correction and P.corrections:
            closing = True
        if not closing and self.close_on_addition:
            words = {P.tokens[k].text for k in range(first_new, len(P.tokens))}
            if words & ADDITION_WORDS:          # "also", "oh, and", "one more thing", "aur haan"
                closing = True
        return True, closing, "clean" if closing else "clean, not closing"

    def decision(self):
        """Product to commit to now, or None."""
        cur = self.states[-1]
        if (self.instant_after_correction and cur["parse"].corrections and not cur["parse"].pending
                and not cur["parse"].unknown and cur["clean"] is not None
                and cur["cands"] is not None and len(cur["cands"]) == 1):
            return cur["cands"][0]["product_id"]
        L = self.lookahead
        if len(self.states) <= L:
            return None
        base = self.states[-1 - L]
        if base["parse"].open_marker or base["parse"].pending:
            return None
        if base["cands"] is None or len(base["cands"]) != 1:
            return None
        # "nike shoes": a brand-like word we do not stock. Never show a substitute as if it
        # were what they asked for; finish() still returns the closest match.
        if self.states[-1]["parse"].unknown:
            return None
        if not all(s["clean"] for s in self.states[-L:]) or not self.states[-1]["closing"]:
            return None
        x = base["cands"][0]
        if not self.matches(x, self.states[-1]["parse"]):
            return None
        return x["product_id"]

    def confidence(self):
        """Probability-like score that the current best guess is the target (for analysis)."""
        s = self.states[-1]
        if not s["cands"]:
            return 0.0
        p = 1.0 / len(s["cands"])
        recent = self.states[-self.lookahead:]
        return p if all(r["clean"] for r in recent) and not s["parse"].pending else p * 0.5

    # ------------------------------------------------------------------ candidates
    def specificity(self, P):
        f = P.filters
        return sum(f.get(k) is not None for k in ("category", "colour", "brand", "size"))

    def matches(self, p, P):
        f = P.filters
        if f.get("category") and p["category"].lower() not in f["category"]:
            return False
        for k in ("colour", "brand", "size"):
            want = f.get(k)
            if want is None:
                pass
            elif isinstance(want, frozenset):                 # "black or white"
                if p[k].lower() not in {str(w).lower() for w in want}:
                    return False
            elif p[k].lower() != str(want).lower():
                return False
            if p[k] and p[k] in P.excluded.get(k, ()):
                return False
        if f.get("max_price") is not None and p["price"] > f["max_price"]:
            return False
        if f.get("min_price") is not None and p["price"] < f["min_price"]:
            return False
        return True

    def covers(self, used, P):
        """Does a complete earlier result set contain every product that fits P?"""
        cur = P.search_filters()
        for k, v in used.items():
            if k == "max_price":
                if cur.get("max_price") is None or cur["max_price"] > v:
                    return False
            elif k == "min_price":
                if cur.get("min_price") is None or cur["min_price"] < v:
                    return False
            elif str(cur.get(k, "")).lower() != str(v).lower():
                return False
        return True

    def candidates(self, P, allow_search):
        for used, results, complete in self.cache:
            if complete and self.covers(used, P):
                return [p for p in results if self.matches(p, P)]
        if not allow_search or P.pending or P.open_marker or self.specificity(P) < self.min_specific:
            return None
        if self.searches >= self.max_searches - 1:      # keep one search for finish()
            return None
        return self.search(P)

    def search(self, P, filters=None):
        filters = P.search_filters() if filters is None else filters
        query = " ".join(t.text for t in P.tokens)
        results = self.tools.search(query, filters, k=self.fetch_k)
        self.searches += 1
        self.cache.append((dict(filters), results, len(results) < self.fetch_k))
        return [p for p in results if self.matches(p, P)]

    def best_for(self, P, text):
        """Final answer for the full request: exact match first, then relax step by step."""
        cands = self.candidates(P, allow_search=False)
        if cands is None:
            cands = self.search(P)
        if not cands:
            for drop in ("min_price", "max_price", "size", "brand", "colour"):
                if P.filters.get(drop) is None:
                    continue
                P.filters.pop(drop)
                cands = self.candidates(P, allow_search=False)
                if cands is None:
                    cands = self.search(P)
                if cands:
                    break
        if not cands:
            return None
        if P.sort:                                        # "cheapest ...", "most expensive ..."
            cands.sort(key=lambda p: p["price"] if P.sort == "asc" else -p["price"])
            return cands[0]["product_id"]
        q = _words(text)
        cands.sort(key=lambda p: (-len(q & _words(" ".join(str(p[k]) for k in
                   ("title", "brand", "category", "colour", "size", "description")))), p["price"]))
        return cands[0]["product_id"]
