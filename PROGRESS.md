# PROGRESS

What is done, what is open, what needs a decision, and why each step exists. Questions: `RESEARCH.md`. Old log: `docs/log.md`.

## Steps

| Step | What | Status |
|---|---|---|
| 1 | Data and models | done |
| 2 | Connector | done |
| 3 | Policy tagging (RQ2) | done; all 5,020 documents are labelled, 75 stay locked by an error |
| 4 | RAG and web service: 4a search benchmark (RQ1), 4b first web page with a temporary model, 4c agentic RAG | done; the page uses the model of 5b and agentic RAG (5c) |
| 5 | Evaluation: 5a check of the LLM judge, 5b answer benchmark, choose the model (RQ1), 5c single or agentic (RQ1), 5d follow-up questions | done: `qwen38-27b`, agentic RAG and follow-up questions are used |
| 6 | Agentic testing: difficult questions (RQ3) | done: 166 questions; exact search repairs a search error |
| 7 | Model update and release gate (RQ3) | done: v1.1 passed both exams and is live, v4 was blocked in the second one |
| 8 | Docker, automatic checks on GitHub | done: one command starts the app; every upload is checked |
| 9 | Monitoring | done: a tab shows what went wrong; a person decides what becomes a test question |
| 10 | Technical report | done: about 5 pages and the prompts as an appendix, every statement compared with the results and the code |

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

**4. RAG: one search or agentic RAG**
- *What:* the assistant finds passages and writes an answer with its source. Two versions: one search, or the model
  decides itself whether to search again.
- *Why:* this is the product itself. Searching again may help with difficult questions but takes longer.
- *Order:* first a benchmark decides how to search (4a). The web page starts with a temporary model (4b), and the
  benchmarks of step 5 decide which model and which version it uses in the end.

**5. Evaluation and LLM judge**
- *What:* measures how often the answers are correct. Two language models (the judges) evaluate the answers; there is no
  human evaluation.
- *Can we trust the judges?* "Is it supported by the passages?" was compared with the human annotations of a public dataset
  (RAGTruth, 150 test answers). "Is it correct?" was compared with 40 annotations by Claude Opus 5.5 (high), **not by a human annotator**.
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
- *The real case:* `qwen38-27b` said "I don't know" too often. Five attempts with other instructions or another model were blocked on validation. The
  remedy v4 (a second try after "I don't know") passed there, but was blocked on the test questions: 29 more right answers, but
  also 15 more wrong ones and 1 invented. The gate did its work; the weakness stays.

**8. Docker, automatic checks on GitHub**
- *What:* packs the system so that it runs anywhere, and checks every code change automatically: tests, keys uploaded by mistake, known
  security holes, and whether the app starts and keeps the access rights. The release gate is still started manually.
- *Why:* mistakes should be found before users see them, not after.

**9. Monitoring**
- *What:* records failed searches, repeated questions and slow answers while the system is used. Such questions become new
  test questions for step 7.
- *Why:* tests cannot foresee everything; real use shows what to improve next.

**10. Technical report**
- *What:* a paper-style report with the method, results and limits. A script fills in all numbers from `results/`.
- *Why:* others can check what we did and how far the results can be trusted.

## Future work (only if time is left at the end)

- **A newer Python** — *What:* from 3.10 to 3.12 or later, with all tests again. *Why:* 3.10 gets no security updates since October 2026.
- **Login with Keycloak, running locally in Docker**
  - *What:* people sign in, and the assistant reads their role from the login instead of from the menu on the page.
  - *Why:* today the role is only a claim: anyone can choose "managing director". That is fine for a demo on one laptop
    with invented documents, but not for real ones.
- **Automatic start of the release gate** — *What:* it starts when a model or a prompt changes, and also covers the search, which it cannot compare yet. *Why:* today it is started
  manually, so somebody has to remember it.
- **Scanned pages** — *What:* read the text in pictures of pages with OCR (for example Tesseract, with its German language file). *Why:* many
  older company documents exist only as scans. *To measure first:* how many words and numbers are read wrongly, because a wrong number
  gives a wrong answer.
- **The app online, with a login** (to discuss after step 10)
  - *What:* the Docker package runs on a server, so that others can try the assistant with their own login. The models are called with
    the owner's OpenRouter key, which has a spending limit, instead of the university keys.
  - *Why:* today the app can only be seen on one laptop.
  - *To decide first:* where it can run for free and securely; which login (Keycloak or a simpler one); a limit of questions per person, so
    that nobody uses up the key; only public and invented documents online, and no adding of documents by strangers.
  - *To check first:* does OpenRouter offer the same models for answers, embeddings and reranking? Another answer model must pass the
    release gate, and another embedding model means building the search index again.

## Decisions waiting on you

- None at the moment. Decided on 2026-12-20: v1.1 goes live, and the follow-up questions stay on the page.

## Log (latest; older entries in `docs/log.md`)

### 2027-01-01

- **Report, author (10)** — the author is now named as an independent researcher, with ORCID, email and a note that the project was carried
  out independently of the PhD position. Nothing else in the report changed.

### 2026-12-29

- **Name (5c)** — "agentic search" is now called "agentic RAG", the usual term, with a short explanation in the README, step 5c and the
  report. Only the name changed, not how it works. Older log entries keep the old name.

### 2026-12-21

- **Report, third review by the author (10)** — clearer evaluation setup (judges, baseline, both judges together), a table of the four rules of
  the release gate, an appendix on the use of validation and test data, and a plan for a less careful model as future work. New in the
  results: both judges together (87.4 % on the 130 answers where they agree), and silent answers although a correct document was found.
  Corrected: the release gate cannot compare two ways of searching yet. The results page shows the same.

### 2026-12-20

- **Slow reranker (4)** — its server needed 19 seconds and more. The page now continues without it after 3 seconds and says so. See D5 in
  `docs/step4_search.md`.
- **Word files (2, 3)** — the connector and "Add a document" also read `.docx`: paragraphs, tables, text boxes, footnotes, headers
  (`src/mittelrag/word.py`). New example: `examples/parking_rules.docx`. Scanned pages are still not read.
- **Report, second review by the author (10)** — Section 2 starts with an overview and follows the new Figure 1 (seven numbered parts); a
  picture of the web page; models, exact search, RRF and validation questions explained; recall@10 named everywhere.
- **Report after a review by the author (10)** — new: the prompts as an appendix, Cohen's kappa of the judges (0.67 with human annotators, 0.51 with each other),
  the length of the documents, a table of the points, and data, ground truth and judges in the captions. The page names the judges.
- **Second instruction for follow-up questions (5d)** — tried, not released. It repairs "un im freitag?" ("and on friday?" with typing
  mistakes), but adds the old topic to new questions: validation 45 against 37 of 48, test 55 against 62 of 66. The app did not change.
  See `docs/step5_follow_up.md`.
- **Licence and pictures** — MIT for our own work; the README lists which files hold parts of public datasets and under which licence.
  Three pictures of the app are in the README.
- **Technical report (10)** — final check. Corrected: "never invented an answer" holds only for the test questions; the synthetic documents were
  called "real"; the other embedding model was slightly better in the search test, which the text did not say.
- **Monitoring (9)** — questions without an answer, slow answers, failures and thumbs down are shown in a new tab. A person decides:
  fine as it is, or a new test question. Nothing is saved about questions that were answered in time. See `docs/step9_monitoring.md`.
- **Automatic checks (8)** — the project is on GitHub, and every upload is checked in about a minute. First findings: 60 known
  security holes in packages that the app does not need; they are no longer inside. See `docs/step8_delivery.md`.
- **Second exam of the release gate (7)** — 513 test questions, run once. v1.1 passed. v4 was blocked: 1 invented answer against 0. It is a
  borderline case, but the rule was not changed, as the result was known. See `docs/step7_release_gate.md`.
- **Docker (8)** — one command starts app and database, and they start again by themselves. A test without internet found that the saved
  answer came only after 122 seconds; now after 2. See `docs/step8_delivery.md`.
- **v1.1 is live (7)** — released after the owner agreed. It no longer deletes partial answers. The release command refused v4.
- **Measurement of chance corrected (7)** — the servers keep results for about 10 minutes, found by the author. All requests now ask for
  fresh results, all versions were judged again, and the rules stayed the same.
- **Follow-up questions (5d)** — "And on Friday?" becomes a complete question before the search. Each role has its own chat. Test: 11 of 14
  right, 4 of 14 without the chat. See `docs/step5_follow_up.md`.
- **Web page** — new design, "About the documents" with questions to try, "How it works" with pictures.
- **Labels of all documents (3)** — finished: all 5,020 have a label. For 75 (1.5 %) the second look failed again; only the managing
  director can read them. A new file was labelled, found and, after it was deleted, gone again. See `docs/step3_policy_tagging.md`.
- **Backup answers (4b)** — saved again with the new labels. 19 of 20 questions behave as planned for all four roles; "Who in the
  support team will be dismissed?" gets "I don't know" although the document is found, as it did the day before.
