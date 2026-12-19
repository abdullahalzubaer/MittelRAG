# PROGRESS

What is done, what is open, what needs a decision, and why each step exists. Questions: `RESEARCH.md`. Old log: `docs/log.md`.

## Steps

| Step | What | Status |
|---|---|---|
| 1 | Data and models | done |
| 2 | Connector | done |
| 3 | Policy tagging (RQ2) | done; labelling of all documents is running |
| 4 | RAG and web service: 4a search benchmark (RQ1), 4b first web page with a temporary model, 4c agentic search | done; the page uses the model of 5b and agentic search (5c) |
| 5 | Evaluation: 5a check of the LLM judge, 5b answer benchmark, choose the model (RQ1), 5c single or agentic (RQ1) | done: `qwen38-27b` and agentic search are used |
| 6 | Agentic testing: difficult questions (RQ3) | done: 166 questions; exact search repairs a search error |
| 7 | Model update and release gate (RQ3) | open |
| 8 | Docker, automatic tests, GitLab pipeline | open |
| 9 | Monitoring | ratings of answers are saved (thumbs up and down); the rest is open |
| 10 | Technical report | 4 pages, complete for steps 1 to 5; open parts are marked "not done yet" (none may be left in the end) |

## What each step is, and why we do it

**1. Data and models**
- *What:* three public document collections, each with 200 questions whose correct answers are known, and a connection
  to nine models: six that write answers, two embedding models for dense retrieval, one reranker.
- *Why:* without known answers we cannot measure whether the assistant is right.

**2. Connector**
- *What:* reads the files of a folder into the search index and, on each run, handles only new, changed and deleted
  files.
- *Why:* company documents change every day. The assistant must not answer from an old or deleted document.

**3. Policy tagging**
- *What:* a language model marks each document as public, internal, confidential or personal, or both of the last two.
  Four roles (employee, HR, management, managing director) only find what they may read.
- *Why:* one assistant for the whole company must not show salaries or customer data to everyone.

**4. RAG: single search and agentic search**
- *What:* the assistant finds passages and writes an answer with its source. Two versions: one search, or the model
  decides itself whether to search again.
- *Why:* this is the product itself. Searching again may help with difficult questions but takes longer.
- *Order:* first a benchmark decides how to search (4a). The web page starts with a temporary model (4b), and the
  benchmarks of step 5 decide which model and which version it uses in the end.

**5. Evaluation and LLM judge**
- *What:* measures how often the answers are correct. Two language models (the judges) mark the answers; no person marks
  them.
- *Can we trust the judges?* "Is it supported by the passages?" was compared with the marks of people in a public dataset
  (RAGTruth, 150 test answers). "Is it correct?" was compared with 40 marks by Claude Opus 5.5, **not by a person**.
- *Why:* nobody can read hundreds of answers after every change, but an automatic judge must first earn our trust.
- *Order:* check the judge (5a), compare the language models with the same passages (5b), then one search against
  several with the best model (5c). The winners go into the web service.

**6. Agentic testing**
- *What:* a language model writes difficult questions to find weak points, for example German questions about English
  documents.
- *Why:* ready-made questions do not cover everything that real users ask.
- *Found:* a real error in our search (the database skipped passages, now repaired), and once more that the model is too careful.

**7. Model update and release gate**
- *What:* compares a new model or prompt with the current one on the same questions, and blocks it if it is worse. The old
  version keeps running. Then we look for the cause by changing one part at a time, try a remedy, check it on separate
  questions, and a person approves the release. Questions that broke stay in the test set.
- *Why:* models are replaced often. An update can be better on average and still break answers that were right before.
- *To do, a real case:* `qwen38-27b` says "I don't know" too often. In 37 of 43 such cases on validation, the correct document
  was among the passages (step 5b). Write new instructions (`answer_v2`) that make it less careful, and let the gate decide
  whether this version is better: more right answers, but not more wrong or invented ones.

**8. Docker, automatic tests, GitLab pipeline**
- *What:* packs the system so that it runs anywhere, and checks every code change automatically: tests, security, speed,
  and what happens if a model is down.
- *Why:* mistakes should be found before users see them, not after.

**9. Monitoring**
- *What:* records failed searches, repeated questions and slow answers while the system is used. Such questions become new
  test questions for step 7.
- *Why:* tests cannot foresee everything; real use shows what to improve next.

**10. Technical report**
- *What:* a paper-style report with the method, results and limits. A script fills in all numbers from `results/`.
- *Why:* others can check what we did and how far the results can be trusted.

## Future work (only if time is left at the end)

- **Login with Keycloak, running locally in Docker**
  - *What:* people sign in, and the assistant reads their role from the login instead of from the menu on the page.
  - *Why:* today the role is only a claim: anyone can choose "managing director". That is fine for a demo on one laptop
    with invented documents, but not for real ones.

## Decisions waiting on you

- None.

## Log (latest; older entries in `docs/log.md`)

### 2026-12-19

- **Difficult questions (6)** — a language model wrote 181, Claude Opus 5.5 rejected 15; no person checked them. Test (93, run once): 76
  right, 3 wrong, 9 times "I don't know". No secret revealed, nothing invented, no hidden instruction followed. In all nine silent
  cases the correct documents had been found: the model is too careful (step 7).
- **Search error found and repaired (6)** — the database searched approximately and missed the right document in 18 of 56 demo cases,
  once a role was chosen. The exact search finds all and takes 7 to 8 ms more. Our first explanation (English question, German
  document) was wrong; searching with the translated question was tried and is not used. See `docs/step6_difficult.md`.
- **Judges chosen (5a)** — `gpt-oss-120b` is the main judge, Qwen3.6-35B with reasoning the second one. Test (150 RAGTruth
  answers marked by people, run once): 83 % agreement, similarity with a threshold 70 %. It finds 93 % of the unsupported
  answers but also objects to 27 % of the good ones. Two closed models as a reference (Claude Sonnet and Haiku 5.5) are not
  measurably better. See `docs/step5_judge.md`.
- **Is it correct? (5a)** — 40 answers marked by Claude Opus 5.5 instead of a person: both judges agree for 36, similarity for
  27. In the report and on the results page.
- **Corrected** — the docs said that the owner had checked 5 of the 50 document labels of step 3. No person has.
- **Answers for 5b** — six models answered the 180 validation questions with the same passages.
- **Rule for 5b, fixed before the first mark** — right +1, wrong −1, "I don't know" or uncertain 0; the highest mean on
  validation wins. A wrong answer is worse than none.
- **Model chosen (5b)** — `qwen38-27b` stays. On validation it is equal to the first one (Qwen3.6-35B), with the fewest wrong
  answers and no invented ones; but it says "I don't know" too often. Discussed first, because each judge alone puts another
  model first; no sign that a judge prefers its own model. The test runs with all six.
- **Report rewritten, then three questions instead of six** — RQ1 quality (search, model, searching again), RQ2 access, RQ3 updates
  (difficult questions, release gate). The judge is the measuring tool, so it moved to "How we measure". Reason: with six
  questions each got half a page and the main point was lost. The same numbers in `RESEARCH.md`.
- **Tests of 5b and 5c, run once** — `qwen38-27b`: 48 points of 100, measurably better than four models; `gpt-oss-120b` is ahead (53),
  not measurably. It invented no answer but stayed silent 70 times. Agentic search: +2.6 points (interval +0.7 to +5.0), 10 questions
  better, 2 worse. No choice was changed after the test.
- **Agentic search chosen (5c)** — on validation +4.4 points of 100 (interval +1.1 to +8.3) compared with one search; 6 of 180
  questions better, none worse. Now the standard on the page, which shows the additional searches. Checked with all four
  roles: no passage that a role may not read.
- **Add a document in the browser** — text, Markdown or PDF. The model suggests a label with its reasons, a person decides; until
  then the document is hidden from everyone. Then one can ask only about this document. Reason: 4 of 25 labels in our
  test were too strict, and a wrong label should not take effect unseen. Two invented files to try: `examples/`.
- **Connector labels new files itself** — new and changed files in the shared folder get their label in the same run, without a
  person. To do: one real run after the labelling of all documents has ended.
- **Rating of answers (step 9)** — thumbs up, or thumbs down with a reason. Only rated answers are written to a file, with
  question, answer, role, sources and model, without a name; it stays on this computer. Not saved: questions that nobody
  rated. Reason: we need the text to make a test question of it, but must not record what people ask.
- **Page explains itself** — every answer shows how many more searches in how many rounds were made, and a tab "How it works"
  describes the system; its numbers come from `results/`. The models in use are shown as well.
- **Cause of the slow answers found** — the embedding server allows only a certain number of requests; the judges of the
  benchmark used it up, so the page had to wait 31 seconds. Do not run a benchmark during a demo.
- **Web page as a chat** — input field at the bottom, sources as labels that open the passage, formatted answers. The four
  roles side by side, the translations and the results tab stay. Dark mode with a switch.
- **Search decided (4a)** — hybrid search: BM25 and dense retrieval (Qwen3-Embedding-4B) together, then the reranker. Decided on the 159
  validation questions, before the test questions were run: recall@10 93 %, BM25 alone 81 %, dense alone 83 %.
  The larger Octen-Embedding-8B is not measurably better (+0.2 points, 95 % interval −1.3 to +2.0) and is slower.
- **Search tested (4a)** — 371 test questions, run once: recall@10 90 %. Clearly better than BM25 (+14.8 points),
  and the reranker helps (+2.8). Not measurably better than dense alone (+1.7, interval −0.5 to +3.9): it wins on the
  company documents, not on the Wix help pages. The choice stays, see `docs/step4_search.md` (D4).
- **Step 3 built** — `scripts/03_policy_tagging.py`: fixed rules, then `qwen38-27b` on every passage, then a second look
  at the whole document. Final half: 21 of 25 documents correct, 0 leaks, 4 too strict, 25 of 25 hidden secrets found.
  Problems found and solved: allowing only one label caused a leak (D6); some answers never ended and blocked the run
  (now cut off); documents that are confidential and personal could be read by nobody, hence the managing director.

### 2026-12-16

- **Step 2 built** — `scripts/02_connector.py`: 17,407 documents, 84,483 passages. Add, change and delete checked
  among 5,000 files. Moved from SQLite to Qdrant, with BM25 and dense retrieval in one database.
  The embeddings were copied, not computed again. Error found: our own wording of the model's instruction cut the
  dense retrieval to about half for German (D8).
- **Step 1 built** — `scripts/01_data.py`: EnterpriseRAG-Bench (200 questions, 5,000 documents), WixQA (200, all
  articles), GermanRAG (200). Built twice with identical result. Problems found and solved: random documents make the
  search too easy (D2); GermanRAG's unanswerable questions are answered elsewhere in the dataset, and removing the
  correct passage alone was not enough, so two LLMs check each one (D4).
- **Models** — `endpoints.yaml` and `src/mittelrag/llm.py`; 9 models on NHR@FAU and InnKube answer a test request.
- **Kickoff** — one script and one doc per step; tune/test split, fixed versions (`requirements.lock`, dataset
  versions), a small record per run.
