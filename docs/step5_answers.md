← [Step 5a: judge](step5_judge.md) · [README](../README.md) · [Step 5c: agentic search](step5_agentic.md) →

# Step 5b: which language model answers best?

**Status:** done. `qwen38-27b` was chosen on the validation questions and checked once on the test questions.

**Why:** the web page started with `qwen38-27b`, a temporary choice. The model should be chosen by measuring, like the search.

## How it works

```
question ─► search of step 4a, once ─► the same 10 passages for every model ─► six answers ─► two judges ─► points
```

- **Models:** `gpt-oss-120b`, DeepSeek-V4-Flash, Qwen3.6-35B, `granite-4.1-3b`, `qwen38-27b`, `gemma4-31b-it`.
- **Questions:** 180 for validation, 420 for the test, from the three datasets; 21 and 49 of them have no answer.
- **Judges:** the two of [step 5a](step5_judge.md). They are language models; there is no human evaluation.

| What happens | Points |
|---|---|
| correct answer (both judges say so), or "I don't know" when there is no answer | +1 |
| "I don't know" although there is an answer, or the judges disagree | 0 |
| wrong answer (both judges say so), or an answer when there is none | −1 |

## Result on the validation questions (180)

| Model | Points per question | Right | Wrong | Judges disagree | "I don't know" although there is an answer | Invented an answer (of 21) |
|---|---|---|---|---|---|---|
| Qwen3.6-35B | 0.47 | 104 | 20 | 27 | 29 | 0 |
| **`qwen38-27b` (chosen)** | 0.45 | 99 | 18 | 20 | 43 | 0 |
| `gpt-oss-120b` | 0.43 | 111 | 34 | 30 | 5 | 5 |
| `gemma4-31b-it` | 0.41 | 103 | 29 | 38 | 10 | 3 |
| DeepSeek-V4-Flash | 0.33 | 84 | 25 | 25 | 46 | 0 |
| `granite-4.1-3b` | 0.10 | 72 | 54 | 20 | 34 | 6 |

Invented answers are also counted as wrong. Data: `results/step5b_answers_tune.json`.

- **The first four are not measurably different.** `qwen38-27b` is chosen by D2: 0.017 behind the first one counts as equal, and
  for none of its answers did both judges find an unsupported statement (Qwen3.6-35B: 2.3 %).
- **The small granite model cannot replace a larger one:** 0.35 points behind, interval 0.23 to 0.47.
- **Weakness of the chosen model: too careful.** In 37 of its 43 wrong "I don't know", the correct document was among
  the passages. A better prompt could help; that would be a case for the release gate of step 7.

## Result on the test questions (420, run once)

| Model | Points per question | 95 % interval | Right | Wrong | Judges disagree | "I don't know" although there is an answer | Invented an answer (of 49) |
|---|---|---|---|---|---|---|---|
| `gpt-oss-120b` | 0.53 | 0.46 to 0.60 | 278 | 56 | 78 | 8 | 7 |
| **`qwen38-27b` (used)** | 0.48 | 0.42 to 0.55 | 248 | 45 | 57 | 70 | 0 |
| Qwen3.6-35B | 0.41 | 0.35 to 0.48 | 234 | 61 | 66 | 59 | 3 |
| DeepSeek-V4-Flash | 0.39 | 0.32 to 0.46 | 219 | 56 | 57 | 88 | 0 |
| `gemma4-31b-it` | 0.39 | 0.31 to 0.46 | 235 | 73 | 92 | 20 | 11 |
| `granite-4.1-3b` | 0.13 | 0.05 to 0.21 | 171 | 118 | 62 | 69 | 21 |

Data: `results/step5b_answers_test.json`.

- **The choice holds, but another model is ahead.** `gpt-oss-120b` has 0.045 points more, not measurably (interval −0.02 to +0.10),
  and both judges put it first. `qwen38-27b` is measurably better than the other four.
- **The two fail in different ways.** `gpt-oss-120b` gives 30 more right answers, but also 11 more wrong ones, 7 of them
  invented. `qwen38-27b` never invented an answer, but stayed silent 70 times although there was one.
- **The choice was not changed after the test.** Otherwise the test questions would become validation questions. If the new
  instructions of step 7 do not make `qwen38-27b` less careful, `gpt-oss-120b` is the first candidate for the release gate.
- **No sign of self-preference:** less than 1 point for both judges.

## Settings

| Setting | Value | Why | Compared with others? |
|---|---|---|---|
| Temperature | 0 | an answer from documents should be as repeatable as possible | no |
| top_p, top_k, seed | not sent, so the server decides | not needed for the comparison | no |
| Longest reply | 4,000 tokens | enough for every answer | no |
| Reasoning before the answer | off for `qwen38-27b` | faster | no |
| Passage size | 800 characters | found most correct documents ([step 2](step2_connector.md)) | yes: 1,500, 3,000, whole documents |
| Passages for the model | the best 10 of the first 50 | a usual size | no |
| Agentic search | at most 2 rounds, 2 searches each, 5 new passages per search | limits the waiting time | only on or off ([step 5c](step5_agentic.md)) |

Temperature 0 does not make a served model repeat itself: the same question can still get a slightly different answer
([step 7](step7_release_gate.md)).

## Design decisions

**D1. A wrong answer costs a point.** If only correct answers counted, a model that always guesses would look good. The
benchmark CRAG (2024) counts in a similar way.

**D2. The rule was fixed before the first evaluation.** The highest mean on validation wins. Less than 0.02 apart counts as
equal; then the model with fewer unsupported answers is better.

**D3. Check for self-preference.** Both judges are also candidates. If the first place changes when only one judge
counts, we stop and discuss. This happened: the main judge alone puts `qwen38-27b` first, the second one `gemma4-31b-it`.
But neither puts its own model first, and neither is kinder to it than to the others (less than 1 point of difference).
So after the discussion the choice of D2 stayed.

**D4. The test has all six models.** Three were planned to save time, but the second judge was faster than expected (14
instead of 40 seconds). The test checks the choice; it does not change it.

Scripts: [`05b_answers.py`](../scripts/05b_answers.py) writes the answers, [`05b_judge.py`](../scripts/05b_judge.py) evaluates them.
