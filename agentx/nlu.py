"""Incremental request understanding: words so far -> filters, plus how safe the reading is.

The parser is stateless: every new word re-parses the whole prefix (requests are ~13 words,
so this costs microseconds). Re-parsing from scratch makes corrections ("black, no wait,
white") and multi-word phrases ("navy" -> "navy blue") fall out naturally: the latest
mention of a slot wins, and longest-match phrases are always seen in full.

Besides the filters, the parse labels every token with a *role*. The commit policy in
agent.py uses those roles to decide whether the shopper has moved past the last filter
word without starting a correction.
"""
import re
from dataclasses import dataclass, field

# --------------------------------------------------------------------------------------
# Vocabulary. Catalogue values are added automatically in Lexicon.__init__; these are the
# synonyms a shopper uses for them (English, Indian English and Hinglish).
# --------------------------------------------------------------------------------------

SHOES = ("running shoes", "sneakers")

CATEGORY_SYNONYMS = {
    "running shoes": ["running shoes", "running shoe", "runners", "runner", "running sneakers",
                      "running sneaker", "jogging shoes", "jogging shoe", "jogging sneakers",
                      "sports shoes", "sport shoes", "sports shoe", "trainers", "running trainers",
                      "road running shoes"],
    "sneakers": ["sneakers", "sneaker", "casual shoes", "casual shoe", "casual sneakers",
                 "casual sneaker", "lifestyle shoes", "street shoes", "canvas shoes", "kicks"],
    "sandals": ["sandals", "sandal", "slides", "slide", "floaters", "floater", "flip flops",
                "flip-flops", "flipflops", "flip flop", "slippers", "slipper", "chappal",
                "chappals", "chappal", "sliders"],
    "t-shirts": ["t-shirt", "t-shirts", "tshirt", "tshirts", "t shirt", "t shirts", "tee", "tees",
                 "tee shirt", "tee shirts", "tee-shirt", "teeshirt", "t-shirts"],
    "shirts": ["shirt", "shirts", "casual shirt", "casual shirts", "formal shirt", "formal shirts",
               "denim shirt", "linen shirt", "oxford shirt", "button down shirt", "button-down shirt"],
    "jeans": ["jeans", "jean", "denims", "denim", "pair of jeans", "denim jeans", "pairs of jeans"],
    "dresses": ["dress", "dresses", "frock", "frocks", "gown", "gowns", "one piece", "one-piece",
                "shirt dress", "midi dress", "wrap dress"],
    "kurtas": ["kurta", "kurtas", "kurti", "kurtis", "kurtha"],
    "hoodies": ["hoodie", "hoodies", "hoody", "hooded sweatshirt", "hooded sweatshirts",
                "sweatshirt", "sweatshirts", "hooded sweat shirt", "sweat shirt", "zip hoodie"],
    "jackets": ["jacket", "jackets", "windcheater", "windcheaters", "wind cheater", "bomber",
                "bomber jacket", "puffer", "puffer jacket", "rain jacket", "raincoat", "denim jacket",
                "quilted jacket"],
    "track pants": ["track pants", "trackpants", "track pant", "trackpant", "joggers", "jogger",
                    "sweatpants", "sweat pants", "track bottoms", "track pyjamas", "lowers"],
    "backpacks": ["backpack", "backpacks", "back pack", "back packs", "bag pack", "bagpack",
                  "bagpacks", "bag packs", "rucksack", "rucksacks", "school bag", "laptop bag",
                  "college bag", "daypack", "bag", "bags"],
    "caps": ["cap", "caps", "baseball cap", "baseball caps", "hat", "hats", "topi", "running cap",
             "trucker cap"],
    "headphones": ["headphones", "headphone", "headset", "headsets", "earphones", "earphone",
                   "over-ear headphones", "headfones", "head phones"],
    "watches": ["watch", "watches", "wrist watch", "wristwatch", "wrist watches", "wristwatches",
                "ghadi", "ghadee", "timepiece"],
    "wallets": ["wallet", "wallets", "purse", "purses", "card holder", "cardholder", "billfold",
                "batua"],
}
# "shoes" alone could be either kind of shoe: keep both until something narrows it.
AMBIGUOUS_CATEGORIES = {
    "shoes": SHOES, "shoe": SHOES, "joote": SHOES, "juta": SHOES, "jootey": SHOES, "jutey": SHOES,
    "joota": SHOES, "footwear": SHOES + ("sandals",),
}

COLOUR_SYNONYMS = {
    "black": ["black", "kaala", "kala", "kaali", "kali", "kaale", "kale", "jet black"],
    "white": ["white", "safed", "safaid", "sufaid", "off white", "off-white", "cream white"],
    "red": ["red", "laal", "lal", "crimson", "scarlet"],
    "blue": ["blue", "neela", "nila", "neeli", "nili", "neele", "light blue", "sky blue",
             "royal blue", "aasmani"],
    "navy": ["navy", "navy blue", "dark blue", "navyblue"],
    "green": ["green", "hara", "hari", "haraa", "hare"],
    "olive": ["olive", "olive green", "khaki green", "army green"],
    "grey": ["grey", "gray", "charcoal", "slate", "ash", "grey colour", "sleti"],
    "brown": ["brown", "bhura", "bhoora", "bhure", "chocolate", "coffee"],
    "beige": ["beige", "cream", "off-cream", "sand", "khaki"],
    "yellow": ["yellow", "peela", "pila", "peeli", "pili", "mustard"],
    "maroon": ["maroon", "wine", "burgundy", "dark red"],
    "pink": ["pink", "gulabi", "rose", "baby pink"],
    "gold": ["gold", "golden", "sunehra", "sunhera", "sunehri"],
    "silver": ["silver", "chandi", "silvery", "steel"],
    "tan": ["tan", "camel", "tan brown"],
}

LETTER_SIZES = {
    "xs": ["xs", "extra small", "x-small", "xsmall", "x small", "extra-small"],
    "s": ["s", "small", "sm"],
    "m": ["m", "medium", "med"],
    "l": ["l", "large"],
    "xl": ["xl", "extra large", "x-large", "xlarge", "x large", "extra-large"],
    "xxl": ["xxl", "2xl", "double xl", "xx-large", "xx large", "double extra large",
            "extra extra large", "xxlarge", "2 xl"],
}

PRICE_MAX_CUES = ["under", "below", "less than", "lesser than", "within", "max", "maximum",
                  "up to", "upto", "budget", "budget of", "budget is", "not more than",
                  "no more than", "not over", "not above", "at most", "atmost", "for under",
                  "for below", "cheaper than", "lower than", "within budget of", "around",
                  "max budget", "budget around", "price under", "priced under", "only under",
                  "within rs"]
PRICE_MIN_CUES = ["above", "over", "more than", "at least", "atleast", "minimum", "min",
                  "starting from"]
PRICE_POST = ["rupees", "rupee", "rs", "inr", "bucks", "rupaye", "rupay", "rupiya", "rupaiye",
              "tak", "se kam", "ke andar", "ke neeche", "ke niche", "se neeche", "andar", "only"]
# Hindi postpositions that turn a preceding number into a budget even without a cue word.
PRICE_POST_STRONG = {"rupees", "rupee", "rs", "inr", "bucks", "rupaye", "rupay", "rupiya",
                     "rupaiye", "tak", "se kam", "ke andar", "ke neeche", "ke niche", "se neeche"}
CURRENCY = {"rs", "rs.", "inr", "₹", "rupees", "rupee"}
SIZE_PRE = ["size", "uk", "us", "eu", "waist", "sz", "size uk", "uk size", "number", "no"]
SIZE_POST = ["uk", "waist", "size", "number", "no", "inch", "inches"]

# A correction is announced by one of these. Seeing one means "something said before is
# being taken back"; until a new value arrives the reading is not safe to act on.
MARKERS = ["no wait", "wait", "oops", "sorry", "i mean", "i meant", "actually", "make that",
           "make it", "change that to", "change it to", "change that", "change it", "or rather",
           "rather", "no no", "nahi", "nahin", "nai", "matlab", "scratch that", "instead",
           "not that", "correction", "hold on", "my bad", "err", "on second thought",
           "i said", "no sorry", "nope", "not this", "galti", "galat", "maaf", "sorry i meant",
           "let me change", "switch to", "replace", "better make it", "i'd rather",
           # a filler word followed by a take-back: "oh wait", "um no", "hmm actually"
           "oh wait", "oh no", "oh sorry", "oh actually", "um no", "uh no", "umm no", "hmm no",
           "um wait", "uh wait", "hmm wait", "um actually", "uh actually", "hmm actually",
           "um sorry", "uh sorry", "and actually", "no actually", "actually no", "wait no"]
# Words that can only *start* a marker: they are not safe to commit on.
MARKER_PREFIXES = {"no", "i", "or", "make", "change", "scratch", "hold", "my", "on", "let",
                   "switch", "better", "not"}

NEGATIONS = ["not", "except", "anything but", "but not", "without", "other than", "no"]
# Multi-word negations: "anything but red", "other than Pacevo", "except black".
NEGATION_PHRASES = ["not", "except", "except for", "anything but", "anything except", "but not",
                    "without", "other than", "apart from", "any colour but", "any color but",
                    "any brand but", "any brand except", "any colour except", "any color except"]
# "cheapest black backpack" / "most expensive watch": how to rank if several products fit.
SORT_WORDS = {"cheapest": "asc", "cheaper": "asc", "lowest price": "asc", "least expensive": "asc",
              "sabse sasta": "asc", "sasta": "asc", "budget friendly": "asc", "affordable": "asc",
              "most expensive": "desc", "costliest": "desc", "priciest": "desc", "premium": "desc",
              "sabse mehenga": "desc", "mehenga": "desc", "best quality": "desc"}
# Ordinary words that must never be "corrected" into a brand, colour or category by the
# typo matcher ("while" is one letter from "white", "match" from "watch").
COMMON_WORDS = set("""
while which where white there their these those about above after again against also among
another anything anyone around because before being below between both brand bring
cannot could couldnt doing during each either every first found friend from given going
gonna great green have having hello here however inside into itself just kind know
large later least leave less like little looking make many match catch batch patch latch
maybe means might mind more most much must need never next nice night none nothing
often only other otherwise ours over perhaps please pretty quite rather really right
same should show shown since size small some something soon sorry still such sure
than thank thanks that then thing things think this though three through today together
tomorrow under until upon very want wanted wants well were what when whether whose why
will wish with within without would wouldnt yeah your yours block slack greet
crown grown frown beans meant blame black blank blue blues brown brink grey
greed grade sneak sneaks shoes shoe short shorts shirts shirt skirt skirts heels
watch watches wallet wallets jacket jackets dress dresses jeans hoodie hoodies cap caps
loose looks lovely latest newest model models style styles colour colours color colors
needs needed price prices cost costs pair pairs piece pieces mujhe chahiye dikhao
bhaiya acha accha haan nahi kuch bhi wala wali hain aapke paas mere liye
monday tuesday wednesday thursday friday saturday sunday weekend tonight morning evening
january february march april june july august september october november december
diwali holi christmas festival find stock buy order show see get got give send deliver
search looking browse check compare suggest recommend fancy plain simple nice good best
""".split())

# Tail fillers: once the shopper says these, the filters are usually done.
SAFE_TAIL = {"for", "as", "need", "needed", "nothing", "if", "please", "pls", "plz", "thanks",
             "thank", "thx", "milega", "chahiye", "chaiye", "chahie", "hai", "kya", "dikhao",
             "na", "hoga", "milegi", "milenge", "dedo", "de", "do", "gift", "wedding", "office",
             "gym", "my", "this", "week", "today", "tomorrow", "urgently", "urgent", "asap",
             "too", "flashy", "party", "college", "birthday", "brother", "dad", "mom", "sister",
             "wife", "husband", "friend", "son", "daughter", "it", "you", "have", "trip",
             "travel", "school", "work", "daily", "use", "wear", "available", "in stock",
             "kar", "dena", "sakte", "ho", "bhi"}
# Fillers that are harmless in the gap but are not a signal by themselves.
NEUTRAL = {"and", "oh", "also", "um", "umm", "uh", "hmm", "like", "so", "ok", "okay", "aur",
           "haan", "han", "one", "more", "thing", "ek", "baat", "just", "any", "some", "with",
           "of", "a", "an", "the", "only", "brand", "ka", "ki", "ke", "wala", "wali", "wale",
           "colour", "color", "in", "by", "from", "size", "under", "below", "within", "max",
           "budget", "less", "than", "not", "up", "to", "upto", "pair", "rs", "rupees", "make",
           "sure", "it's", "its", "has", "be", "is", "that", "please,", "yeah", "well", "also,"}

NUMBER_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
    # Hindi / Hinglish
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "paach": 5,
    "chhe": 6, "chhah": 6, "chah": 6, "che": 6, "saat": 7, "sat": 7, "aath": 8, "aanth": 8,
    "nau": 9, "no": None, "das": 10, "dus": 10, "gyarah": 11, "gyaarah": 11, "barah": 12,
    "baarah": 12, "terah": 13, "chaudah": 14, "pandrah": 15, "pandra": 15, "solah": 16,
    "satrah": 17, "satra": 17, "atharah": 18, "athara": 18, "unnees": 19, "unnis": 19,
    "bees": 20, "pachees": 25, "pachchis": 25, "tees": 30, "chalis": 40, "chaalis": 40,
    "pachas": 50, "pachaas": 50,
}
NUMBER_WORDS = {k: v for k, v in NUMBER_WORDS.items() if v is not None}
MULTIPLIERS = {"hundred": 100, "sau": 100, "thousand": 1000, "hazaar": 1000, "hazar": 1000,
               "hajar": 1000, "hazzar": 1000, "hajaar": 1000, "k": 1000, "grand": 1000,
               "lakh": 100000, "lac": 100000}
FRACTION_PREFIX = {"saadhe": 0.5, "sadhe": 0.5, "saade": 0.5, "sade": 0.5}
FRACTION_WORDS = {"dhai": 2.5, "dhaai": 2.5, "dedh": 1.5, "dhedh": 1.5}
# Number words that are also ordinary words: only numbers when a cue or multiplier says so.
WEAK_NUMBERS = {"do", "ek", "one", "a", "an", "sat", "che", "char", "teen", "tees", "bees"}

_NUM_RE = re.compile(r"^(\d+(?:\.\d+)?)(k)?$")


def _edit_distance(a, b, limit):
    """Damerau-Levenshtein distance (adjacent swaps count as one edit), capped at limit+1."""
    prev2, prev = None, list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if prev2 and i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        if min(cur) > limit:
            return limit + 1
        prev2, prev = prev, cur
    return prev[-1]


def _plurals(phrase):
    return {phrase, phrase.rstrip("s")} if phrase.endswith("s") and len(phrase) > 3 else {phrase}


# --------------------------------------------------------------------------------------
# Tokenising one incoming word
# --------------------------------------------------------------------------------------

@dataclass
class Tok:
    text: str            # normalised form used for matching
    raw: str             # the word as received
    word_index: int      # which incoming word it came from (0-based)
    punct: str = ""      # trailing punctuation (",", ".", "?", "!")


def split_word(raw, word_index):
    """One incoming word -> one or more normalised tokens."""
    w = raw.strip()
    punct = ""
    w = re.sub(r"/-$", "", w)                      # Indian price style: "500/-"
    m = re.search(r"[,.!?;:…—–-]+$", w)
    if m and not _NUM_RE.match(w):
        # keep decimal points inside numbers like 0.8k; strip trailing punctuation otherwise
        punct = m.group(0)
        w = w[:m.start()]
    w = w.lower().replace("’", "'").strip("\"'()[]")
    if not w:
        return []
    toks = []
    # currency glued to a number: ₹1,500 / rs.2000 / rs2000 / 1500rs
    m = re.match(r"^(₹|rs\.?|inr)\s*([\d,]+(?:\.\d+)?k?)$", w)
    if m:
        toks.append(Tok("rs", raw, word_index))
        w = m.group(2)
    if w == "₹":
        w = "rs"
    w = w.replace("₹", "")
    if re.match(r"^[\d,]+(\.\d+)?k?$", w):
        w = w.replace(",", "")
    m = re.match(r"^([\d.]+k?)(rs|rupees|/-)$", w)
    if m:
        toks.append(Tok(m.group(1), raw, word_index))
        toks.append(Tok("rs", raw, word_index, punct))
        return toks
    if w in ("rs.", "rs"):
        w = "rs"
    if w.endswith("'s") and len(w) > 3 and w not in ("it's", "that's", "what's", "there's", "let's"):
        w = w[:-2]
    toks.append(Tok(w, raw, word_index, punct))
    return toks


# --------------------------------------------------------------------------------------
# Lexicon built from the catalogue
# --------------------------------------------------------------------------------------

class Lexicon:
    def __init__(self, catalogue):
        self.categories = sorted({p["category"].lower() for p in catalogue})
        self.colours = sorted({p["colour"].lower() for p in catalogue if p["colour"]})
        self.brands = {p["brand"].lower(): p["brand"] for p in catalogue}
        self.sizes = {p["size"].lower(): p["size"] for p in catalogue if p["size"]}
        # which categories have sizes at all, and which sizes each has (vocabulary, not search)
        self.category_sizes = {}
        for p in catalogue:
            self.category_sizes.setdefault(p["category"].lower(), set())
            if p["size"]:
                self.category_sizes[p["category"].lower()].add(p["size"].lower())
        self.numeric_sizes = {int(s) for s in self.sizes if s.isdigit()}

        phrases = {}

        def add(phrase, entry):
            key = tuple(phrase.lower().split())
            phrases.setdefault(key, entry)

        for cat in self.categories:
            for ph in _plurals(cat):
                add(ph, ("category", frozenset([cat])))
            for syn in CATEGORY_SYNONYMS.get(cat, []):
                for ph in _plurals(syn) | {syn}:
                    add(ph, ("category", frozenset([cat])))
        for ph, cats in AMBIGUOUS_CATEGORIES.items():
            cats = frozenset(c for c in cats if c in self.categories)
            if cats:
                add(ph, ("category", cats))
        for col in self.colours:
            add(col, ("colour", col))
            for syn in COLOUR_SYNONYMS.get(col, []):
                add(syn, ("colour", col))
        for low, brand in self.brands.items():
            add(low, ("brand", brand))
            if " " in low:
                add(low.replace(" ", ""), ("brand", brand))
        for canon, syns in LETTER_SIZES.items():
            if canon in self.sizes:
                for syn in syns:
                    add(syn, ("size_letter", self.sizes[canon]))
        for cue in PRICE_MAX_CUES:
            add(cue, ("price_cue", "max"))
        for cue in PRICE_MIN_CUES:
            add(cue, ("price_cue", "min"))
        for mk in MARKERS:
            add(mk, ("marker", None))
        for neg in NEGATION_PHRASES:
            add(neg, ("negation", None))
        for w, order in SORT_WORDS.items():
            add(w, ("sort", order))
        add("between", ("price_cue", "range"))
        self.phrases = phrases
        # Typo targets: single words of 5+ letters that name a brand, colour or category
        self.known_tokens = {w for key in phrases for w in key}
        self.typo_targets = {}
        for key, entry in phrases.items():
            if len(key) == 1 and entry[0] in ("brand", "colour", "category") and len(key[0]) >= 5:
                self.typo_targets[key[0]] = entry
        for low, brand in self.brands.items():           # "kesarloom"
            self.typo_targets.setdefault(low.replace(" ", ""), ("brand", brand))
        self._typo_cache = {}
        self.max_len = max(len(k) for k in phrases)
        # first tokens of multi-word phrases whose meaning differs from the token alone
        self.prefixes = {}
        for key, entry in phrases.items():
            for n in range(1, len(key)):
                self.prefixes.setdefault(key[:n], set()).add(entry)

    def match(self, texts, i):
        """Longest lexicon phrase starting at texts[i] -> (entry, length) or (None, 0)."""
        for n in range(min(self.max_len, len(texts) - i), 0, -1):
            e = self.phrases.get(tuple(texts[i:i + n]))
            if e is not None:
                return e, n
        return None, 0

    def fuzzy(self, word):
        """A brand/colour/category the shopper probably mistyped ("pacevoo", "blak",
        "sneekers") -> lexicon entry, or None. Conservative: same first letter, at most one
        edit (two for long words), a single best match, and never an ordinary word."""
        if word in self._typo_cache:
            return self._typo_cache[word]
        best = None
        if (len(word) >= 4 and word.isalpha() and word not in COMMON_WORDS
                and word not in self.known_tokens):
            limit = 1 if len(word) <= 6 else 2
            scored = []
            for target, entry in self.typo_targets.items():
                if target[0] != word[0] or abs(len(target) - len(word)) > limit:
                    continue
                d = _edit_distance(word, target, limit)
                if d <= limit:
                    scored.append((d, target, entry))
            scored.sort(key=lambda x: x[0])
            if scored and (len(scored) == 1 or scored[0][0] < scored[1][0]
                           or scored[0][2] == scored[1][2]):
                best = scored[0][2]
        self._typo_cache[word] = best
        return best

    def opens_marker(self, texts):
        """Do the last tokens start a correction marker ("no" -> "no wait", "make" -> "make that")?"""
        for n in range(1, min(self.max_len, len(texts)) + 1):
            if any(e[0] == "marker" for e in self.prefixes.get(tuple(texts[-n:]), ())):
                return True
        return False

    def is_open_prefix(self, texts):
        """Do the last tokens start a longer phrase that would mean something different?"""
        for n in range(1, min(self.max_len, len(texts)) + 1):
            key = tuple(texts[-n:])
            if key in self.prefixes:
                alone = self.phrases.get(key)
                if any(e != alone and e[0] != "price_cue" for e in self.prefixes[key]):
                    return True
        return False


# --------------------------------------------------------------------------------------
# Parsing a prefix
# --------------------------------------------------------------------------------------

@dataclass
class Parse:
    filters: dict = field(default_factory=dict)  # category(frozenset)/colour/size/brand/max_price/min_price
    roles: list = field(default_factory=list)    # one role per token
    tokens: list = field(default_factory=list)
    last_content: int = -1                       # token index of the last filter word
    open_marker: bool = False                    # a correction was announced, no new value yet
    pending: bool = False                        # the prefix ends mid-phrase / mid-number
    corrections: int = 0                         # how many slots were overwritten after a marker
    overwrites: int = 0                          # slots overwritten (with or without marker)
    excluded: dict = field(default_factory=dict)
    history: list = field(default_factory=list)  # (start_token, end_token, slot, value)
    pending_marker: bool = False                 # the prefix ends on what may start a correction
    sort: str = None                             # "asc" (cheapest) / "desc" (most expensive)
    typos: list = field(default_factory=list)    # (word as said, value it was read as)
    unknown: list = field(default_factory=list)  # unrecognised words in a brand/attribute slot

    def search_filters(self):
        """Filters in search.py's vocabulary (single category only)."""
        out = {}
        cat = self.filters.get("category")
        if cat and len(cat) == 1:
            out["category"] = next(iter(cat))
        for k in ("colour", "size", "brand", "max_price", "min_price"):
            v = self.filters.get(k)
            if v is not None and not isinstance(v, frozenset):   # "black or white": filter locally
                out[k] = v
        return out

    def report(self):
        """Filters in dev.jsonl's vocabulary, for the evaluator's analysis."""
        def show(v):
            return " or ".join(sorted(v)) if isinstance(v, frozenset) else v
        cat = self.filters.get("category")
        out = {"category": next(iter(cat)) if cat and len(cat) == 1 else (show(cat) if cat else None),
               "colour": show(self.filters.get("colour")), "size": show(self.filters.get("size")),
               "brand": show(self.filters.get("brand")), "max_price": self.filters.get("max_price")}
        if self.filters.get("min_price") is not None:
            out["min_price"] = self.filters["min_price"]
        return out


class Parser:
    def __init__(self, lexicon):
        self.lex = lexicon

    # ---- numbers --------------------------------------------------------------------
    def _read_number(self, texts, i, puncts=None):
        """Parse a number phrase at i -> (value, end, is_words) or None.
        A phrase never runs past punctuation: "five hundred. one more thing" is 500."""
        puncts = puncts or [""] * len(texts)
        t = texts[i]
        m = _NUM_RE.match(t)
        if m:
            v = float(m.group(1)) * (1000 if m.group(2) else 1)
            j = i + 1
            if j < len(texts) and texts[j] in MULTIPLIERS:      # "2 thousand", "1.5 lakh"
                v *= MULTIPLIERS[texts[j]]
                j += 1
            return v, j, False
        total, cur, j, frac, seen = 0.0, 0.0, i, 0.0, False
        while j < len(texts):
            w = texts[j]
            if w in FRACTION_PREFIX and not seen:
                frac += FRACTION_PREFIX[w]
            elif w in FRACTION_WORDS and not seen:
                cur += FRACTION_WORDS[w]
                seen = True
            elif (w in WEAK_NUMBERS and seen
                  and not (j + 1 < len(texts) and texts[j + 1] in MULTIPLIERS)):
                break       # "...hundred one more thing", "...hundred one piece": not a digit
            elif w in NUMBER_WORDS or (w in ("a", "an") and j + 1 < len(texts) and texts[j + 1] in MULTIPLIERS):
                if w in ("a", "an"):
                    cur += 1
                else:
                    cur += NUMBER_WORDS[w]
                seen = True
            elif w in MULTIPLIERS and seen:
                cur = (cur + frac) * MULTIPLIERS[w] if MULTIPLIERS[w] < 1000 else cur + frac
                if MULTIPLIERS[w] >= 1000:
                    total += cur * MULTIPLIERS[w]
                    cur = 0.0
                frac = 0.0
            elif w == "and" and seen and j + 1 < len(texts) and (texts[j + 1] in NUMBER_WORDS or texts[j + 1] == "a"):
                pass
            else:
                break
            j += 1
            if puncts[j - 1]:
                break
        if not seen:
            return None
        return total + cur + frac, j, True

    # ---- main -----------------------------------------------------------------------
    def parse(self, tokens):
        lex = self.lex
        texts = [t.text for t in tokens]
        puncts = [t.punct for t in tokens]
        P = Parse(tokens=tokens, roles=["unknown"] * len(tokens))
        price_mode = None        # "max"/"min" right after a price cue
        size_cue = False         # right after "size"/"uk"/"waist"
        negate = False
        last_slot = None
        either = None            # slot that an "or" is extending: "black or white"
        negated_end = -1         # token index where the last excluded value ended
        i = 0

        def set_slot(slot, value, start, end):
            nonlocal last_slot, either, negated_end
            f = P.filters
            if (either == slot and not negate and f.get(slot) is not None
                    and slot in ("colour", "brand", "size", "category")):
                def as_set(v):
                    return v if isinstance(v, frozenset) else frozenset([v])
                f[slot] = as_set(f[slot]) | as_set(value)
                P.history.append((start, end, slot, f[slot]))
                for k in range(start, end):
                    P.roles[k] = "content"
                P.last_content = end - 1
                P.open_marker = False
                last_slot, either = slot, None
                return
            either = None
            if slot in P.excluded and value in P.excluded[slot]:
                P.excluded[slot].discard(value)
            if negate and slot != "max_price":
                negated_end = end - 1
                P.excluded.setdefault(slot, set()).add(value)
                if f.get(slot) == value:
                    f.pop(slot)
            else:
                old = f.get(slot)
                if slot == "category" and old is not None:
                    if value >= old:          # generic after specific: keep the specific one
                        value = old
                    elif not (value <= old):
                        P.overwrites += 1
                        if P.open_marker:
                            P.corrections += 1
                elif old is not None and old != value:
                    P.overwrites += 1
                    if P.open_marker:
                        P.corrections += 1
                f[slot] = value
                P.history.append((start, end, slot, value))
            for k in range(start, end):
                P.roles[k] = "content"
            P.last_content = end - 1
            P.open_marker = False
            last_slot = slot

        while i < len(texts):
            t = texts[i]

            # ---- numbers: budget or size ----
            num = None
            if _NUM_RE.match(t) or t in NUMBER_WORDS or t in FRACTION_PREFIX or t in FRACTION_WORDS or t in ("a", "an"):
                num = self._read_number(texts, i, puncts)
                if num and num[2] and t in WEAK_NUMBERS | {"a", "an"}:
                    v, j, _ = num
                    multiplied = any(texts[x] in MULTIPLIERS for x in range(i, j))
                    if not (multiplied or price_mode or size_cue):
                        num = None
            if num:
                v, j, is_words = num
                kind = None
                post = texts[j] if j < len(texts) else None
                post2 = " ".join(texts[j:j + 2]) if j + 1 < len(texts) else None
                prev_tok = texts[i - 1] if i > 0 else None
                if price_mode:
                    kind = price_mode
                elif prev_tok in CURRENCY:
                    kind = "max"
                elif size_cue:
                    kind = "size"
                elif post2 in PRICE_POST_STRONG or post in PRICE_POST_STRONG:
                    kind = "max"
                elif post in SIZE_POST:
                    kind = "size"
                elif v >= 100:
                    kind = "max"
                elif P.open_marker and last_slot == "size":
                    kind = "size"
                elif int(v) == v and int(v) in lex.numeric_sizes:
                    kind = "size"
                end = j
                # swallow trailing unit words: "rupees", "se kam", "uk", "waist", "number"
                if kind in ("max", "min", "range"):
                    if post2 in PRICE_POST:
                        end = j + 2
                    elif post in PRICE_POST and post != "only":
                        end = j + 1
                elif kind == "size" and post in SIZE_POST:
                    end = j + 1
                if kind == "range":                    # "between 1000 and 2000"
                    set_slot("min_price", int(round(v)), i, end)
                    if end < len(texts) and texts[end] in ("and", "to", "-", "se"):
                        P.roles[end] = "cue_price"
                        price_mode, size_cue, negate = "max", False, False
                        i = end + 1
                        continue
                elif kind in ("max", "min"):
                    if v < 100 and j == len(texts):
                        P.pending = True       # "under two" ... thousand?
                    set_slot("max_price" if kind == "max" else "min_price", int(round(v)), i, end)
                elif kind == "size":
                    if is_words and j == len(texts):
                        P.pending = True       # "size twenty" ... eight?
                    sv = str(int(v)) if int(v) == v else str(v)
                    if sv.lower() in lex.sizes:
                        set_slot("size", lex.sizes[sv.lower()], i, end)
                    else:
                        for k in range(i, end):
                            P.roles[k] = "content_unknown"
                        P.last_content = end - 1
                else:
                    for k in range(i, end):
                        P.roles[k] = "number_unknown"
                price_mode, size_cue, negate = None, False, False
                i = end
                continue

            entry, n = lex.match(texts, i)
            # "no" is a marker only when it is not "no more than" (a price cue)
            if entry is None:
                n = 1
                if t in SIZE_PRE and t != "no":
                    size_cue = True
                    P.roles[i] = "cue_size"
                elif t in ("by", "from", "only"):
                    P.roles[i] = "cue_brand"
                elif t == "in":
                    P.roles[i] = "cue_colour"
                elif t in NEGATIONS and t not in ("no",):
                    negate = True
                    P.roles[i] = "negation"
                elif t in CURRENCY:
                    P.roles[i] = "neutral"
                elif i - 1 == P.last_content and (
                        (t in ("brand", "ka", "ki", "wala", "wali", "wale", "ke") and last_slot == "brand")
                        or (t in ("colour", "color", "shade") and last_slot == "colour")):
                    P.roles[i] = "attach"
                    P.last_content = i
                elif t in ("or", "and", "nor") and negated_end == i - 1:
                    negate = True                         # "not red or blue": neither
                    P.roles[i] = "negation"
                elif t == "or":
                    P.roles[i] = "disjunction"
                    either = last_slot if i - 1 == P.last_content else None
                elif t in MARKER_PREFIXES and i == len(texts) - 1 and lex.opens_marker(texts):
                    P.roles[i] = "marker_prefix"
                elif t in SAFE_TAIL:
                    P.roles[i] = "safe_tail"
                elif t in NEUTRAL:
                    P.roles[i] = "neutral"
                elif t in MARKER_PREFIXES:
                    P.roles[i] = "marker_prefix"
                else:
                    fz = lex.fuzzy(t)
                    if fz:                                # "pacevoo" -> Pacevo
                        shown = next(iter(fz[1])) if fz[0] == "category" else fz[1]
                        P.typos.append((tokens[i].raw, shown))
                        set_slot(fz[0], fz[1], i, i + 1)
                        price_mode, size_cue, negate = None, False, False
                        i += 1
                        continue
                    nxt = lex.match(texts, i + 1)[0] if i + 1 < len(texts) else None
                    prev = texts[i - 1] if i > 0 else None
                    if (t.isalpha() and len(t) >= 3 and t not in COMMON_WORDS
                            and (prev in ("by", "from", "only")
                                 or (i + 1 < len(texts) and texts[i + 1] in ("brand", "ka", "wala", "ke"))
                                 or (nxt is not None and nxt[0] == "category"))):
                        P.unknown.append(tokens[i].raw)   # "nike shoes", "by Adidas"
                i += 1
                continue

            slot, value = entry
            if slot == "price_cue":
                price_mode = value
                for k in range(i, i + n):
                    P.roles[k] = "cue_price"
                i += n
                continue
            if slot == "negation":
                negate = True
                for k in range(i, i + n):
                    P.roles[k] = "negation"
                i += n
                continue
            if slot == "sort":
                P.sort = value
                for k in range(i, i + n):
                    P.roles[k] = "neutral"
                i += n
                continue
            if slot == "marker":
                # "no" + "more than" is handled by the price cue (longest match wins)
                for k in range(i, i + n):
                    P.roles[k] = "marker"
                P.open_marker = True
                negate = False
                i += n
                continue
            if slot == "size_letter":
                # single letters are sizes; "s"/"m"/"l" right after "size", or standalone
                end = i + n
                if end < len(texts) and texts[end] in ("size",):
                    end += 1
                set_slot("size", value, i, end)
                size_cue = False
                i = end
                continue
            set_slot(slot, value, i, i + n)
            price_mode, size_cue = None, False
            negate = False
            i += n

        # trailing state: a dangling cue ("under", "size") is only pending if it would
        # re-state a slot we already have; a new budget or size can only narrow things down.
        if size_cue and P.filters.get("size") is not None:
            P.pending = True
        if texts and lex.is_open_prefix(texts):
            P.pending = True
        if texts and lex.opens_marker(texts):
            P.pending = P.pending_marker = True
        if P.open_marker:
            P.pending = True
        return P
