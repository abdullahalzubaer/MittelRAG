# Notes for the report

Findings to include, collected step by step.

## 1. A small change in wording broke the search without any error (step 2)

The embedding model expects a short instruction in front of each question. We first wrote it in our own words. Nothing
failed, but the search by meaning found far fewer correct documents.

| Dataset | Documents | Passages | Questions | Keyword search | Own words | No instruction | From the documentation |
|---|---|---|---|---|---|---|---|
| enterprise | 5,000 | 48,752 | 54 | 84 % | 43 % | 74 % | 75 % |
| wix | 6,221 | 23,631 | 60 | 70 % | 68 % | 79 % | 83 % |
| german | 6,186 | 12,100 | 45 | 93 % | 51 % | 98 % | 98 % |

- Measure: recall@10, the share of the correct documents among the first 10 documents found, as an average over the
  questions. Tune questions with an answer only. Source: `results/step2_instruction.json`, from
  `scripts/02c_instruction.py`.
- Our own wording was worse than no instruction at all.
- How it was noticed: on German, the search by meaning was far below the keyword search, which needs no instruction.
- Lesson: compare every change with a simple method on questions with known answers. This is the reason for the release
  gate (Q4); this wording can be one of the versions broken "on purpose" there.
- Limits: one embedding model, few questions; repeated runs differ by about one question.
