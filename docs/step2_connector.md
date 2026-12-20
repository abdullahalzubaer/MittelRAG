← [Step 1: data and models](step1_data.md) · [README](../README.md) · [Step 3: policy tagging](step3_policy_tagging.md) →

# Step 2: connector

**Goal:** the search index always matches a folder of documents, without rebuilding everything. Dense retrieval (embeddings) and BM25 (words) are in one database, so they always know the same documents.

`[Dn]` = design decision, `[Wn]` = weakness; all below.

## What it does

```
data/share/<dataset>/          stands in for a company's shared drive: one file per document
        │
scripts/02_connector.py
  compare checksums of files and index              [D1]
  stop if more than half of the files are gone      [D2]
  remove deleted files                              [D3]
  new and changed files: cut into passages          [D4]
                         compute embeddings
                         replace the old version    [D5]
        │
Qdrant, one collection per dataset: passage text, embedding, word vector   [D6] [D7]
        │
keyword_search (same words) [D7]  ·  embedding_search (same meaning) [D8]
```

| What happens in the folder | What the connector does |
|---|---|
| new file | adds it |
| changed file | replaces the old version |
| deleted file | removes text, words and embeddings |
| renamed or moved file | removes the old path, adds the new one |
| unchanged file | nothing |
| file cannot be read | reports it, keeps the old version, continues; exit code 1 |
| file is empty now | removes the old version, counts it as skipped |
| most files gone | stops, changes nothing |
| embedding model down | deletions are done, finished files stay; the next run continues |
| program stops in the middle of a document | the next run sees that it is incomplete and repairs it |

## How it notices a change

For every file, the connector calculates a **checksum**: a short code made from the content. The same content always
gives the same code; one changed character gives a completely different one. The checksum is stored in the database
together with the file's path. On the next run, the connector compares the folder with the database:

| File (example) | Folder now | Database | Conclusion |
|---|---|---|---|
| `travel_costs.md` | `4892…` | `1412…` | changed: replace the old version |
| `leave.md` | `77ab…` | `77ab…` | unchanged: skip |
| `new_rules.md` | `c301…` | not there | new: add |
| `old_prices.md` | not there | `9e5d…` | deleted: remove |

This is the function `compare` in `src/mittelrag/connector.py`. It is fast, because the slow part, the embeddings, is
only needed for new and changed files. The connector only reads the folder; it never changes a file there.

## Labels for new files

Only labelled documents can be found in the app. So after each update, the connector labels the new and changed enterprise
files itself, with the method of [step 3](step3_policy_tagging.md). If the language model fails, the file stays hidden, and
the next run tries again. If more than 100 documents have no label, it labels none of them and says so: that takes hours and
has its own script, `scripts/03_policy_tagging.py`.

## The check

`scripts/02b_try_connector.py` adds, changes and deletes one invented travel policy among the 5,000 enterprise files, and
asks each time: "How much does the company refund for one hotel night in Passau?"

| Step | First result, in both searches | Update |
|---|---|---|
| nothing changed | not the policy | 0.7 s |
| file added (110 euro) | the policy, 110 euro | 1.0 s |
| file changed (140 euro) | the policy, 140 euro; the old text is not found | 0.9 s |
| file deleted | not the policy | 0.7 s |

The first run over all 5,000 files took 12 minutes, nearly all of it for the embeddings. Values:
`results/step2_connector.json`.

## Design decisions

**D1. Checksums, not dates.** A file's date can change without new content, and the other way round. Reading all files
takes less than a second here.

**D2. Stop if most files are gone.** If the shared drive is not connected, the folder looks empty. Without this rule
the connector would delete the whole index. `--force` continues if the deletion is right.

**D3. Deletions first.** They need no model, so they also happen when the embedding model is down.

**D4. Passages of at most 800 characters**, cut between paragraphs where possible. The title is put in front of every
passage, because later passages often do not say what they are about. We compared sizes on the tuning questions
(`scripts/02a_passage_size.py`, keyword search, recall@10: share of the correct documents among the first 10 found):

| Passage size | enterprise (54 questions) | wix (60) | german (45) |
|---|---|---|---|
| 800 | 85 % | 74 % | 93 % |
| 1,500 | 85 % | 64 % | 93 % |
| 3,000 | 81 % | 65 % | 93 % |
| whole document | 80 % | 63 % | 93 % |

800 is best for wix and as good as 1,500 for the others. A shorter passage is also a more precise source for an answer.
The price: about twice as many embeddings as with 1,500.

**D5. The first passage of a document is stored last.** If the program stops in between, the first passage is missing,
and the next run knows that the document is incomplete.

**D6. Qdrant, with both searches in one place.** We started with SQLite, because it needs no server, and then moved to
Qdrant, a database made for embeddings. Text, embedding and words of a passage are one entry, so a deleted document
disappears from both searches together. Comparison on the tuning questions, time without the embedding model:

| Search | SQLite | Qdrant | Finds the same? |
|---|---|---|---|
| dense, enterprise (48,752 passages) | 665 ms | 5 ms | yes, the same first 10 |
| by keywords, enterprise | 67 ms | 2 ms | about 90 % of the first 10 (see D7) |

Values for all datasets: `results/step2_sqlite_vs_qdrant.json`. Our SQLite search read all embeddings from disk for each
question; keeping them in memory would have been faster. So the table compares our two versions, not the two databases
in general.

**D7. BM25 as a vector.** BM25 is the usual formula for keyword search. Every word gets a number, and a passage is
stored as a list of word numbers with weights: higher if the word is repeated, lower if the passage is long. Qdrant adds
up the words that also occur in the question, and counts rare words more. Words are reduced to their basic form
("Rechnungen" = "Rechnung"); for German this raises the share from 78 % to 93 %. Filler words ("the", "is") are left out:
wix rises from 65 % to 74 %, enterprise falls from 86 % to 85 %, which is less than one question.

**D8. The instruction for the embedding model, word for word from its documentation.** Qwen3-Embedding expects a short
instruction in front of each question. Our first version said the same in our own words, and dense retrieval was
much worse. Nothing showed an error; we only noticed because German was far below the keyword search.

| Instruction | enterprise | wix | german |
|---|---|---|---|
| our own words | 43 % | 68 % | 51 % |
| none | 74 % | 79 % | 98 % |
| from the documentation | 75 % | 83 % | 98 % |

Recall@10 (share of the correct documents among the first 10 found), tuning questions, from `scripts/02c_instruction.py`.

## Weaknesses

**W1. Only `.md`, `.txt`, `.docx` and `.pdf`.** Old Word files (`.doc`) are skipped, and scanned PDFs (only pictures of text) give no
text. Tables in a PDF can lose their order. From a Word file, pictures, comments and list numbers are not read. Future
work: read scans with text recognition (OCR, for example Tesseract with its German language file).

**W2. A replaced document is missing for a moment**, between removing the old and storing the new version. An error in
this moment is repaired by the next run.

**W3. Updates only when the script runs.** Until then, a deleted document can still be found. In real use it would run
every few minutes, or the shared drive would report changes itself.

**W4. A changed file that cannot be read keeps its old text in the index** until it can be read again. The run reports
it, so somebody has to look at the report.

**W5. Passage size and word handling were chosen with few questions** (54, 60 and 45). Differences of a few percent can be
chance.

**W6. The average passage length for BM25 is a fixed number** (86, 80 and 48 words), measured once. If the documents
change a lot, it should be measured again.

**W7. Qdrant has no password here.** It is only reachable from the same computer; a real installation needs one.

## Short version

The connector looks at the folder, finds what is different from last time, and changes only that. If a document is
deleted, the assistant can no longer find it. If the whole folder seems to be gone, it stops instead of deleting
everything. Dense retrieval (embeddings) and BM25 (words) are in one database, so they always know the same documents.
