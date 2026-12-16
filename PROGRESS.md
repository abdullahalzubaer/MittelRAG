# PROGRESS

One screen: what is done, what is open, what needs a decision. Questions: `RESEARCH.md`. Old log: `docs/log.md`.

## Steps

| Step | What | Status |
|---|---|---|
| 1 | Data and models | done |
| 2 | Connector: new, changed and deleted files | in progress |
| 3 | Policy tagging: public, internal, confidential, personal | open |
| 4 | RAG: single search and agentic search | open |
| 5 | Evaluation and LLM judge (Q1, Q2) | open |
| 6 | Agentic testing: an LLM writes difficult questions | open |
| 7 | Model update: comparison and release gate (Q3, Q4) | open |
| 8 | Docker, end-to-end tests, GitLab pipeline | open |
| 9 | Monitoring | open |
| 10 | Technical report | open, grows with every step |

## Decisions waiting on you

- None.

## Log (latest; older entries in `docs/log.md`)

### 2026-12-16

- **Step 1 built** — `scripts/01_data.py`: EnterpriseRAG-Bench (200 questions, 5,000 documents), WixQA (200, all
  articles), GermanRAG (200). Built twice with identical result. Problems found and solved: random documents make the
  search too easy (D2); GermanRAG's unanswerable questions are answered elsewhere in the dataset, and removing the
  correct passage alone was not enough, so two LLMs check each one (D4).
- **Models** — `endpoints.yaml` and `src/mittelrag/llm.py`; 9 models on NHR@FAU and InnKube answer a test request.
- **Kickoff** — one script and one doc per step; tune/test split, fixed versions (`requirements.lock`, dataset
  versions), a small record per run.
