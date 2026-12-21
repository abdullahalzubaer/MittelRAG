# RESEARCH

## Goal

Build an end-to-end search assistant for company documents, measure how good it is, and show that a worse version cannot
be released.

## Questions

| # | Question | Steps | Measured by |
|---|---|---|---|
| RQ1 Quality | How should an assistant search and answer so that its answers are correct? | 4a search, 5b language model, 5c agentic search, 5d follow-up questions | recall@10, MRR@10; points (right +1, wrong −1, "I don't know" or uncertain 0), compared question by question; time |
| RQ2 Access | Can a language model label documents by who may read them, without leaks? | 3 labels | leaks and too strict labels on 50 documents, 50 hidden secrets found |
| RQ3 Updates | Can automatic tests find weak points and stop a worse version before users see it? | 6 difficult questions, 7 release gate | weak points found and repaired; worse versions blocked, good versions let through |

The LLM judge (5a) is not a question of its own but the measuring tool for RQ1 and RQ3. It is checked first: agreement with human
annotations (RAGTruth) and with 40 annotations by Claude Opus 5.5 (high) (not a human annotator).

Every choice is made on the validation questions (`tune`) and reported on the test questions (`test`), with 95 % intervals.

## Data

| Dataset | Why | Weakness |
|---|---|---|
| EnterpriseRAG-Bench | e-mails, tickets, wikis of one invented company; conflicting, multi-document and unanswerable questions | synthetic, English |
| WixQA | real support questions, answers by experts | public help pages: models may know some answers |
| GermanRAG | German | Wikipedia text, not company text |
| RAGTruth (step 5) | human annotations of unsupported statements, to check the judge | English; answers of other systems |

Not used: BrowseComp-Plus (100,195 web documents, far from company use), HERB (synthetic, non-commercial licence),
permission-aware-enterprise-rag-benchmark (many reference answers only name a document and state no fact).

## Limitations (known so far)

- No real company documents and no real users of this system.
- 5,000 of 511,962 EnterpriseRAG-Bench documents: search is easier than in the full set, so the scores cannot be
  compared with the public leaderboard.
- The answers of steps 5b and 5c are evaluated by language models, without human evaluation. The judge for "correct" was checked only
  against 40 annotations by another language model.
- Follow-up questions (5d) were tested with only 24 questions about short invented documents.
- The 513 test questions of the release gate have now been seen: another remedy needs new ones.
- The labels and hidden secrets of step 3 were written by an AI assistant, without human verification of the 50 documents.
- University endpoints: the provider can change a model without notice. We record the model name and the date; only
  self-hosted models (step 7) have a fixed version.
