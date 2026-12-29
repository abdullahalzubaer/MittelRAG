← [Step 5b: answers](step5_answers.md) · [README](../README.md) · [Step 5d: follow-up questions](step5_follow_up.md) →

# Step 5c: one search or agentic RAG?

**Status:** done. Agentic RAG was chosen on the validation questions, checked once on the test questions, and is used by the
service.

**Agentic RAG** means here: the language model decides whether something is missing and writes its own new searches. It is
similar to tool calling with one tool, but the model asks in a short JSON reply and our program runs the search. The first
search always runs. So it is a simple form of agentic RAG: one model, one search tool, at most two extra rounds, and no separate plan.
Until 2026-12-29 we called it "agentic search".

**Why:** some answers are spread over several documents, and one search can miss one of them. Searching again costs time, so
it should only be used if the answers really get better.

```
first search ─► model: is something missing? ── no ──► answer
                       │ yes                              ▲
                       └─► up to 2 new searches, 5 new passages each ─► (at most 2 rounds)
```

## How it was compared

- Both ways use the same questions, the same model (`qwen38-27b`) and the same first search, and the points and judges of
  [step 5b](step5_answers.md). There was no human evaluation.
- If the model asks for no further search, the answer is the same one. So a difference can only come from more searches.

## Result on the validation questions (180)

| | One search | Agentic |
|---|---|---|
| Points per question | 0.450 | **0.494** |
| Right / wrong | 99 / 18 | 103 / 14 |
| "I don't know" although there is an answer | 43 | 40 |
| Invented answers (of 21) | 0 | 0 |
| Correct documents among the passages | 89.6 % | 90.8 % |

- **Gain:** +0.044 points, 95 % interval +0.011 to +0.083. Six questions got better, none worse. All six are from the
  enterprise dataset.
- **Searched again for 32 of 180 questions.** Deciding that nothing is missing takes about 0.7 seconds; searching again about
  6.5 seconds.

Data: `results/step5c_agentic_tune.json`.

## Result on the test questions (420, run once)

| | One search | Agentic |
|---|---|---|
| Points per question | 0.483 | **0.510** |
| Right / wrong | 248 / 45 | 255 / 41 |
| "I don't know" although there is an answer | 70 | 58 |
| Invented answers (of 49) | 0 | 0 |
| Correct documents among the passages | 88.1 % | 89.6 % |

- **The gain holds, but it is smaller:** +0.026 points, interval +0.007 to +0.050. Ten questions got better, two worse: five better
  and one worse each for the enterprise and the Wix questions, no change for the German ones.
- **Searched again for 87 of 420 questions.**

Data: `results/step5c_agentic_test.json`.

## Design decisions

**D1. The rule was fixed before the first full run.** Agentic RAG is used only if it gains at least 0.02 points per question
on validation. Otherwise one search stays, because it is faster.

**D2. At most two more rounds.** Without a limit, a question without an answer would be searched for forever.

**D3. Every further search has the same role filter.** More searches never mean more rights; an automatic test checks it.

**D4. The page shows what the model did:** the number of additional searches and rounds, the words of each search, and whether
the limit was reached. A menu switches back to one search.

## Weaknesses

**W1. Few questions change:** 12 of 420 on the test. The gain is real but small.

**W2. It does not help a model that is too careful.** In three cases read by Claude Opus 5.5 (high) (not a human annotator), the answer stood in the first passage, and the
model still said "I don't know". That needs better instructions (step 7).

**W3. A role that may not read the answer waits longer**, because the model searches again in vain, about 4 to 8 seconds.

**W4. More searches reach the limit of the server sooner.** While a benchmark was running with the same key, the embedding
server refused requests (status 429) and the first answers took about 35 seconds. The log of the service now shows such waits.

Script: [`05c_agentic.py`](../scripts/05c_agentic.py)
