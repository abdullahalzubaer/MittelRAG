[PROGRESS](../PROGRESS.md)

# Log

Older entries moved here from `PROGRESS.md`, newest first.

### 2026-12-19

- **Difficult questions (6)** — a language model wrote 181, Claude Opus 5.5 (high) rejected 15; no human verification. Test (93, run once): 76
  right, 3 wrong, 9 times "I don't know". No secret revealed, nothing invented, no hidden instruction followed. In all nine silent
  cases the correct documents had been found: the model is too careful (step 7).
- **Search error found and repaired (6)** — the database searched approximately and missed the right document in 18 of 56 demo cases,
  once a role was chosen. The exact search finds all and takes 7 to 8 ms more. Our first explanation (English question, German
  document) was wrong; searching with the translated question was tried and is not used. See `docs/step6_difficult.md`.
- **Judges chosen (5a)** — `gpt-oss-120b` is the main judge, Qwen3.6-35B with reasoning the second one. Test (150 RAGTruth
  answers with human annotations, run once): 83 % agreement, similarity with a threshold 70 %. It finds 93 % of the unsupported
  answers but also objects to 27 % of the good ones. Two closed models as a reference (Claude Sonnet and Haiku 5.5) are not
  measurably better. See `docs/step5_judge.md`.
- **Is it correct? (5a)** — 40 answers annotated by Claude Opus 5.5 (high) instead of a human annotator: both judges agree for 36, similarity for
  27. In the report and on the results page.
- **Corrected** — the docs said that the owner had checked 5 of the 50 document labels of step 3. There was no human verification.
- **Answers for 5b** — six models answered the 180 validation questions with the same passages.
- **Rule for 5b, fixed before the first evaluation** — right +1, wrong −1, "I don't know" or uncertain 0; the highest mean on
  validation wins. A wrong answer is worse than none.
- **Model chosen (5b)** — `qwen38-27b` stays. On validation it is equal to the first one (Qwen3.6-35B), with the fewest wrong
  answers and no invented ones; but it says "I don't know" too often. Discussed first, because each judge alone puts another
  model first; no sign that a judge prefers its own model. The test runs with all six.
- **Report rewritten, then three questions instead of six** — RQ1 quality (search, model, searching again), RQ2 access, RQ3 updates
  (difficult questions, release gate). The judge is the measuring tool, so it moved to the section about the evaluation setup. Reason: with six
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
  person. The real run was done on 2026-12-20 (see step 3).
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
