← [Step 7: release gate](step7_release_gate.md) · [README](../README.md) · Step 9: monitoring (next) →

# Step 8: delivery

**Status:** Docker is done and tested. The automatic pipeline (GitLab) is open.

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
| Web service, instructions, results | in the package (286 MB) | one package = one fixed version |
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
