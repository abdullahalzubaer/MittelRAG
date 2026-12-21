← [Step 5c: agentic search](step5_agentic.md) · [README](../README.md) · [Step 6: difficult questions](step6_difficult.md) →

# Step 5d: follow-up questions

**Status:** done; used by the web page.

**Why:** people ask "When is the canteen open?" and then "And on Friday?". The search sees only the last question, and "And on Friday?"
finds nothing useful.

## How it works

```
"And on Friday?" + earlier questions and answers of this chat ─► the model writes a complete question ─► search, rights, answer as always
                                                                 "When is the canteen open on Friday?"
```

- The page shows the complete question above the answer ("Understood as: …"), so a misunderstanding can be seen.
- The model sees the last 3 questions and answers of the chat. It only rewrites the question; the answer still comes from passages that
  were searched again with the role filter.
- A first question is not changed and no model is asked to rewrite it. So all other benchmarks stay valid.

**Access rights.** HR may hear a salary, an employee may not. If both shared one chat, the salary could slip into the employee's question.
So every role has its own chat, also when all four roles are asked at once. The service checks this, not only the page: it refuses to continue the
chat of another role. Chats are kept only in memory and are gone after a restart.

## Result

Follow-up questions about the invented demo documents, asked in their chat and alone. Claude Opus 5.5 (high) wrote the questions and the
expected facts before the first run; simple patterns check the answers, without a model and without human evaluation.

| Questions | Right in the chat | Right when asked alone | Right document found, in the chat | Alone |
|---|---|---|---|---|
| Validation (10) | 10 | 5 | 9 of 9 | 5 of 9 |
| Test (14, run once) | 11 | 4 | 11 of 12 | 5 of 12 |

- **No leak:** the chats of four roles were continued by another role. The service refused all four, and the same words in a new chat showed
  nothing that this role may not know.
- The instruction was not changed after validation.

Data: `results/step5d_follow_up_tune.json`, `results/step5d_follow_up_test.json`.

## A second instruction: tried, not released

While using the app, the author asked "Wann hat die Kantine geöffnet?" (When is the canteen open?) and then "un im freitag?" ("and on
friday?" with typing mistakes). The model only corrected the typing to "Und am Freitag?" and left out the canteen, so nothing was found.

`follow_up_v2` says that a question without a topic must get the topic of the chat. Claude Opus 5.5 (high) wrote it, and 38 new questions before
its first run: short ones, typing mistakes, a change of language, and new topics. Each new question was asked three times.

| Questions | `follow_up_v1` (in use) | `follow_up_v2` |
|---|---|---|
| Validation, new (16 × 3) | 37 of 48 | 45 of 48 |
| Test, new (22 × 3, run once) | 62 of 66 | 55 of 66 |
| The earlier questions (10 + 14) | 21 of 24 | 21 of 24 |

- **Decision: v1 stays.** v2 repairs the failure above, but it also adds the old topic to a new one: after a question about the warehouse
  software, "when is the open day" became "When is the open day for the new warehouse software?", and nothing was found.
- No answer showed something that the role may not know.
- A small test: the difference comes mainly from 2 of the 22 questions.

Data: `results/step5d_short_*.json`, `results/step5d_follow_up_*_follow_up_v*.json`.

## Weaknesses

Three of the 14 test questions failed, each for another reason:

- **W1. The question sounds complete.** After Greta Sommerfeld's address: "Who should we call in an emergency?" stayed unchanged and was
  answered with the emergency numbers of the IT department.
- **W2. The meaning was turned around.** "Bis wann muss ich das machen?" (By when do I have to do that?) after a question about travel costs
  became "By when must I *get* my travel costs back?", not "hand in the receipts".
- **W3. The model is too careful:** the right document was found, and it still said "I don't know". This is the known weakness of
  [step 7](step7_release_gate.md), not one of follow-up questions.
- **W4. A small test** with short invented documents, written by the same AI that wrote the code.
- **W5. One more request to the model** for every follow-up question, about 1 second.
- **W6. Short questions with typing mistakes** can stay without their topic, see above. The page shows it ("Understood as"), and the
  complete question helps.

Scripts: [`05d_follow_up.py`](../scripts/05d_follow_up.py), [`chat.py`](../src/mittelrag/chat.py)
