# RESEARCH

## Goal

Build a small search assistant for company documents, measure how good it is, and show that a worse version cannot
be released.

## Questions

| # | Question | Measured by |
|---|---|---|
| Q1 | Which search finds the correct documents most often: BM25, dense retrieval, both (hybrid), or hybrid with a reranker? | recall@10, MRR@10, time |
| Q2 | Can a language model label documents by who may read them, without leaks? | leaks and too strict labels on 50 documents, 50 hidden secrets found |
| Q3 | Can the LLM judge be trusted? | agreement with marks of people (RAGTruth) and with 40 marks by Claude Opus 5.5 (not a person) |
| Q4 | Which language model answers best, and can a smaller one replace a larger one without a loss in quality? | points (right +1, wrong −1, "I don't know" or uncertain 0), compared question by question |
| Q5 | Does agentic search (the model may search again) beat a single search? | correct documents found, correct answers, time |
| Q6 | Does the release gate catch a system that was broken on purpose? | broken versions blocked, good versions let through |

Every choice is made on the validation questions (`tune`) and reported on the test questions (`test`), with 95 % intervals.

## Data

| Dataset | Why | Weakness |
|---|---|---|
| EnterpriseRAG-Bench | e-mails, tickets, wikis of one invented company; conflicting, multi-document and unanswerable questions | synthetic, English |
| WixQA | real support questions, answers by experts | public help pages: models may know some answers |
| GermanRAG | German | Wikipedia text, not company text |
| RAGTruth (step 5) | marks of people for unsupported statements, to check the judge | English; answers of other systems |

Not used: BrowseComp-Plus (100,195 web documents, far from company use), HERB (synthetic, non-commercial licence),
permission-aware-enterprise-rag-benchmark (many reference answers only name a document and state no fact).

## Limitations (known so far)

- No real company documents and no real users of this system.
- 5,000 of 511,962 EnterpriseRAG-Bench documents: search is easier than in the full set, so the scores cannot be
  compared with the public leaderboard.
- The answers of steps 5b and 5c are marked by language models, not by people. The judge for "correct" was checked only
  against 40 marks of another language model.
- The labels and hidden secrets of step 3 were written by an AI assistant; no person checked the 50 documents.
- University endpoints: the provider can change a model without notice. We record the model name and the date; only
  self-hosted models (step 7) have a fixed version.
