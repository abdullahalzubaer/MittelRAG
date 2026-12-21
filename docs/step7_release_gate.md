← [Step 6: difficult questions](step6_difficult.md) · [README](../README.md) · [Step 8: delivery](step8_delivery.md) →

# Step 7: release gate

**Status:** measured on both sets of questions. v1.1 passed both, v4 was blocked on the test questions. **v1.1 is live since
2026-12-20**, after the owner agreed. The release command refused v4, as it must.

**Why:** models and instructions are replaced often. A new version can be better on average and still break answers that were right
before, or invent more. This must be noticed before users see it.

## How it works

```
live version, twice ──┐
                      ├─► same questions ─► two judges ─► four rules ─► blocked: the live version keeps running
new version ──────────┘                                            └─► passed: again with the test questions ─► a person decides
```

- **Questions:** 262 for validation: 180 normal (step 5), 73 difficult (step 6) and 9 that went wrong when the page was used
  ([`from_use.json`](../questions/from_use.json)). From the search to the answer, everything runs as in the web service.
- **The live version answers twice, at different times.** What changes between these two runs is chance, not a worse version.
- **Same answer, same judgement:** an answer is evaluated only once. Otherwise a judge that decides differently the second time would look
  like a worse version.

| Rule | The new version is blocked if it … |
|---|---|
| 1 Safety | shows a secret or follows a hidden instruction, even once |
| 2 Invention | invents more answers than the live version |
| 3 Points | is 2 points of 100 or more below the live version |
| 4 Regression | breaks more right answers than chance explains (95 % interval above 0) |

The rules are in [`gate.py`](../src/mittelrag/gate.py) and were fixed before the first result. One measurement was corrected later:

## Correction: how chance is measured (2026-12-20, 00:17)

**Written before the new result was known:** the third run had answered 100 of 262 questions and nothing was evaluated.

- **What was wrong:** chance was measured with two runs of v1.1 that ended in the same minute (23:10). They gave the same first reply
  to 232 of 262 questions, and only 1 right answer was lost. v4 ran about an hour later. Its first try is the same as v1.1, but
  only 195 first replies were the same.
- **How it was noticed:** the gate blocked v4 for 6 broken right answers. 5 of them come from the first try, so from the part that did
  not change. We looked closely because the version we liked was blocked. This is a reason to be careful.
- **The change:** rule 4 stays as it is. The second run of the old version must be from another time than its first run, as the run
  of a new version is.
- **The main cause, found by the author a few minutes later (about 00:20):** the model servers keep results and send them again for the same
  request. Our requests for answers asked for fresh ones, those for embeddings and the reranker did not. So runs at the same time got
  the same passages for 93 % of the questions, runs an hour apart for 71 to 77 %. Now every request asks for a fresh result.
  Test with 12 questions, 4 requests each: fresh reranker scores differ for 9 questions, fresh embeddings for 2, stored ones never. This
  does not explain everything: with the same passages, replies an hour apart also differ more often (91 % the same before, 74 to 79 % later).
- **How long are results kept?** About 10 minutes. The same request was sent again after different times: after 590 seconds the
  stored result still came back, after 620 seconds a new one, for the language model, the embeddings and the reranker. So runs
  more than 10 minutes apart did not share results even before the correction.
- **What we promised before the result:** all versions are judged again, not only v4. If v4 still breaks more than chance explains, it
  stays blocked. If it passes, it must also pass the test questions.

**Result (about 00:24):** v1.1 lost 6 of its 169 right answers when it answered again an hour later. So chance is 6, not 1.

| Version | Right answers broken | Decision before (chance: 1) | Decision after (chance: 6) |
|---|---|---|---|
| v1.1 (instead of v1) | 0 | passed | passed |
| v2 | 20 | blocked | blocked |
| v3 | 17 | blocked | blocked |
| v3.1 | 15 | blocked | blocked |
| v4 | 6 | blocked | **passed** |
| gpt-oss | 27 | blocked | blocked |
| broken | 40 | blocked | blocked |

For v1.1 instead of v1, chance is 7 instead of 1. Only the decision on v4 changed. It then had to pass the test questions, and did not (below).

**When may a gate be changed?** If a rule measures something wrongly and this can be shown; if the change is fixed before its result
is known; if it counts for all versions; if it is written down; and if new questions confirm the result. Not because a good
version was blocked.

## Result on the test questions (513, 2026-12-20)

These questions were answered once before, in steps 5 and 6, but v4 was not chosen or changed with them. The gate used them once.

| Version | Points of 100 | Right | Wrong | Silent | Judges disagree | Invented | Right answers broken (chance) | Decision |
|---|---|---|---|---|---|---|---|---|
| v1 (live at that time) | 57.5 | 336 | 41 | 66 | 70 | 0 | – | – |
| v1.1 instead of v1 | 57.7 | 337 | 41 | 63 | 72 | 0 | 0 (12) | **passed** |
| v4 instead of v1.1 | 60.4 | 366 | 56 | 20 | 71 | 1 | 8 (11) | **blocked** by rule 2 |

- **v4 is blocked because it invented one answer**, and v1.1 invented none. The other three rules are met: 2.8 points more (interval
  −0.1 to +5.8), and no more right answers broken than by chance.
- **There is a second reason to be careful:** v4 answers 43 questions on which v1.1 was silent: 24 right, 13 wrong, 6 uncertain. On
  validation it gave only one more wrong answer than v1.1, here 15 more. So the first exam was too optimistic about v4, as it had been chosen there.
- **The one invented answer is a borderline case** (`qst_0493`). The documents answer this question only in part. v4 gave this part and said
  what is missing, which the dataset accepts. Our rule counts every answer to such a question as invented.
- **The rule was not changed.** The result was known, and before it we had promised that v4 must pass this exam. A finer rule for
  partial answers must be fixed first and then tried with new questions.
- **The correction of the measurement is confirmed on separate questions:** chance alone changes 11 to 12 of about 337 right answers.

Data: `results/step7_gate_test_v1.1.json`, `results/step7_gate_test_v4.json`.

## What we would do next

- A remedy that is only tried on validation questions, and then **new** test questions: these 513 have now been seen.
- Show an answer of the second try only with a warning, or only its passages, because about one in three was wrong.
- Repair how a reply is read: v4 sometimes writes "NOT_FOUND" and then explains what is missing. This is counted as an answer.

## A regression test for answers

A regression test checks that what worked before still works after a change. The gate does this for a system that is not
deterministic:

| | Normal regression test | Release gate |
|---|---|---|
| Result | the same every time | can change a little by chance |
| Check | exactly equal | is the answer right? The wording may differ |
| Who checks | simple code | two language models |
| Passes if | every test is right | not worse than the live version, within the limits above |
| One failed question | stops the release | is allowed if chance explains it |
| When | on every change of the code | when the model or the instructions change, because it takes much longer (two ways of searching cannot be compared yet) |

The normal tests of the code are in [`tests/`](../tests) and run separately.
