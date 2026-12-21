# AGENTS.md

MittelRAG: a RAG assistant with access control for small and mid-sized companies. An end-to-end prototype (12/2026) with its evaluation and a release gate
that blocks worse versions. The owner must be able to **explain every part**, so simple and clear beats clever.

**Start here:** `PROGRESS.md`. Read it before working; after every step, update it and add a short log entry.
It also says, in simple words, what each step is and why we do it.
Keep the log short: move older log entries to `docs/log.md`. Questions and limitations: `RESEARCH.md`.

## Rules

- **Simple code.** One script per step (`scripts/0N_*.py`), plain functions, short comments; shared code in
  `src/mittelrag/`. No framework layers.
- **Step by step.** Finish, run and check one step with the owner before starting the next.
- **Major decisions first.** Database, models, frameworks, methods: show the options, the usual standard and a
  recommendation, and wait for the owner's choice. Before each step, explain why it is needed.
- **Short docs.** Tables and bullets. `README.md` links every doc; each step doc links the previous and next step.
- **Data.** Never edit `data/` by hand; `scripts/01_data.py` rebuilds it. Dataset versions are fixed in that script.
- **Tuning and test questions.** Prompts and settings are chosen on `tune` only; `test` is for the final comparison.
- **LLM calls.** Every model is listed in `endpoints.yaml`; keys only in `.env` (never committed). Use the two
  university endpoints; paid calls only with the owner's approval.
- **Prompts** are versioned files in `prompts/`; a changed prompt gets a new version once a run has used it.
- **Runs.** Raw outputs stay in `runs/` (git-ignored). Steps 2 and 3 also write a small `record.json` there (model, prompt,
  data version, date), benchmarks a file in `results/`; both are committed.
- **Numbers** in README and report come from `results/` through `scripts/make_report.py`, never typed by hand.
- **Honesty.** Report what failed too. Findings for the report are collected in `technical_report/notes.md`.
- **This repo is public.** No personal notes, no names of other people, no information that is not public, no keys.
- No git commits or pushes unless the owner asks. After a push, look at the checks on GitHub.
