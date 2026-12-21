← [Step 7: release gate](step7_release_gate.md) · [README](../README.md) · [Step 9: monitoring](step9_monitoring.md) →

# Step 8: delivery

**Status:** done (2026-12-20). The app runs in Docker, and GitHub checks every upload automatically.

**Why:** until now, the app ran only while somebody had started it by hand on this laptop. With Docker, one command starts everything, on
every computer that has Docker, and it starts again by itself after a crash or a restart of the computer.

```bash
docker compose up -d --build     # start, or update after a change; then open http://localhost:8000
docker compose ps                # is it running? "healthy" = it answers and reaches the database
docker compose logs app          # what went wrong?
docker compose down              # stop; the data stays
```

## What is where

| Part | Where | Why |
|---|---|---|
| Web service, instructions, results | in the package (265 MB) | one package = one fixed version |
| Database | its own package, Qdrant | unchanged since step 2 |
| Company documents, ratings, reasons for labels | folders on this computer | they survive an update and are never in the package |
| Keys | `.env`, given at the start | a package can be copied, so it must not hold keys |
| Language models | university servers | far too large for a laptop |

## Design decisions

**D1. Nothing gets into the package unless it is listed** (`.dockerignore`). So a key or a document cannot end up there by accident. Checked:
the finished package holds no key and no `.env`. The paid key is not even given to the service.

**D2. As few rights as possible.** No root rights, the program cannot change its own files, and the page is only reachable from this
computer, because the demo has no login.

**D3. A new version of the assistant needs a new package** (`docker compose up -d --build`), after the release gate (step 7). So what runs
is always what was packed.

**D4. Give up quickly when a person is waiting.** See the first row of the table below. Long benchmark runs still wait longer.

## What happens if something fails? (tested 2026-12-20)

| Test | Result |
|---|---|
| No internet, so no models | **first try: the saved answer came after 122 seconds.** The app tried 7 times with growing pauses. Now 2 tries: 2 seconds |
| No internet, a question without a saved answer | a message after 2 seconds: no answer possible right now |
| No internet, a role without the right | still no answer: the saved answers are stored per role |
| Database stopped | saved answer at once; after the database is started again, the app works without a restart |
| The program ends unexpectedly | running again after about 2 seconds |

One try per test. A model server that is reachable but very slow was not tested.

## The pipeline: automatic checks after every upload

**What:** GitHub (GitHub Actions, [`checks.yml`](../.github/workflows/checks.yml)) takes a fresh computer and runs three jobs at the same
time, about one minute in total. **Why:** mistakes are found before they reach the app, and it shows that the project does not only work on
one laptop. It also runs every Monday, because new security holes become known without any change of our code.

| Job | Checks | Finds, for example |
|---|---|---|
| Tests, style, report numbers | `pytest`, `ruff`; writes the report numbers again from `results/` and compares | a broken function; a number changed by hand |
| No keys in any commit | `gitleaks` reads all commits | a key uploaded by mistake, also if it was deleted later |
| App starts, known security holes | builds and starts the package, asks one question in all four roles, compares the packages inside with a public list of known holes (`pip-audit`) | an employee sees a salary; an outdated package |

**What it found on the first day**

| Finding | What we did |
|---|---|
| 42 known security holes in `pillow` (images), which only the plots need; 18 in the installer tools | both are no longer in the package: 60 known holes before, 0 now |
| A possible key in the texts of step 3 | an invented example; written down as an exception in `.gitleaksignore` |

**Does the check really notice a mistake?** We put the salary into the saved answer of the employee on purpose: the check failed, as it must.

**What it does not do**
- **The release gate (step 7) is still started manually.** It is needed only when the model or the prompt changes. It cannot compare two
  ways of searching yet. Future work: it starts automatically, and also covers the search.
- The check of the app runs without models and documents, so it uses the saved answers. It tests the app, not how good the answers are.
- 10 of the 144 tests need the datasets and are skipped there; they run on the laptop.
- `pillow` is still installed on the laptop for the plots. The new version needs Python 3.11 or later, and this project uses 3.10, which no
  longer gets security updates since October 2026. **Moving to a newer Python is open.**
- The operating system inside the package is not checked.

**The same checks by hand**

```bash
.venv/bin/ruff check . && .venv/bin/python -m pytest
python3 scripts/08_check_app.py      # asks the running app; with models it gets new answers
```
