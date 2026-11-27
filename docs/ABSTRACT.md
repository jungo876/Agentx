# AgentX: commit before the shopper finishes, never to the wrong product

**Challenge 1: Anticipatory Commerce**

## Impact

Indian shoppers phrase requests that change mid-sentence: "kaale Pacevo running shoes size nau, nahi, size das, budget paanch hazaar…". Assistants wait for the full sentence, but a good salesperson is already reaching for the shelf. AgentX reads each word as it arrives, keeps a live reading of category, colour, size, brand and budget, and shows the product as soon as it is sure. Stores get faster time to product, fewer searches, and an agent that does not show the wrong item.

## Innovation

1. **The "one clean word" commit rule.** AgentX commits only when the reading one word earlier already leaves exactly one product, and the newest word is clean and closing. Clean means it cannot be part of a correction ("sorry", "I meant", "nahi", "matlab", or the first word of one). Closing means a word like "for my brother", "thanks" or "need it this week". Later constraints only narrow the set, and corrections are announced by a marker, so the rule is sound.
2. **A stateless parser that re-reads the whole prefix.** Every word re-parses the request so far, so corrections ("black, no wait, white") and end slips ("…sorry, I meant size nine") resolve without special cases. It handles synonyms, Indian price formats ("0.8k", "rs 500/-", "forty five hundred") and Hindi ("saadhe teen hazaar", "pandrah sau se kam", "das number").
3. **One search per request.** One counted search fetches the candidate set, and later words narrow it locally: 1.06 searches per request against the baseline's 1.53, with a tunable cap.
4. **Choices backed by measurement.** Our generator of unseen wording, corrections and Hinglish showed that a more aggressive commit rule gained under one point but made 12–16 wrong commits per 600 requests. The shipped rule made zero.

## Results (organisers' `evaluate.py`)

- **Dev:** score **44.1** (baseline 20.0). Accuracy **100%** (baseline 52.7%). **0 wrong commits.** 1.06 searches per request.
- **By tag:** 100% accuracy on corrections, late constraints and code-mixed requests.
- **Filters:** at the last word, they match gold on all 300 requests.
- **Unseen-wording stress sets** (3 × 600 requests): score 45.3–45.5, 100% accuracy, 0 wrong commits.

## Cost estimate

AgentX makes no model calls; it is dependency-free Python. Each request takes about 2.3 ms of CPU (0.17 ms per word), so one core serves roughly 1.5 million requests an hour. At a few rupees per vCPU-hour, that is under ₹0.0001 per request, plus about one catalogue search. The vocabulary grows with distinct attribute values, not catalogue size. An optional LLM fallback would cost only on unrecognised words.

## Build summary

- `agentx/nlu.py`: tokeniser, a lexicon built from the catalogue plus synonyms, and an incremental parser that tags each token's role.
- `agent.py`: candidate cache, commit rule and final check against the full request.
- `demo.py`: word-by-word reasoning.
- 40 parser tests on new phrasing, a stress-set generator and a settings tuner.
- Standard-library Python 3.9+.
