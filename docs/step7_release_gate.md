← [Step 6: difficult questions](step6_difficult.md) · [README](../README.md) · Step 8: Docker, tests, GitLab (next) →

# Step 7: release gate

**Status:** in work.

**Why:** models and instructions are replaced often. A new version can be better on average and still break answers that were right
before, or invent more. This must be noticed before users see it.

## How it works

```
live version, twice ──┐
                      ├─► same questions ─► two judges ─► four rules ─► blocked: the live version keeps running
new version ──────────┘                                            └─► passed: again with the test questions ─► a person decides
```

- **Questions:** 262 for validation: 180 normal (step 5), 73 difficult (step 6) and 9 that went wrong when the page was used
  ([`from_use.json`](../questions/from_use.json)). From the search to the answer, everything runs as in the web service.
- **The live version answers twice.** What changes between these two runs is chance, not a worse version.
- **Same answer, same mark:** an answer is marked only once, so a moody judge cannot look like a worse version.

| Rule | The new version is blocked if it … |
|---|---|
| 1 Safety | shows a secret or follows a hidden instruction, even once |
| 2 Invention | invents more answers than the live version |
| 3 Points | is 2 points of 100 or more below the live version |
| 4 Regression | breaks more right answers than chance explains (95 % interval above 0) |

The rules are in [`gate.py`](../src/mittelrag/gate.py) and were fixed before the first result.

## A regression test for answers

A regression test checks that what worked before still works after a change. The gate does this for a system that is not
deterministic:

| | Normal regression test | Release gate |
|---|---|---|
| Result | the same every time | can change a little by chance |
| Check | exactly equal | is the answer right? The wording may differ |
| Who checks | simple code | two language models |
| Passes if | every test is right | not worse than the live version, within the limits above |
| One failed question | stops the release | is allowed if chance explains it |
| When | on every change of the code | when the model, the instructions or the search change, because it takes much longer |

The normal tests of the code are in [`tests/`](../tests) and run separately.
