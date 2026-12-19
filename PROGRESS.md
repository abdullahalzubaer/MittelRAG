# PROGRESS

What is done, what is open, what needs a decision, and why each step exists. Questions: `RESEARCH.md`. Old log: `docs/log.md`.

## Steps

| Step | What | Status |
|---|---|---|
| 1 | Data and models | done |
| 2 | Connector | done |
| 3 | Policy tagging | done; labelling of all documents is running |
| 4 | RAG: single search and agentic search | open |
| 5 | Evaluation and LLM judge (Q1, Q2) | open |
| 6 | Agentic testing | open |
| 7 | Model update and release gate (Q3, Q4) | open |
| 8 | Docker, automatic tests, GitLab pipeline | open |
| 9 | Monitoring | open |
| 10 | Technical report | open, grows with every step |

## What each step is, and why we do it

**1. Data and models**
- *What:* three public document collections, each with 200 questions whose correct answers are known, and a connection
  to nine language models.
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

**5. Evaluation and LLM judge**
- *What:* measures how often the answers are correct. A language model marks the answers, and we compare its marks with
  human ones.
- *Why:* nobody can read hundreds of answers after every change, but an automatic judge must first earn our trust.

**6. Agentic testing**
- *What:* a language model writes difficult questions to find weak points, for example German questions about English
  documents.
- *Why:* ready-made questions do not cover everything that real users ask.

**7. Model update and release gate**
- *What:* compares a new model or prompt with the current one on the same questions, and blocks it if it is worse.
- *Why:* models are replaced often. An update can be better on average and still break answers that were right before.

**8. Docker, automatic tests, GitLab pipeline**
- *What:* packs the system so that it runs anywhere, and checks every code change automatically: tests, security, speed,
  and what happens if a model is down.
- *Why:* mistakes should be found before users see them, not after.

**9. Monitoring**
- *What:* records failed searches, repeated questions and slow answers while the system is used.
- *Why:* tests cannot foresee everything; real use shows what to improve next.

**10. Technical report**
- *What:* a paper-style report with the method, results and limits.
- *Why:* others can check what we did and how far the results can be trusted.

## Decisions waiting on you

- Step 4: compare the two embedding models (Qwen3-Embedding-4B is used until then).

## Log (latest; older entries in `docs/log.md`)

### 2026-12-19

- **Step 3 built** — `scripts/03_policy_tagging.py`: fixed rules, then `qwen38-27b` on every passage, then a second look
  at the whole document. Final half: 21 of 25 documents correct, 0 leaks, 4 too strict, 25 of 25 hidden secrets found.
  Problems found and solved: allowing only one label caused a leak (D6); some answers never ended and blocked the run
  (now cut off); documents that are confidential and personal could be read by nobody, hence the managing director.

### 2026-12-16

- **Step 2 built** — `scripts/02_connector.py`: 17,407 documents, 84,483 passages. Add, change and delete checked
  among 5,000 files. Moved from SQLite to Qdrant, with keyword search (BM25) and search by meaning in one database.
  The embeddings were copied, not computed again. Error found: our own wording of the model's instruction cut the
  search by meaning to about half for German (D8).
- **Step 1 built** — `scripts/01_data.py`: EnterpriseRAG-Bench (200 questions, 5,000 documents), WixQA (200, all
  articles), GermanRAG (200). Built twice with identical result. Problems found and solved: random documents make the
  search too easy (D2); GermanRAG's unanswerable questions are answered elsewhere in the dataset, and removing the
  correct passage alone was not enough, so two LLMs check each one (D4).
- **Models** — `endpoints.yaml` and `src/mittelrag/llm.py`; 9 models on NHR@FAU and InnKube answer a test request.
- **Kickoff** — one script and one doc per step; tune/test split, fixed versions (`requirements.lock`, dataset
  versions), a small record per run.
