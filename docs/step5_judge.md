← [Step 4a: search](step4_search.md) · [README](../README.md) · [Step 5b: answers](step5_answers.md) →

# Step 5a: can a language model evaluate the answers?

**Why:** nobody can read hundreds of answers after every change. A language model can evaluate them, but first we must know
how often it is right. The known answers of the datasets are not enough: a right answer can use other words, and they do
not tell whether a new answer is supported by the passages.

| Question to the judge | Checked with | Script | Status |
|---|---|---|---|
| Is the answer supported by the passages? | 300 answers of RAGTruth with human annotations | [`05a_judge_supported.py`](../scripts/05a_judge_supported.py) | done |
| Is the answer correct? | 40 answers, annotated by Claude Opus 5.5 (high), **not by a human annotator** | [`05a_judge_correct.py`](../scripts/05a_judge_correct.py) | done |

## Part 1: supported by the passages

- **Data:** the question answering part of RAGTruth. 150 validation and 150 test answers, each half supported and half
  not, every answer to another question.
- **Measure:** the mean of two shares: supported answers judged as supported, and unsupported ones judged as not
  supported. Guessing gives 50 %.
- **Baseline:** similarity with a threshold. Better of two versions: the sentence of the answer that is least similar to
  any sentence of the passages.

| Judge | Validation | Test | Errors found (test) | False alarms (test) | Seconds |
|---|---|---|---|---|---|
| `gpt-oss-120b` (**main judge**) | 81.3 % | 83.3 % [77.3, 88.7] | 93 % | 27 % | 8 |
| Qwen3.6-35B with reasoning (**second judge**) | 82.0 % | 82.0 % [75.3, 88.0] | 88 % | 24 % | 40 |
| DeepSeek-V4-Flash | 76.7 % | 80.7 % [74.7, 86.7] | 95 % | 33 % | 6 |
| *Claude Sonnet 5.5 (reference)* | | 81.3 % [74.7, 87.3] | 88 % | 25 % | 3 |
| *Claude Haiku 5.5 (reference)* | | 80.0 % [74.0, 86.0] | 92 % | 32 % | 3 |
| Similarity, weakest sentence | 71.3 % | 70.0 % [62.7, 76.7] | 84 % | 44 % | |
| Qwen3.6-35B without reasoning | 64.0 % | 62.0 % [56.7, 67.3] | 99 % | 75 % | 2 |
| Similarity, whole answer | 59.3 % | 54.0 % [46.0, 62.0] | 51 % | 43 % | |

- **Cohen's kappa** (agreement beyond chance; 0 is chance, 1 is perfect) of the main judge with the human annotations: **0.67** [0.55, 0.77]. Second judge: 0.64,
  baseline: 0.40. Half of the answers are supported, so here kappa = 2 × agreement − 1.
- The main judge is clearly better than the baseline: +13.3 points, 95 % interval +5.3 to +21.3.
- The three best models are not measurably different from each other on the test answers.
- **Closed models as a reference:** Sonnet and Haiku are not measurably different from our open judges. They saw only the
  public test answers (0.80 US dollars through OpenRouter) and changed no choice. The prompt was adjusted while looking at
  the open models, not at them.
- **The human annotations are not perfect either.** For 13 of the 150 answers all five models (the three best open ones and
  the two closed ones) disagree with the human annotators, who called 12 of them supported. Example: the passage explains copying
  audiobooks *to* the iPhone, the answer says *from* it, and the annotators did not notice it.
- **A majority vote of the three open judges does not help:** 83.3 % on test, as the main judge alone, because they make
  the same mistakes: in 14 of its 25 wrong judgements all three are wrong.
- **The two judges together, as in the results** (a mark counts only where both agree): they agree on 130 of the 150 test
  answers, and on these with the human annotations for 87.4 % (kappa 0.75 [0.63, 0.86]); the other 20 count as uncertain.
  The 20 left out are harder cases, so this is not a fair comparison with one judge on all 150. Computed from the saved
  replies, without new model calls (`together` in `results/step5a_supported_test.json`).
- **Limit:** the main judge calls about one in four good answers not supported. It can compare models; a single judgement can
  be wrong.

## Part 2: correct

- **Answers:** 40 from six models on the validation questions: 20 that the main judge calls correct and 20 that it does not,
  over all three datasets.
- **Annotations:** [`judge_marks.json`](../questions/judge_marks.json), by Claude Opus 5.5 in Claude Code (thinking set to high, as
  reported by the owner), with a reason each, before comparing them with the judges. Reading 40 answers took the owner too
  long for this prototype.

| Judge | Agreement with Opus 5.5 | Only the 34 clear cases | Too strict | Too kind |
|---|---|---|---|---|
| `gpt-oss-120b` (main) | 90 % [80, 98] | 31 of 34 | 4 | 0 |
| Qwen3.6-35B with reasoning (second) | 90 % [80, 98] | 33 of 34 | 1 | 3 |
| Similarity, best possible threshold | 68 % [53, 80] | 23 of 34 | 13 | 0 |

- **Cohen's kappa** with Opus 5.5: 0.80 (main) and 0.79 (second); similarity: 0.40.
- **The two judges with each other:** kappa only 0.51, on 1,912 test answers of step 5b. They agree on 78 %; of the 412 other answers, 399 are
  correct only for the second judge, which is kinder. This is why an answer on which they disagree counts as uncertain.
- Both judges are good enough to compare models. The main judge is strict here as well: it rejected three clearly correct
  answers, among them one with the same 10 % as the known answer.
- **This is not a human evaluation.** It shows that language models agree with each other, and they can share a mistake.

## Decisions

- **D1. Rule before results.** Best on validation is the main judge, second best the second judge; less than 2 points
  apart counts as equal, then the faster one wins. So `gpt-oss-120b` (0.7 points behind Qwen, about 7 times faster).
- **D2. One change of the prompt.** With the first version all judges objected to introductions and fair summaries (false
  alarms 28 to 76 %). Version 2 says what not to check. The rule was applied to the run with version 2.
- **D3. Reasoning.** DeepSeek's reasoning did not end within 6,000 tokens for 9 of the first 12 answers, so it judges without.
  Qwen was tried both ways; without reasoning it calls most good answers unsupported.
- **D4. Two judges of different companies.** The judges are also among the models compared in step 5b. Both evaluate the
  answers of all models, so a preference for the own answers can be seen. Where the two disagree, the answer counts as uncertain, and
  we report how many there are.

## Limits

- RAGTruth is English, and its answers come from older models (2023).
- Half of our sample is unsupported; in real use it is fewer, so more of the alarms would be false.
- Part 2: only 40 answers, annotated by another language model. For three of them it had seen the main judge's judgement before.
  The main judge evaluated them while the sources of
  `gpt-oss-120b` still looked different (【2】 instead of [2]); it could have recognised its own answers.
