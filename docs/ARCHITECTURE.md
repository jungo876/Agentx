# AgentX architecture

**Team:** team_xyz · **Team ID:** TM-593CB5CB75B · **Challenge 1: Anticipatory Commerce**

**The problem.** Words arrive one at a time. Under the kit's scoring, a wrong commit costs 1.0, a correct final answer earns 0.4, and committing early earns at most 0.6 × the share of the request still to come. On dev the best possible early share is 16%, and our early commits average 14.5%, a bonus of about 0.09 each. So one wrong commit cancels the bonus of about eleven good early commits. The design follows from that: first be right, then be early.

```
word ──► tokenise ──► re-parse whole prefix ──► filters + token roles
                                              │
               candidate cache ◄── 1 counted search (once ≥2 filters are known)
                                              │
              commit rule: unique one word ago? new word clean & closing? still fits?
                                              │
finish(): re-read full request ──► check commit ──► best match (relax if empty)
```

**1. Incremental parsing (`agentx/nlu.py`).** The agent re-parses the whole prefix on every word. Requests are about 13 words, so this takes 0.17 ms. Because the parse is stateless, corrections and multi-word phrases resolve without special cases: the newest mention of a slot wins, and longest-match phrases are always seen whole.

The lexicon is built from the catalogue's own values plus synonyms:
- runners/trainers → running shoes
- floaters/slides → sandals
- bag pack → backpacks
- navy blue → navy, charcoal → grey
- Hindi colours such as kaala and gulabi

The number reader handles:
- digits, "0.8k" and "7,500"
- "rs 500/-"
- number words, such as "forty five hundred"
- Hindi numbers, such as "saadhe teen hazaar", "pandrah sau se kam" and "das number"

Context decides whether a number is a size or a budget: cue words ("size", "UK", "waist", "under", "tak"), whether it falls in the size range, and what was just being corrected.

The parser also labels every token with a role:
- filter word
- correction marker ("sorry", "I meant", "or rather", "nahi", "matlab", "scratch that")
- a word that could start a marker ("I", "no", "make")
- negation
- cue for a slot
- closing filler ("for my…", "thanks", "need it…", "chahiye")
- neutral or unknown

**2. Candidates for one search.** When two of category, colour, brand and size are known, a single counted `tools.search` call fetches the full filtered set (up to 50 rows). Every later reading that is equal or stricter is answered by filtering that cached set locally. A correction outside the set triggers a new search. This averages 1.06 searches per request on dev, against the baseline's 1.53. `max_searches` caps the count per request.

**3. The commit rule.** The agent commits to product X at word *t* only when all of these hold:
- the reading at word *t−1* left exactly one product, X;
- word *t* is clean: no correction marker or possible marker start, no negation, no unknown word, no cue re-stating a filled slot, no slot overwritten, and not the continuation of a phrase ("navy | blue", "size 9 | UK");
- word *t* is a closing word;
- X still matches the reading at *t*.

This is sound for two reasons. A late constraint can only narrow the set, so it never displaces X. And a correction has to change a slot, which in the kit's data is always announced by a marker word. After a correction has been made and resolved, plain filler is also accepted as closing.

The rule only commits on closing words, not on any clean word, because of measurements. The kit places corrections right after a budget ("within Rs. 1500, no, change that to Urbanyx"). Allowing commits on cue words added 0.7 points on dev, but made 3 wrong commits on dev and 12–16 on each 600-request stress set. The closing-words rule made 0 in every case.

**4. `finish()`.** It re-parses the full request, takes candidates from the cache (or a new search), and confirms the early commit. If nothing fits, it drops filters in order of least confidence: price, size, brand, colour. If several products fit, it ranks them by keyword overlap and then by price, as `search.py` does.

**Evidence.**

| Set | Score | Accuracy | Wrong commits |
|---|---|---|---|
| Dev (300 requests) | 44.1 (baseline 20.0) | 1.000 | 0 |
| Stress sets, unseen wording (3 × 600) | 45.3–45.5 | 1.000 | 0 |

On dev, the agent commits early in 146 of 300 requests, and the filters reported at the last word match gold for all 300. Forty parser unit tests cover phrasing that is not in dev.

**Cost and deployment.** Pure Python with no model calls: 0.17 ms per word on a laptop CPU and about one search per request. A store wraps `observe()` in a small API; the lexicon rebuilds from any catalogue and grows with distinct attribute values, not product count. **Limits:** it relies on corrections being announced by a marker word, and unknown words make it wait rather than guess.
