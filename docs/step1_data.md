[README](../README.md) · [Step 2: connector](step2_connector.md) →

# Step 1: data and models

**Goal:** one common format for three public datasets, and a tested connection to the models.

`[Dn]` = design decision, `[Wn]` = weakness; all below.

## What it does

```
scripts/01b_check_unanswerable.py                   [D4]   result in git, so only needed to repeat the check
  find German questions that have no answer once their correct passage is removed

scripts/01_data.py
  download three datasets at a fixed version        [D1]
  choose questions and documents                    [D2] [D3] [D4]
  mark 30 % of the questions as tune, 70 % as test  [D5]
  write data/<dataset>/docs.jsonl, questions.jsonl and data/manifest.json
```

| Dataset | Documents | Questions | of these unanswerable |
|---|---|---|---|
| enterprise | 5,000 | 200 | 20 |
| wix | 6,221 | 200 | 0 |
| german | 6,186 | 200 | 50 |

A question has: text, correct answer, single facts of the answer (enterprise only), the correct documents, its type,
and `tune` or `test`.

## Models

`endpoints.yaml` lists every model; `src/mittelrag/llm.py` calls them (`chat`, `embed`, `rerank`) and tries again when a
server is busy. Checked on 2026-12-16 with one request each: 6 chat, 2 embedding and 1 reranking model answer.

## Design decisions

**D1. Fixed versions.** The script names the exact version of each dataset, and `data/manifest.json` (in git) holds
checksums. So we can always say which data a result belongs to.

**D2. Similar documents, not random ones.** With 5,000 random documents, keyword search already finds 93 % of the
correct documents in its first 10 results: too easy to compare methods. So for each correct document we add the 8 most
similar ones and fill up with random ones. In a trial this lowered the value to 89 %, about as hard as 20,000 random
documents (88 %).

**D3. Similar to the correct document, not to the question.** Choosing by the question is harder (85 %), but it would
collect exactly the documents that mislead keyword search, and be unfair to it. Exception: unanswerable questions have
no correct document, so there we use the question.

**D4. Own, checked unanswerable questions for German.** GermanRAG has 1,119 "unanswerable" questions, but 1,116 of
them are answered by another passage in the same dataset, and our search looks through all passages. Our first idea,
removing the correct passage, was not enough: in a check of 30 such questions, two models found an answer elsewhere
for 14 and disagreed on 4. So `01b` checks 100 candidates: 59 are unanswerable for both models, 9 disputed, 32
answerable. We use the first 50 of the 59; all decisions are in `questions/german_unanswerable.json`.

**D5. Tune and test.** Prompts and settings are chosen on `tune` only. Otherwise the final score would be too good,
because the system was fitted to the same questions.

**D6. More of the difficult question types** (enterprise): keyword search already finds everything for some types, so
they cannot show a difference.

## Weaknesses

**W1. A similar document may also contain the answer** without being listed as correct. Then a good search result is
counted as wrong.

**W2. The check in D4 can miss an answer**, because the search did not find the passage or both models overlooked it.
Also, the questions kept are those that these two models recognise as unanswerable, which may make them a little
easier for the same models.

**W3. The choice of types and documents (D2, D6) used keyword search on all answerable questions**, test questions
included. No prompt or setting was chosen this way, but our set is harder for keyword search than a random one.

**W4. German search is easy, and the text is not from companies.** On the tuning questions, keyword search finds 93 %
of the correct German passages in its first 10 results (45 questions), against 80 % for enterprise (54) and 63 % for
wix (60). German therefore mainly tests answers and "I don't know". With only 21 questions the value had moved between
81 % and 100 % from one random choice to the next, one reason for using 200 German questions instead of 100.

## Short version

We have three piles of documents with questions whose answers we know: an invented company, real customer questions
and German. We made sure that finding the right document is not too easy, that "I don't know" is sometimes the right
answer, and that the final test questions stay untouched until the end.
