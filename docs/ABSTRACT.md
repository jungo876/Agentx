# AgentX: commit before the shopper finishes, never to the wrong product

**Team:** team_xyz · **Team ID:** TM-593CB5CB75B · **Challenge 1: Anticipatory Commerce**

## Impact

Indian shoppers phrase requests that change mid-sentence: "kaale Pacevo running shoes size nau, nahi, size das, budget paanch hazaar…". Assistants wait for the full sentence; a good salesperson is already reaching for the shelf. AgentX reads each word as it arrives, keeps a live reading of category, colour, size, brand and budget, and shows the product as soon as it is sure. On dev it commits early in **49% of requests** (146 of 300), on average **14.5% of the request before the end**, and **never to a wrong product**.

## Innovation

1. **The "one clean word" commit rule.** AgentX commits only when the reading one word earlier already leaves exactly one product, and the newest word is clean and closing. Clean means it cannot be part of a correction ("sorry", "I meant", "nahi", or the first word of one). Closing means a word like "for my brother" or "thanks". Later constraints only narrow the set, and corrections are announced by a marker, so the rule is sound.
2. **A stateless parser that re-reads the whole prefix.** Corrections ("black, no wait, white") and end slips ("…sorry, I meant size nine") resolve without special cases. It handles synonyms, Indian price formats ("0.8k", "rs 500/-", "forty five hundred") and Hindi ("saadhe teen hazaar", "pandrah sau se kam", "das number").
3. **One search per request.** One counted search fetches the candidate set and later words narrow it locally: 1.06 searches per request against the baseline's 1.53, with a tunable cap.
4. **Choices backed by measurement.** On generated unseen wording, a more aggressive commit rule gained under one point but made 12–16 wrong commits per 600 requests. The shipped rule made zero.

## Results (organisers' `evaluate.py`)

- **Dev:** score **44.1** (baseline 20.0), accuracy **100%** (baseline 52.7%), **0 wrong commits**.
- **By tag:** 100% accuracy on corrections, late constraints and code-mixed requests.
- **Unseen-wording stress sets** (3 × 600 requests): score 45.3–45.5, 100% accuracy, 0 wrong commits.

## Cost, scale and deployment

AgentX makes no model calls; it is dependency-free Python. A request takes about 2.3 ms of CPU, so one core serves roughly 1.5 million requests an hour: under ₹0.0001 per request at typical cloud prices, plus about one catalogue search. A store wraps `observe()` in a small API; the lexicon rebuilds itself from any catalogue, new languages are word lists, and voice works through any speech-to-text.

**Limits:** it relies on corrections being announced by a marker word, and unfamiliar words make it wait rather than guess. An optional LLM fallback for those words would add cost only when they occur.

## Build summary

- `agentx/nlu.py`: tokeniser, catalogue-built lexicon and incremental parser that tags each token's role.
- `agent.py`: candidate cache, commit rule and final check against the full request.
- `demo.py`: word-by-word reasoning; 40 parser tests, a stress-set generator and a settings tuner.
- Standard-library Python 3.9+.
