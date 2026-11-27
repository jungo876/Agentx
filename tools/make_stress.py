"""Generate an out-of-distribution stress set in dev.jsonl's format.

The hidden test set has "some wording you will not find in dev.jsonl". This writes requests
over the same catalogue with different templates, synonyms, correction styles (inline and at
the very end), late constraints and Hindi-English, so we can check that the agent keeps
zero wrong commits on wording it was not tuned on.

    python tools/make_stress.py --n 600 --seed 7 > outputs/stress.jsonl
    python kit/evaluate.py --agent agent.py --data outputs/stress.jsonl --no-baseline
"""
import argparse
import csv
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.stdout.reconfigure(encoding="utf-8")

CAT_WORDS = {
    "running shoes": ["running shoes", "runners", "trainers", "jogging shoes", "sports shoes", "running sneakers"],
    "sneakers": ["sneakers", "casual shoes", "casual sneakers"],
    "sandals": ["sandals", "slides", "floaters", "flip flops", "slippers", "chappals"],
    "t-shirts": ["t-shirt", "tee", "tshirt", "t shirt", "tee shirt"],
    "shirts": ["shirt", "casual shirt", "formal shirt"],
    "jeans": ["jeans", "denims", "pair of jeans"],
    "dresses": ["dress", "frock", "one piece"],
    "kurtas": ["kurta", "kurti"],
    "hoodies": ["hoodie", "hooded sweatshirt", "sweatshirt"],
    "jackets": ["jacket", "windcheater"],
    "track pants": ["track pants", "joggers", "trackpants", "sweatpants"],
    "backpacks": ["backpack", "rucksack", "bag pack", "school bag"],
    "caps": ["cap", "baseball cap", "hat"],
    "headphones": ["headphones", "headset", "earphones"],
    "watches": ["watch", "wrist watch", "wristwatch"],
    "wallets": ["wallet", "purse", "card holder"],
}
COL_WORDS = {"navy": ["navy", "navy blue", "dark blue"], "grey": ["grey", "gray", "charcoal"],
             "olive": ["olive", "olive green"], "gold": ["gold", "golden"], "beige": ["beige", "cream"],
             "maroon": ["maroon", "wine"]}
HINDI_COL = {"black": "kaala", "white": "safed", "red": "laal", "blue": "neela", "green": "hara",
             "yellow": "peela", "pink": "gulabi", "brown": "bhura", "gold": "sunehra"}
SIZE_WORDS = {"XS": ["XS", "extra small"], "S": ["S", "small"], "M": ["M", "medium"], "L": ["L", "large"],
              "XL": ["XL", "extra large", "x-large"], "XXL": ["XXL", "2XL", "double XL"]}
NUM = {6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten", 11: "eleven"}
HINDI_NUM = {6: "chhe", 7: "saat", 8: "aath", 9: "nau", 10: "das", 11: "gyarah"}
OPEN = ["", "", "i want", "need", "show me", "looking for", "could you get me", "any",
        "please find", "do you stock", "i am searching for", "hello, i need", "yo, got any"]
CLOSE = ["", "", "", "for my sister", "for a trip", "thanks a lot", "please", "for college",
         "if it's in stock", "as a birthday gift", "need it by friday", "nothing fancy"]
MARK_INLINE = ["no wait,", "sorry,", "I mean", "actually", "oops,", "make that", "or rather",
               "scratch that,", "hold on,", "no no,", "my bad,", "change that to"]
MARK_END = ["sorry, I meant", "wait, I meant", "actually, make it", "no, change that to",
            "hold on, I meant", "my bad, I meant", "oh wait, make it"]
HINDI_MARK = ["nahi,", "matlab", "nahi nahi,"]


def nice_budget(price, rng):
    steps = [500, 700, 800, 900, 1000, 1100, 1200, 1500, 1700, 2000, 2300, 2500, 3000, 3500,
             4000, 4500, 5000, 5500, 6000, 6500, 7000, 7500, 8000, 9000, 10000]
    ok = [s for s in steps if s >= price]
    return rng.choice(ok[:3]) if ok else None


def say_price(v, rng, hindi=False):
    if hindi:
        if v % 1000 == 0:
            return f"{['', 'ek', 'do', 'teen', 'chaar', 'paanch', 'chhe', 'saat', 'aath', 'nau', 'das'][v // 1000]} hazaar"
        if v < 2000 and v % 100 == 0:
            return {500: "paanch sau", 700: "saat sau", 800: "aath sau", 900: "nau sau",
                    1100: "gyarah sau", 1200: "barah sau", 1500: "pandrah sau", 1700: "satrah sau"}.get(v, str(v))
        return str(v)
    form = rng.random()
    if form < 0.35:
        return str(v)
    if form < 0.5:
        return f"{v:,}"
    if form < 0.65 and v % 100 == 0:
        return f"{v / 1000:g}k"
    if form < 0.8:
        return f"rs {v}"
    return words_for(v)


def words_for(v):
    ones = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
            "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen",
            "eighteen", "nineteen"]
    tens = {20: "twenty", 30: "thirty", 40: "forty", 50: "fifty", 60: "sixty", 70: "seventy",
            80: "eighty", 90: "ninety"}
    if v % 1000 == 0:
        return f"{ones[v // 1000]} thousand"
    h = v // 100
    if h < 20:
        return f"{ones[h]} hundred"
    return f"{tens[h // 10 * 10]}{' ' + ones[h % 10] if h % 10 else ''} hundred"


def phrase(slot, value, rng, hindi=False, cat=None):
    if slot == "category":
        return rng.choice(CAT_WORDS[value])
    if slot == "colour":
        if hindi and value in HINDI_COL and rng.random() < 0.7:
            return HINDI_COL[value]
        w = rng.choice(COL_WORDS.get(value, [value]))
        return rng.choice([w, w, f"in {w}"])
    if slot == "brand":
        return rng.choice([value, f"by {value}", f"from {value}", f"{value} brand", f"only {value}"])
    if slot == "size":
        if value.isdigit():
            n = int(value)
            if cat == "jeans":
                return rng.choice([f"waist {n}", f"{n} waist", f"size {n}"])
            if hindi and rng.random() < 0.6:
                return f"{HINDI_NUM[n]} number"
            return rng.choice([f"size {n}", f"UK {n}", f"size {NUM[n]}", f"{n} UK"])
        w = rng.choice(SIZE_WORDS[value])
        return rng.choice([f"size {w}", f"{w} size", w if len(w) > 2 else f"size {w}"])
    if slot == "max_price":
        p = say_price(value, rng, hindi)
        if hindi:
            return rng.choice([f"{p} tak", f"{p} se kam", f"{p} ke andar"])
        return f"{rng.choice(['under', 'below', 'within', 'max', 'up to', 'budget', 'not more than', 'less than', 'at most'])} {p}"
    raise ValueError(slot)


def unique(cat, f):
    hits = [p for p in cat if all(
        (p["price"] <= v) if k == "max_price" else (p[k].lower() == str(v).lower())
        for k, v in f.items())]
    return hits


def wrong_value(slot, value, cat_rows, p, rng):
    pool = sorted({q[slot] for q in cat_rows if q["category"] == p["category"] and q[slot] and q[slot] != value})
    return rng.choice(pool) if pool else None


def make(cat_rows, rng, i):
    p = rng.choice(cat_rows)
    f = {"category": p["category"], "colour": p["colour"]}
    order = ["brand", "size", "max_price"]
    rng.shuffle(order)
    for slot in order:
        if slot == "size" and not p["size"]:
            continue
        if len(unique(cat_rows, f)) == 1 and rng.random() < 0.5:
            break
        if slot == "max_price":
            b = nice_budget(p["price"], rng)
            if b:
                f["max_price"] = b
        else:
            f[slot] = p[slot]
    if len(unique(cat_rows, f)) != 1:
        for slot in ("size", "brand"):
            if p[slot]:
                f[slot] = p[slot]
        if len(unique(cat_rows, f)) != 1:
            return None
    hindi = rng.random() < 0.15
    slots = list(f)
    rng.shuffle(slots)
    # colour usually before category, as people say it
    if slots.index("colour") > slots.index("category") and rng.random() < 0.6:
        slots.remove("colour")
        slots.insert(slots.index("category"), "colour")
    parts = [phrase(s, f[s], rng, hindi, p["category"]) for s in slots]
    tags = []
    if hindi:
        tags.append("code_mixed")
    # a late constraint: say the last slot after a pause
    if len(slots) > 2 and rng.random() < 0.25:
        parts[-1] = rng.choice(["oh, and", "also,", "one more thing,", "and make sure it's"] if not hindi else ["aur haan,", "ek aur baat,"]) + " " + parts[-1]
        tags.append("late_constraint")
    # a correction: inline (wrong value then marker then right) or at the very end
    if rng.random() < 0.3:
        slot = rng.choice([s for s in slots if s in ("colour", "size", "brand")])
        bad = wrong_value(slot, f[slot], cat_rows, p, rng)
        if bad:
            k = slots.index(slot)
            right = parts[k]
            wrong = phrase(slot, bad, rng, hindi, p["category"])
            if rng.random() < 0.5:
                mk = rng.choice(HINDI_MARK if hindi else MARK_INLINE)
                parts[k] = f"{wrong} {mk} {right}"
            else:
                parts[k] = wrong
                end_mk = rng.choice(HINDI_MARK if hindi else MARK_END)
                parts.append(f"{end_mk} {right}")
            tags.append("correction")
    text = " ".join(x for x in [rng.choice(OPEN), *parts, rng.choice(CLOSE)] if x)
    if hindi:
        text = rng.choice(["mujhe", "bhaiya,", "mere liye"]) + " " + text + " " + rng.choice(["chahiye", "dikhao na", "milega?"])
    gold = {"category": f["category"], "colour": f["colour"], "size": f.get("size"),
            "brand": f.get("brand"), "max_price": f.get("max_price")}
    return {"id": f"stress-{i:04d}", "text": text, "words": text.split(), "filters": gold,
            "target": p["product_id"], "tags": tags}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=600)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    with open(ROOT / "kit" / "catalogue.csv", newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        r["price"] = int(r["price"])
    rng = random.Random(args.seed)
    out, i = [], 0
    while len(out) < args.n:
        r = make(rows, rng, i)
        i += 1
        if r:
            out.append(r)
    for r in out:
        print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
