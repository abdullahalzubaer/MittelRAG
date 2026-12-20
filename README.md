# MittelRAG: company document search that blocks its own bad updates

*Mittelstand* (German small and mid-sized companies) + *RAG*. A small prototype: a search assistant for company
documents, its evaluation, and a release gate that blocks worse versions. Work in progress, see
[`PROGRESS.md`](PROGRESS.md).

```
documents ─► connector ─► policy tag ─► search ─► answer with source ─► evaluation ─► release or block ─► monitoring
             step 2       step 3        step 4                          steps 5, 6    steps 7, 8          step 9
```

## Where to read

| Step | What | Doc | Script |
|---|---|---|---|
| 1 | Data and models | [`step1_data.md`](docs/step1_data.md) | [`01_data.py`](scripts/01_data.py), [`01b_check_unanswerable.py`](scripts/01b_check_unanswerable.py) |
| 2 | Connector: new, changed and deleted files | [`step2_connector.md`](docs/step2_connector.md) | [`02_connector.py`](scripts/02_connector.py), [`02a_passage_size.py`](scripts/02a_passage_size.py), [`02b_try_connector.py`](scripts/02b_try_connector.py), [`02c_instruction.py`](scripts/02c_instruction.py) |
| 3 | Policy tagging: who may read what | [`step3_policy_tagging.md`](docs/step3_policy_tagging.md), [`step3_labels.md`](docs/step3_labels.md) | [`03_policy_tagging.py`](scripts/03_policy_tagging.py), [`03a_compare_taggers.py`](scripts/03a_compare_taggers.py), [`03b_try_roles.py`](scripts/03b_try_roles.py), [`03c_check_documents.py`](scripts/03c_check_documents.py) |
| 4a | Which search finds the right document | [`step4_search.md`](docs/step4_search.md) | [`04a_search_benchmark.py`](scripts/04a_search_benchmark.py) |
| 4b | Web page: ask questions in four roles, add a document, see the results | [`step3_policy_tagging.md`](docs/step3_policy_tagging.md#documents-added-in-the-browser) | [`service.py`](src/mittelrag/service.py), [`uploads.py`](src/mittelrag/uploads.py), [`04b_save_answers.py`](scripts/04b_save_answers.py) |
| 5a | Can a language model mark the answers? | [`step5_judge.md`](docs/step5_judge.md) | [`05a_judge_supported.py`](scripts/05a_judge_supported.py), [`05a_judge_correct.py`](scripts/05a_judge_correct.py) |
| 5b | Which language model answers best | [`step5_answers.md`](docs/step5_answers.md) | [`05b_answers.py`](scripts/05b_answers.py), [`05b_judge.py`](scripts/05b_judge.py) |
| 5c | One search or agentic search | [`step5_agentic.md`](docs/step5_agentic.md) | [`05c_agentic.py`](scripts/05c_agentic.py) |
| 5d | Follow-up questions | [`step5_follow_up.md`](docs/step5_follow_up.md) | [`05d_follow_up.py`](scripts/05d_follow_up.py) |
| 6 | Difficult questions, written by a language model | [`step6_difficult.md`](docs/step6_difficult.md) | [`06a_write_difficult.py`](scripts/06a_write_difficult.py), [`06b_difficult.py`](scripts/06b_difficult.py), [`06c_language_search.py`](scripts/06c_language_search.py), [`06d_exact_search.py`](scripts/06d_exact_search.py) |
| 7 | Release gate: may a new version replace the old one? | [`step7_release_gate.md`](docs/step7_release_gate.md) | [`07_release_gate.py`](scripts/07_release_gate.py), [`gate.py`](src/mittelrag/gate.py) |
| 8 | Delivery: Docker, automatic checks on GitHub (done) | [`step8_delivery.md`](docs/step8_delivery.md) | [`Dockerfile`](Dockerfile), [`compose.yaml`](compose.yaml), [`checks.yml`](.github/workflows/checks.yml) |
| 9 | Monitoring: what went wrong in use, and new test questions (done) | [`step9_monitoring.md`](docs/step9_monitoring.md) | [`monitoring.py`](src/mittelrag/monitoring.py) |

Also: [`RESEARCH.md`](RESEARCH.md) (questions, data, limitations), [`PROGRESS.md`](PROGRESS.md) (status, log),
[`AGENTS.md`](AGENTS.md) (rules for this repo).

## Results so far

Search: share of the correct documents among the first 10 found (recall@10), on the test questions.

<!-- results:start (scripts/make_report.py) -->
| Search | Enterprise | Wix | German | All | 95 % interval |
|---|---|---|---|---|---|
| BM25 | 83.4 % | 59.4 % | 86.7 % | 75.3 % | 71.1–79.1 % |
| Dense, Qwen3-4B | 81.3 % | 86.7 % | 99.1 % | 88.4 % | 85.6–91.1 % |
| Dense, Octen-8B | 85.2 % | 89.9 % | 99.1 % | 90.9 % | 88.3–93.2 % |
| Hybrid, Qwen3-4B | 87.0 % | 79.3 % | 98.1 % | 87.2 % | 84.4–90.2 % |
| Hybrid, Octen-8B | 87.3 % | 84.5 % | 99.1 % | 89.6 % | 87.0–92.2 % |
| Hybrid, Qwen3-4B, reranker (**used**) | 89.0 % | 83.6 % | 100.0 % | 90.0 % | 87.5–92.4 % |
| Hybrid, Octen-8B, reranker | 89.4 % | 86.0 % | 100.0 % | 91.1 % | 88.6–93.4 % |

- **Access rights** (step 3): 21 of 25 documents labelled correctly, 4 too strict, 0 leaks, 25 of 25 hidden secrets found.
  The correct labels were written by an AI assistant; no person checked them.
- **Judge** (step 5a): `gpt-oss-120b` agrees with people for 83 % of 150 public answers, similarity with a
  threshold for 70 %.
- **Answers** (step 5b): `qwen38-27b` gives 248 right, 45 wrong and 57 uncertain answers to 420 questions
  and says "I don't know" 70 times although there is an answer. Marked by two language models, not by people.
- **Agentic search** (step 5c): +2.6 points of 100 compared with one search; 10 questions better, 2 worse.
- **Difficult questions** (step 6): 76 of 93 answered right, 3 wrong, 9 times "I don't know" although there is an answer. Written and
  checked by language models, not by people.
<!-- results:end -->

Method and limits: [technical report](technical_report/technical_report.pdf).

## Quick start

```bash
python3.10 -m venv .venv && .venv/bin/python -m pip install -r requirements.lock && .venv/bin/python -m pip install --no-deps -e .
cp .env.example .env                       # add your keys
.venv/bin/python scripts/01_data.py        # 1.4 GB download, needs about 9 GB memory
docker compose up -d qdrant                # starts the database, Qdrant
.venv/bin/python scripts/02_connector.py   # fills it; about 25 minutes the first time, seconds after that
.venv/bin/python scripts/03_policy_tagging.py   # labels 120 documents, about 20 minutes; the others stay hidden from every role
docker compose up -d --build               # packs and starts the app: http://localhost:8000
.venv/bin/python -m pytest
```

## Data licences

EnterpriseRAG-Bench, WixQA and RAGTruth: MIT. GermanRAG: CC BY-SA 4.0. The datasets are not stored in this repository,
only the passages shown in `web/saved_answers.json` (EnterpriseRAG-Bench and invented documents), 40 changed documents of EnterpriseRAG-Bench (`questions/difficult.json`) and 100 GermanRAG questions with short quotes (`questions/german_unanswerable.json`, same licence as GermanRAG).
