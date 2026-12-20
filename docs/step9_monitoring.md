← [Step 8: delivery](step8_delivery.md) · [README](../README.md) · Step 10: [technical report](../technical_report/technical_report.pdf) →

# Step 9: monitoring

**Status:** done (2026-12-20). The page has a tab "Monitoring".

**Why:** tests only find what we thought of. Real use shows the rest: questions without an answer, slow answers, failures and bad ratings.

## How it works

```
something goes wrong ─► saved without a name ─► a person decides ─┬─► "Fine as it is"
                                                                  └─► "Make it a test question", with the right answer ─► release gate
```

| What is noticed | When | Why |
|---|---|---|
| no answer | the assistant says "I don't know" | is a document missing, or did the search miss it? |
| slow | 20 seconds or longer | 95 % of the test questions in step 5c took less than 17.4 seconds |
| not reachable | the models or the database do not reply | the user saw a saved answer or a message |
| thumbs down | a user rates the answer | the only sign that an answer was wrong |

The same question counts as one, also if it is written a little differently. The most frequent problems come first.

## Design decisions

**D1. Save as little as possible.** Of a problem: time, question, role and reason. No name, no answer, no passages. Deleted after 30 days.
A question that was answered in time is only counted. Exception: whoever rates an answer also saves the answer; the page says so.

**D2. A person decides.** "I don't know" is often right: an employee must not learn a salary. The app cannot tell this from a missing document.

**D3. A decision holds for the role.** "Fine as it is" for an employee does not hide the same question of HR.

**D4. A saved question never changes the release gate by itself.** The new questions are added to
[`from_use.json`](../questions/from_use.json) by hand before the next run, so that all versions answer the same questions.

**D5. Monitoring never costs an answer.** If nothing can be saved, the user still gets the answer. Automatic checks are not counted.

## Limits

- **Everybody can open the tab, because the demo has no login.** It shows questions of all roles, and a question alone can give something
  away ("Why will … be dismissed?"). In a company, only the person who runs the assistant may open it.
- A wrong answer is only noticed if somebody rates it.
- Nobody is called if something fails; a person has to look.
- Tested with a few questions of our own, not with real users.

Code: [`monitoring.py`](../src/mittelrag/monitoring.py), tests: [`test_monitoring.py`](../tests/test_monitoring.py).
