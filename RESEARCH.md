# RESEARCH

## Goal

Build a small search assistant for company documents, measure how good it is, and show that a worse version cannot
be released.

## Questions

| # | Question | Measured by |
|---|---|---|
| Q1 | Does agentic search (the model may search again) beat a single search? | correct documents found, correct answers, time |
| Q2 | Can the LLM judge be trusted? | agreement with expert labels (RAGTruth) and with 40 marks by Claude Opus 5.5 (not a person) |
| Q3 | Which language model answers best, and can a smaller one replace a larger one without a loss in quality? | correct answers, paired comparison (McNemar), answers that got worse |
| Q4 | Does the release gate catch a system that was broken on purpose? | broken versions blocked, good versions let through |
| Q5 | Which search finds the correct documents most often: by words, by meaning, both, or both with a reranker? | recall@10, MRR@10, time |
| Q6 | Can a language model label documents by who may read them, without leaks? | leaks and too strict labels on 50 documents, 50 hidden secrets found |

Every choice is made on the validation questions (`tune`) and reported on the test questions (`test`), with 95 % intervals.

## Data

| Dataset | Why | Weakness |
|---|---|---|
| EnterpriseRAG-Bench | e-mails, tickets, wikis of one invented company; conflicting, multi-document and unanswerable questions | synthetic, English |
| WixQA | real support questions, answers by experts | public help pages: models may know some answers |
| GermanRAG | German | Wikipedia text, not company text |
| RAGTruth (step 5) | expert labels for hallucinations, to check the judge | English; answers of other systems |

Not used: BrowseComp-Plus (100,195 web documents, far from company use), HERB (synthetic, non-commercial licence),
permission-aware-enterprise-rag-benchmark (many reference answers only name a document and state no fact).

## Limitations (known so far)

- No real company documents and no real users of this system.
- 5,000 of 511,962 EnterpriseRAG-Bench documents: search is easier than in the full set, so the scores cannot be
  compared with the public leaderboard.
- University endpoints: the provider can change a model without notice. We record the model name and the date; only
  self-hosted models (step 7) have a fixed version.
