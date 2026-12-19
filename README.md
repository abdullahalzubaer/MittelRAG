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

Also: [`RESEARCH.md`](RESEARCH.md) (questions, data, limitations), [`PROGRESS.md`](PROGRESS.md) (status, log),
[`AGENTS.md`](AGENTS.md) (rules for this repo).

## Quick start

```bash
python3.10 -m venv .venv && .venv/bin/python -m pip install -r requirements.lock && .venv/bin/python -m pip install --no-deps -e .
cp .env.example .env                       # add your keys
.venv/bin/python scripts/01_data.py        # 1.4 GB download, needs about 9 GB memory
docker compose up -d                       # starts the database, Qdrant
.venv/bin/python scripts/02_connector.py   # fills it; about 25 minutes the first time, seconds after that
.venv/bin/python scripts/03_policy_tagging.py   # labels 120 documents, about 20 minutes; the others stay hidden from every role
.venv/bin/python -m pytest
```

## Data licences

EnterpriseRAG-Bench and WixQA: MIT. GermanRAG: CC BY-SA 4.0. No documents are stored in this repository,
only 100 GermanRAG questions with short quotes (`questions/german_unanswerable.json`, same licence as GermanRAG).
