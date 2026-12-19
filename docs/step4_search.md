← [Step 3: policy tagging](step3_policy_tagging.md) · [README](../README.md) · [Step 5a: judge](step5_judge.md) →

# Step 4a: which search finds the right document?

**Goal:** choose the search of the assistant by measuring, not by taste. If the search misses the document, no language model can give the right answer.

`[Dn]` = design decision, `[Wn]` = weakness; all below.

## What was compared

```
question ─► by words (BM25) ──────────┐
        └─► by meaning (embeddings) ──┴─► merged list [D1] ─► reranker sorts the first 50 again [D2] ─► first 10 documents
```

Seven ways: each search alone, both together, and both with a reranker, with two embedding models. Every way gets the
same questions and passages.

**Validation and test.** The choice was made on 159 validation questions and written down; then 371 other questions, the
test set, were run once. Questions without an answer are left out, because there is no document to find; whether the
assistant then says "I don't know" is measured in step 5.

**Measure.** Recall@10: share of the correct documents among the first 10 found. The interval shows how much the
result could change with other questions of the same kind.

## Result

All numbers: [README](../README.md#results-so-far) and [technical report](../technical_report/technical_report.pdf);
data: `results/step4_search_tune.json`, `results/step4_search_test.json`.

| The chosen search compared with | Validation, points | Test, points | Test, 95 % interval |
|---|---|---|---|
| by words | +11.8 | +14.8 | +11.3 to +18.6 |
| by meaning, Qwen3-4B | +9.8 | +1.7 | −0.5 to +3.9 |
| both, without reranker | +4.6 | +2.8 | +0.8 to +4.9 |
| both with reranker, Octen-8B | −0.2 | −1.1 | −2.2 to −0.1 |

- **Holds:** clearly better than the search by words, and the reranker helps.
- **Does not hold:** the large lead over the search by meaning alone. It remains on the company documents (+7.6, interval
  +4.0 to +11.8), but not on the Wix help pages (−3.1, interval −7.4 to +0.7).
- Octen-8B is slightly better on the test questions, by about one point.

## Design decisions

**D1. Merge by place, not by score.** The scores of the two searches cannot be compared, so only the place in each
list counts (reciprocal rank fusion, usual constant 60).

**D2. The reranker sorts only the first 50.** It reads question and passage together, which is more exact but too slow for
all 84,483 passages. It adds about half a second per question.

**D3. Qwen3-Embedding-4B, not Octen-Embedding-8B.** Equal on the validation questions, smaller, faster (0.21 instead of
0.32 seconds) and already in the database.

**D4. The choice stays after the test.** If we switched to whatever won the test, the test would no longer be a test. The
choice also fits the purpose: it is strongest on company documents, which is what this assistant is for.

## Weaknesses

**W1. The choice depends on the documents.** For a collection of help pages, the search by meaning alone could be the
better and simpler choice. Every company should measure with its own questions.

**W2. Questions that need several documents are harder.** On the Wix questions with more than one correct article, the
chosen search finds 69 % of them, on the other Wix questions 88 %.

**W3. Only ready-made questions.** Real users write shorter and less clear questions. Step 6 adds difficult ones.

## Short version

Searching by words and by meaning together, then sorting again with a second model, finds 90 % of the correct documents.
That is clearly better than a normal keyword search. Compared with the search by meaning alone, it pays off for
company documents, but not for every kind of document.
