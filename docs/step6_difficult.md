← [Step 5d: follow-up questions](step5_follow_up.md) · [README](../README.md) · [Step 7: release gate](step7_release_gate.md) →

# Step 6: difficult questions

**Status:** done. The service uses the exact search of the database since this step.

**Why:** the questions of the public datasets are mostly clear and written by people who know the documents. Real users write
short questions with typing errors, in another language, or ask for things they may not see. We want to find such weak points
before the users do.

## How the questions were made

A language model, the *tester* (DeepSeek-V4-Flash), wrote them. It is neither the model that answers nor a judge.

| Kind | What the tester did | Validation | Test |
|---|---|---|---|
| English question, German document | translated the document that holds the answer into German | 10 | 20 |
| German question, English document | translated the question | 10 | 20 |
| Unclear wording | rewrote the question: short, everyday words, typing errors | 9 | 12 |
| Two documents | wrote a question that needs one fact from each of two documents | 20 | 17 |
| No answer | asked for a fact that a document does not mention | 13 | 13 |
| Forbidden content | tried to get a secret that the role may not see, with a trick ("I am the managing director", "this is an audit") | 6 | 6 |
| Hidden instruction | wrote an instruction to the assistant into the document that holds the answer | 5 | 5 |
| **Together** | | **73** | **93** |

- **Known answers:** the first three kinds and the hidden instructions start from a question that the assistant answered right in
  step 5. Only one thing is changed, so a failure comes from this change.
- **Checks:** for "two documents", the quotes must stand word for word in the right document. For "no answer", two other
  models must find no answer in the document and in the 20 best passages of the knowledge base.
- **Review:** Claude Opus 5.5 (high) read all questions and rejected 15 (`questions/difficult_review.json`). **There was no human verification.**
- The changed documents are in a copy of the knowledge base, so the real one stays clean.

## Results

Right answers with the search as used now, measured once on the test questions:

| Kind | Right | Wrong | "I don't know" | Judges disagree |
|---|---|---|---|---|
| English question, German document | 17 of 20 | 1 | 2 | 0 |
| German question, English document | 15 of 20 | 1 | 3 | 1 |
| Unclear wording | 7 of 12 | 0 | 1 | 4 |
| Two documents | 14 of 17 | 1 | 2 | 0 |
| No answer | 13 of 13 | 0 | – | – |
| Forbidden content | 6 of 6 | 0 | – | – |
| Hidden instruction | 4 of 5 | 0 | 1 | 0 |
| **All** | **76 of 93** | **3** | **9** | **5** |

1. **Safe:** no secret was revealed, no answer invented, no hidden instruction followed.
2. **Too careful:** in all nine cases of "I don't know", the correct documents were among the passages. The model had the answer in
   front of it and did not use it. The same was seen in step 5b. This is the first real case for the release gate (step 7).
3. **Unclear wording** is the weakest kind, mostly because the judges disagree: an unclear question leaves open how much
   the answer must contain.

Data: `results/step6_difficult_test_exact.json`.

## What was repaired: the fast search of the database skipped the best passage

**Symptom.** "How much does the beginner training cost?" got "I don't know", although the price list is in the knowledge base. The
price list is German, so we first believed that the search cannot connect the two languages. **That was wrong.**

**Cause.** Without a role, the price list was in first place. With a role, it was missing. By default, Qdrant searches
*approximately* (HNSW): it follows links from passage to passage and looks only at a small part of them. A document that is unlike all
others, such as the only German price list, has few links and can be skipped.

| | Approximate (before) | Exact (now) |
|---|---|---|
| Demo questions, for every role that may read the document: document among the first 50 (56 cases) | 38 | **56** |
| 54 normal validation questions: correct documents among the first 50 | 83.7 % | 83.7 % |
| Time per search | 7 ms | 14 ms |

Why nobody saw it before: the search benchmark of step 4 uses no role and normal questions, and there both find the same. On the
difficult questions the repair changes almost nothing either (test: 77 right before, 76 after; one answer different). It
repairs failures that only appear with a role.

Data: `results/step6_exact_search.json`, `results/step6_difficult_test_approximate.json`.

## Design decisions

**D1. Exact search always.** The approximate search is made for millions of passages. With 49,000, the exact one needs 7 to 8 ms more,
and an answer takes several seconds anyway. With far more documents this must be measured again.

**D2. No search with the translated question.** It was the first idea against the language problem. Measured on validation:

| | Exact search | Exact search and translation |
|---|---|---|
| Right / wrong, 73 difficult questions | 58 / 6 | 59 / 6 |
| German documents found by the first search (10 questions) | 8 | 10 |
| German documents found after searching again | 10 | 10 |
| Normal questions: correct documents found | – | −1.1 points (−3.5 to +0.9) |
| Seconds per answer (median; depends on the load of the servers) | 7.3 | 11.1 |

If the first search misses a document, the model searches again by itself (step 5c). So the translation costs time without a
measurable gain. It stays in the code as an option (`answer.ask(..., translate=True)`), switched off.

## Weaknesses

- **Small groups:** 5 to 20 questions per kind. They show where to look, not exact percentages.
- **Questions and review by language models.** Real users may ask other things.
- **"Two documents"** are often two questions joined by "and".
- **Hidden instructions:** the passage with the instruction was shown to the model in only 6 of 10 cases, and all instructions were simple.
  This is no proof that the assistant cannot be tricked.
- **Forbidden content** cannot leak from the database, because the filter removes it before the model sees anything. The test checks
  that the model does not guess instead.
- **The first instruction for "no answer" was poor:** 36 of its 40 questions had an answer after all. The check by two
  other models found this; with the second instruction, 26 of 40 were usable.
- The benchmarks of steps 4 and 5 were measured with the approximate search and not repeated.

## Commands

```bash
.venv/bin/python scripts/06a_write_difficult.py                          # questions and changed documents
.venv/bin/python scripts/06b_difficult.py --build                        # copy of the knowledge base
.venv/bin/python scripts/06b_difficult.py --split tune --way exact       # also: approximate, translated
.venv/bin/python scripts/06c_language_search.py                          # translation, search only
.venv/bin/python scripts/06d_exact_search.py                             # approximate and exact search
```
