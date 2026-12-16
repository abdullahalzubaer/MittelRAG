# AGENTS.md

MittelRAG: a small prototype (12/2026) of a search assistant for company documents, its evaluation, and a release gate
that blocks worse versions. The owner must be able to **explain every part**, so simple and clear beats clever.

**Start here:** `PROGRESS.md`. Read it before working; after every step, update it and add a short log entry.
Keep it to one screen: move older log entries to `docs/log.md`. Questions and limitations: `RESEARCH.md`.

## Rules

- **Simple code.** One script per step (`scripts/0N_*.py`), plain functions, short comments; shared code in
  `src/mittelrag/`. No framework layers.
- **Step by step.** Finish, run and check one step with the owner before starting the next.
- **Short docs.** Tables and bullets. `README.md` links every doc; each step doc links the previous and next step.
- **Data.** Never edit `data/` by hand; `scripts/01_data.py` rebuilds it. Dataset versions are fixed in that script.
- **Tuning and test questions.** Prompts and settings are chosen on `tune` only; `test` is for the final comparison.
- **LLM calls.** Every model is listed in `endpoints.yaml`; keys only in `.env` (never committed). Use the two
  university endpoints; paid calls only with the owner's approval.
- **Prompts** are versioned files in `prompts/`; a changed prompt gets a new version once a run has used it.
- **Runs.** Raw outputs stay in `runs/` (git-ignored); each run also writes a small `record.json` (model, prompt,
  data version, date), which is committed.
- **Numbers** in README and report come from `results/` through `scripts/make_report.py`, never typed by hand.
- **Honesty.** Report what failed too.
- **This repo will be public.** No personal notes, no names of other people, no information that is not public, no keys.
- No git commits or pushes unless the owner asks.
