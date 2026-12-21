# Notes for the report

Findings to include, collected step by step.

## 1. A small change in wording broke the search without any error (step 2)

The embedding model expects a short instruction in front of each question. We first wrote it in our own words. Nothing
failed, but dense retrieval found far fewer correct documents.

| Dataset | Documents | Passages | Questions | BM25 | Own words | No instruction | From the documentation |
|---|---|---|---|---|---|---|---|
| enterprise | 5,000 | 48,752 | 54 | 84 % | 43 % | 74 % | 75 % |
| wix | 6,221 | 23,631 | 60 | 70 % | 68 % | 79 % | 83 % |
| german | 6,186 | 12,100 | 45 | 93 % | 51 % | 98 % | 98 % |

- Measure: recall@10, the share of the correct documents among the first 10 documents found, as an average over the
  questions. Tune questions with an answer only. Source: `results/step2_instruction.json`, from
  `scripts/02c_instruction.py`.
- Our own wording was worse than no instruction at all.
- How it was noticed: on German, dense retrieval was far below BM25, which needs no instruction.
- Lesson: compare every change with a simple method on questions with known answers. This is the reason for the release
  gate (RQ3); this wording can be one of the versions broken "on purpose" there.
- Limits: one embedding model, few questions; repeated runs differ by about one question.

## Step 3: a safe default can hide a weak model (2026-12-19)

- If a model's reply cannot be read, the passage counts as confidential, so that an error never opens a document. Corrected in step 7: management may read
  confidential documents but not personal ones, so a failed passage now counts as both.
- With the first prompt, `granite-4.1-3b` gave two labels ("internal, confidential") for 7 of 30 tune texts. Six of the
  7 were confidential, so the default counted as correct and hid the problem: 2 leaks.
- With a prompt that asks for exactly one label, all replies were readable and 5 leaks became visible
  (`results/step3_taggers_tune_v1.json`, `..._v2.json`). Lesson: always report failed replies next to the score.
- Final comparison, 30 unseen texts (`results/step3_taggers_test_v2.json`): granite 26 correct, 2 leaks; `qwen38-27b`
  and `gpt-oss-120b` 29 correct, 0 leaks. Their only "mistake" is text 38 (an open security hole), where the owner
  chose internal and both models said confidential. The label was not changed after seeing the result.
- The fixed rules did not change any final score; they save a model call for 4 of 30 texts.
- Limits: 30 short invented texts, and the same author wrote the texts, rules and prompt. Too few to prove a
  difference between the models, and too easy to separate the medium and the large one.

## Step 3: the form of the question caused a leak (2026-12-19)

- Prompt v2 asked for exactly one label. A text about the planned dismissal of a named person became "personal" only, so
  all of HR could have read a confidential plan. Prompt v3 allows both labels, and the same text is now correct.
- Lesson: before blaming the model, check whether the correct answer was possible at all.

## Step 3: a second look at the whole document (2026-12-19)

Final half, used once: 25 real documents (20 internal, 5 confidential) and 25 other documents with one hidden secret.
Source: `results/step3_documents_test_v3_v1.json`.

| Model | Look | Correct | Too strict | Leaks | Secrets found |
|---|---|---|---|---|---|
| qwen38-27b, first look without reasoning | first | 21 | 3 | 1 | 24 |
| | second | 21 | 4 | 0 | 25 |
| qwen38-27b, reasoning in both | first | 21 | 4 | 0 | 25 |
| | second | 19 | 6 | 0 | 25 |
| gpt-oss-120b, reasoning in both | first | 15 | 10 | 0 | 25 |
| | second | 14 | 11 | 0 | 24 |

- The second look repairs a fast first look. After a first look with reasoning, it only made the result stricter here.
- The largest model was the least useful: no leak in the real documents, but it locked 11 of the 20 normal ones.
- The setup was chosen on the other half (23 of 25 correct, 0 leaks, 25 of 25 secrets), before the final half was run.
- A few answers never ended and blocked the run for up to 23 minutes. Since then, an answer has a maximum length, and a
  request that timed out is not repeated. 5 second looks failed in the final run (1 with the setup used); for these the
  stricter alarms of the first look counted.
- Limits: few documents; differences of one or two are chance. Labels and secrets were written by an AI assistant, without
  human verification of the 50 documents. 16 of the 50 were annotated as doubtful in advance, among them all 4 that are
  too strict with the setup used.

## Step 4: the test questions corrected us (2026-12-19)

- On the validation questions, the chosen search was 9.8 points better than dense retrieval alone; on the test
  questions only 1.7 (interval −0.5 to +3.9). Part of the first lead was luck. Lesson: this is why the test set is separate.
- The better search depends on the documents: company documents +7.6, Wix help pages −3.1 (interval includes 0).
- The text template from the reranker's model card made the results worse (validation: 91.8 % instead of 93.3 %, interval
  of the difference includes 0). Our server probably adds it already. Together with finding 1: how a model is called
  must be measured on the server that is used.

## Step 5a: the judge finds errors but is too strict (2026-12-19)

- 150 RAGTruth test answers, run once: `gpt-oss-120b` agrees with the human annotations for 83.3 %, similarity with a threshold for 70.0 %
  (+13.3 points, interval +5.3 to +21.3). It finds 93 % of the unsupported answers but also objects to 27 % of the good ones.
- Reference: Claude Sonnet 5.5 81.3 %, Haiku 5.5 80.0 % on the same test answers; not measurably different. So the limit is
  probably the task and the human annotations, not that our judges are open models. All five models disagree with the annotators on 13 of
  150 answers; in at least one of them (audiobooks to or from the iPhone) the annotators missed an error.
- A majority vote of three judges gives the same 83.3 %: they share their mistakes (checked after the test run).
- A judge with a clear weakness is still useful to compare models, not to decide about a single answer.
- Reasoning matters for the judge: Qwen3.6-35B has 82 % with and 62 % without it, but needs 40 instead of 2 seconds.
- A first prompt made all judges complain about introductions such as "based on the passages". Changed once, on validation.
- Correct or not: 40 answers annotated by Claude Opus 5.5 (Claude Code, thinking high), not by a human annotator. Both judges agree with
  it for 36 of 40, similarity for 27. The main judge is never too kind, 4 times too strict.
- `gpt-oss-120b` names sources as 【2】: our page would have shown no source, and a judge could recognise its own answers.
- The models differ a lot in saying "I don't know" although the answer exists (validation: 5 of 159 for `gpt-oss-120b`, 46
  for DeepSeek-V4-Flash). Counts only, not yet evaluated.

## Step 5b: too careful, although the document was found (2026-12-19)

- Validation: `qwen38-27b` says "I don't know" for 43 of 159 questions that have an answer. For 37 of them the correct document
  was among the 10 passages (the document, not necessarily the right passage). So the search is probably not the main cause.
- Three of them read one by one by Claude Opus 5.5 (high) (not a human annotator): each time the answer stands almost word for word in the first passage. Asked whether a passage is
  missing, the same model says no; asked for the answer, it says "I don't know". So the instructions for the answer are the
  first thing to change, not the search.
- To do in step 7: new instructions (`answer_v2`) as a real candidate for the release gate. It must give more right answers
  without more wrong or invented ones.
- Neither judge prefers its own model: less than 1 point of difference to how it treats the other models.

## A rating by a user separates two problems that look the same (2026-12-19)

- The first rating on the page: "I don't know" for "How much does the beginner training cost?". Two causes give the same reply:
  1. The search fails: English question, German document, not among the first 50 of BM25 or dense retrieval (also "When is lunch served?").
     The best reranker score is 0.01.
  2. The model is too careful: for "Who in the support team will be dismissed?" the right passage is first with score 1.0, and
     the model still says "I don't know".
- **Corrected in step 6:** cause 1 was not the language. The approximate search of the database skipped the document as soon as a role
  was chosen. "When is lunch served?" is found now, but the model stays silent.
- The training question had worked while fewer documents were labelled (saved answers of the same day: "490 Euro", document in
  first place). Probable reason: more visible documents, more competitors.
- Lesson: save the sources and scores with a rating, otherwise one repairs the wrong part.

## Step 5c: searching again helps a little (2026-12-19)

- Test: +2.6 points of 100 (interval +0.7 to +5.0); on validation it was +4.4. 10 of 420 questions better, 2 worse.
- The model searched again for 87 questions, mostly without a change of the result.

## Step 6: a plausible explanation was wrong (2026-12-19)

- "English question, German document" explained the failed search so well that a remedy (translation) was built before the cause was
  checked. Asked again without a role, the document was in first place: the filter by role changed the result.
- Cause: approximate nearest-neighbour search (HNSW) in Qdrant. 38 of 56 demo cases found, 56 with exact search, 7 to 8 ms more.
- The benchmark of step 4 could not show it: it uses no role. Lesson: test the system as it is used, with roles.
- Weak point that remains: 9 of 9 silent answers on the test had the correct documents among the passages.
- The tester model is bad at writing questions without an answer (4 of 40 usable with the first instruction, 26 of 40 with the second);
  the check by two other models was necessary.

## Step 7: the gate measured chance wrongly (2026-12-20)

- Two runs of the same version at the same time are too similar (232 of 262 first replies the same); an hour later only 195 were.
  With the first measurement, "chance" was 1 broken answer, and v4 was blocked for 6, of which 5 came from its unchanged part.
- Main cause, found by the author: the servers (LiteLLM) keep embeddings and reranker scores and send them again for the same request.
  Tested with 12 questions, 4 requests each: with stored results nothing ever differs. With `cache: no-cache`, the reranker scores
  differ for 9 of 12 questions and the embeddings for 2 of 12. Stored results are now switched off everywhere.
- They keep results for about 10 minutes (still there after 590 s, gone after 620 s).
- Corrected before the new result was known, for all versions; the rule itself stays. Result: chance is 6 of 169,
  not 1. v4 (6 broken) passes, the other five stay blocked. Details: `docs/step7_release_gate.md`.
- Second exam (513 test questions, once): v1.1 passed. v4 was blocked, 1 invented answer against 0. It gives 29 more right answers, but
  also 15 more wrong ones; on validation it was only 1 more. The first exam was too optimistic about the version chosen on it.
- The invented answer is a borderline case: a partial answer that says what is missing. The rule was still not changed, as the result was known.
- Lesson: temperature 0 does not make a served model repeat itself. Measure chance at different times and without stored results.

## Step 5d: follow-up questions (2026-12-20)

- 11 of 14 test questions right in their chat, 4 of 14 when asked alone. Written by an AI, about the invented demo documents.
- Access rights also matter for the history of a chat: one shared history would carry a secret from one role to another. Each role has
  its own chat, and the service checks it. Four attempts to continue a chat of another role were refused.
- Weak points: a question that sounds complete is not rewritten, and once the meaning was turned around.
- A failure in use ("un im freitag?" stayed without its topic) led to a second instruction. Validation: 45 against 37 of 48 right. Test: 55
  against 62 of 66, because it also added the old topic to new questions. Not released. Lesson: a repair needs a test on questions that
  already worked, and validation alone would have let it through.

## Step 8: delivery

- Without internet, the saved answer came only after 122 seconds: 7 tries with growing pauses, made for long benchmark runs. With 2 tries
  for the web page: 2 seconds. Found only because the failure was really tested.
- The first automatic security check found 60 known holes, all in packages that the running app does not need (a plotting library's image
  package and the installer tools). Leaving them out was enough; no update was needed.
- The release gate does not run on GitHub yet: it is started manually. The pipeline tests the app with saved answers, not their quality.

## Step 9: monitoring

- "I don't know" is ambiguous: a role must not know it, no document says it, or the search missed it. The app cannot tell them apart, so a
  person decides. This also keeps the number of saved questions small.
- A monitoring page is itself a possible leak: it shows the questions of all roles. It needs its own access right, which the demo cannot give.
