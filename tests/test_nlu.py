"""Parser tests on wording that does NOT appear in dev.jsonl (the hidden set has new wording).

    python -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent import load_vocabulary  # noqa: E402
from agentx.nlu import Lexicon, Parser, split_word  # noqa: E402

PARSER = Parser(Lexicon(load_vocabulary()))


def read(text):
    toks = []
    for i, w in enumerate(text.split()):
        toks += split_word(w, i)
    return PARSER.parse(toks)


def filters(text):
    f = read(text).report()
    return {k: v for k, v in f.items() if v is not None}


# (request, expected filters). None-valued slots are simply left out.
CASES = [
    # synonyms and spelling variants
    ("show me charcoal trainers by Strydo size eleven", dict(category="running shoes", colour="grey", size="11", brand="Strydo")),
    ("dark blue tee shirt XL", dict(category="t-shirts", colour="navy", size="XL")),
    ("need flip flops in black uk 8", dict(category="sandals", colour="black", size="8")),
    ("wireless earphones from Audora in white", dict(category="headphones", colour="white", brand="Audora")),
    ("a golden wristwatch under 5 thousand", dict(category="watches", colour="gold", max_price=5000)),
    ("tan leather purse by Ledgerly", dict(category="wallets", colour="tan", brand="Ledgerly")),
    ("black baseball hat from Loomsy", dict(category="caps", colour="black", brand="Loomsy")),
    ("Mehrin kurti in pink, size medium", dict(category="kurtas", colour="pink", size="M", brand="Mehrin")),
    ("olive bomber jacket x-large", dict(category="jackets", colour="olive", size="XL")),
    ("grey sweatpants size double extra large", dict(category="track pants", colour="grey", size="XXL")),
    ("navy school bag from Zentrail", dict(category="backpacks", colour="navy", brand="Zentrail")),
    ("Kesar Loom kurta in beige", dict(category="kurtas", colour="beige", brand="Kesar Loom")),
    ("white Pacevo's sneakers", dict(category="sneakers", colour="white", brand="Pacevo")),
    # prices in many shapes
    ("red cap rs 500/-", dict(category="caps", colour="red", max_price=500)),
    ("blue jeans below 1.5 thousand waist 30", dict(category="jeans", colour="blue", size="30", max_price=1500)),
    ("black hoodie budget of two thousand two hundred", dict(category="hoodies", colour="black", max_price=2200)),
    ("green kurta at most 1,499 rupees", dict(category="kurtas", colour="green", max_price=1499)),
    ("maroon dress, 2.5k max", dict(category="dresses", colour="maroon", max_price=2500)),
    ("yellow tshirt ₹700", dict(category="t-shirts", colour="yellow", max_price=700)),
    ("white sneakers twelve hundred rupees", dict(category="sneakers", colour="white", max_price=1200)),
    # Hindi-English
    ("mujhe neeli jeans chahiye do hazaar ke andar", dict(category="jeans", colour="blue", max_price=2000)),
    ("safed kurta dedh hazaar tak", dict(category="kurtas", colour="white", max_price=1500)),
    ("peeli dress paanch sau se kam", dict(category="dresses", colour="yellow", max_price=500)),
    ("laal joote aath number", dict(category="running shoes or sneakers", colour="red", size="8")),
    ("hara t shirt size L Northweft ka", dict(category="t-shirts", colour="green", size="L", brand="Northweft")),
    ("bhaiya kaali chappal nau number dikhao", dict(category="sandals", colour="black", size="9")),
    # corrections in new words
    ("black, scratch that, white sneakers size 9", dict(category="sneakers", colour="white", size="9")),
    ("Pacevo runners size 8, hold on, size 9", dict(category="running shoes", size="9", brand="Pacevo")),
    ("red cap from Strydo, my bad, from Pacevo", dict(category="caps", colour="red", brand="Pacevo")),
    ("grey hoodie medium, change it to large", dict(category="hoodies", colour="grey", size="L")),
    ("navy jacket nahi nahi black jacket", dict(category="jackets", colour="black")),
    ("blue shirt mera matlab white shirt", dict(category="shirts", colour="white")),
    ("brown watch instead silver", dict(category="watches", colour="silver")),
    # late constraints
    ("Loomsy dress under 2000. oh and in red, size S please", dict(category="dresses", colour="red", size="S", brand="Loomsy", max_price=2000)),
    # numbers must not run across sentences or get confused with sizes
    ("olive slides under eight hundred. one more thing size 9", dict(category="sandals", colour="olive", size="9", max_price=800)),
    ("black runners size 10 under 3000", dict(category="running shoes", colour="black", size="10", max_price=3000)),
    ("do you have black runners size 10", dict(category="running shoes", colour="black", size="10")),
    ("navy trainers up to twenty five hundred one more thing size 9", dict(category="running shoes", colour="navy", size="9", max_price=2500)),
    ("up to twenty three hundred one piece black S size", dict(category="dresses", colour="black", size="S", max_price=2300)),
    ("hoodie under two thousand one hundred in grey", dict(category="hoodies", colour="grey", max_price=2100)),
    # typos in brands, colours and categories
    ("black pacevoo running shoes size 9", dict(category="running shoes", colour="black", size="9", brand="Pacevo")),
    ("blak sneakers size 8", dict(category="sneakers", colour="black", size="8")),
    ("navy sneekers size 8 Kudova", dict(category="sneakers", colour="navy", size="8", brand="Kudova")),
    # ordinary words are never "corrected" into a filter
    ("while you are at it show me white shoes", dict(category="running shoes or sneakers", colour="white")),
    ("match my black watch from Horavo", dict(category="watches", colour="black", brand="Horavo")),
    # either / or
    ("black or white Kudova sneakers size 9", dict(category="sneakers", colour="black or white", size="9", brand="Kudova")),
    ("Pacevo or Kudova black running shoes", dict(category="running shoes", colour="black", brand="Kudova or Pacevo")),
    ("black sneakers or rather white sneakers", dict(category="sneakers", colour="white")),
    # price ranges and minimums
    ("hoodie between 1000 and 1500 in grey", dict(category="hoodies", colour="grey", max_price=1500, min_price=1000)),
    ("Strydo running shoes above 5000 size 9", dict(category="running shoes", size="9", brand="Strydo", min_price=5000)),
]


class TestParser(unittest.TestCase):
    def test_cases(self):
        for text, want in CASES:
            with self.subTest(text=text):
                self.assertEqual(filters(text), want)

    def test_correction_opens_and_closes(self):
        self.assertTrue(read("black sneakers no wait").open_marker)
        self.assertFalse(read("black sneakers no wait white").open_marker)
        self.assertTrue(read("black sneakers sorry,").pending)

    def test_pending_prefixes(self):
        self.assertTrue(read("Loomsy casual").pending)          # casual shoes / casual shirt
        self.assertTrue(read("black runners under two").pending)  # two ... thousand?
        self.assertTrue(read("white tee size L make").pending_marker)

    def test_negation(self):
        for text in ("anything but red Pacevo running shoes size 9",
                     "running shoes not black size 9 Pacevo",
                     "Pacevo running shoes except red size 9"):
            with self.subTest(text=text):
                P = read(text)
                self.assertIsNone(P.filters.get("colour"))
                self.assertTrue(P.excluded.get("colour"))

    def test_sort_and_unknown_brand(self):
        self.assertEqual(read("cheapest black Urbanyx backpack").sort, "asc")
        self.assertEqual(read("most expensive Wavlo headphones").sort, "desc")
        self.assertEqual(read("nike shoes size 9").unknown, ["nike"])
        self.assertEqual(read("black shoes by Adidas").unknown, ["Adidas"])
        self.assertEqual(read("black Pacevo shoes need it by friday").unknown, [])


class TestAgent(unittest.TestCase):
    """End-to-end: words in one at a time, as kit/evaluate.py does."""

    def run_agent(self, text):
        sys.path.insert(0, str(ROOT / "kit"))
        from evaluate import Tools
        from agent import Agent
        agent = Agent(Tools())
        agent.start("t")
        commits = [o["commit"] for w in text.split() if (o := agent.observe(w)).get("commit")]
        return commits, agent.finish()

    def test_unknown_brand_never_commits(self):
        commits, final = self.run_agent("black nike running shoes size 9 for my brother")
        self.assertEqual(commits, [])          # would otherwise show a Pacevo shoe as "Nike"

    def test_negation_excludes(self):
        commits, final = self.run_agent("Pacevo running shoes size 9 anything but red or blue please")
        self.assertNotIn(final, {"P0059", "P0055"})   # Pacevo Drift red 9 / blue 9

    def test_double_corrections_never_commit_wrong(self):
        for text in ("black no wait white no sorry red Pacevo running shoes size 9 for my brother",
                     "Pacevo running shoes size 8 sorry size 9 no wait size 10 black for my brother",
                     "black Pacevo running shoes size 10 sorry I meant size 9 oh wait no size 10 for my dad",
                     "black Pacevo running shoes size 9 um actually size 10 for my dad",
                     "red Pacevo running shoes size 9 hmm no size 10 thanks"):
            with self.subTest(text=text):
                commits, final = self.run_agent(text)
                self.assertTrue(all(c == final for c in commits), (commits, final))

    def test_cheapest(self):
        _, final = self.run_agent("cheapest black Urbanyx backpack")
        self.assertEqual(final, "P0882")          # Urbanyx Laptop 25L, Rs 1049, the cheapest

    def test_either_colour(self):
        _, final = self.run_agent("Kudova sneakers size 9 black or white for my brother")
        self.assertIn(final, {"P0100", "P0145", "P0148"})


if __name__ == "__main__":
    unittest.main()
