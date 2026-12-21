← [Step 2: connector](step2_connector.md) · [README](../README.md) · [Step 4a: search](step4_search.md) →

# Step 3: policy tagging

**Goal:** everybody can ask the same assistant, but each person only finds documents that they may read. The labels are given automatically, because nobody in a small company has time to label thousands of documents.

`[Dn]` = design decision, `[Wn]` = weakness; all below.

## What it does

```
document, cut into passages (step 2)
        │
first look: every passage alone
  fixed rules: password, bank account, ...           [D2]
  otherwise the language model, without reasoning    [D3] [D4]
        │  alarms: "passage 7 is confidential"
second look: the whole document                      [D5]
  takes back wrong alarms, adds missed ones
        │
label of the document = its strictest passage        [D1] [D6]
        │
stored in Qdrant; the search itself leaves out what the role may not read   [D7] [D8]
```

| Label | Example | Employee | HR | Management | Managing director |
|---|---|---|---|---|---|
| public | press release | reads | reads | reads | reads |
| internal | travel rules | reads | reads | reads | reads |
| personal | a salary | | reads | | reads |
| confidential | lowest price for a customer | | | reads | reads |
| confidential + personal | planned dismissal of a named person | | | | reads |

What exactly belongs to each label: [`step3_labels.md`](step3_labels.md), written before anything was labelled.

## Documents added in the browser

On the page "Add a document", the model only **suggests** a label, with its reasons. A person confirms or changes it, and only
then can the document be found (`src/mittelrag/uploads.py`). Files in the shared folder are still labelled without a person,
because nobody can confirm thousands of them. The suggestion is stored next to the decision, so one can count later how often
a person changed it.

"Ask about this document" searches only this file, with the same access rights. Files: `.md`, `.txt`, `.docx` and `.pdf` with text, at most
100 passages. Three invented files to try: [`examples/`](../examples).

- **Same file again:** nothing changes, the label stays.
- **Another document with the same name:** the page asks first. The new version is hidden until its label is confirmed, because
  its content can be more secret.
- **Names:** the page shows the name that the person gave. On the disk, the file has a simple name with a short code, so a name
  like `../../other/file.md` cannot overwrite anything else.

## The checks

**Two kinds of mistakes.** A *leak*: somebody can read what they should not. *Too strict*: somebody cannot find what
they should. A leak is worse, but a tagger that locks everything is useless, so both are counted separately.

**1. Real documents and hidden secrets** (`scripts/03c_check_documents.py`). 50 random enterprise documents with a label
(43 internal, 7 confidential), and 50 invented secrets, each hidden as one sentence in another real document. One half
was used to improve the prompts and choose the model, the other half was used once, for this table:

| Final half | Correct | Too strict | Leaks | Secrets found |
|---|---|---|---|---|
| **qwen38-27b, first look without reasoning (used)** | **21 of 25** | **4** | **0** | **25 of 25** |
| the same, first look alone | 21 | 3 | 1 | 24 |
| qwen38-27b, reasoning in both looks | 19 | 6 | 0 | 25 |
| gpt-oss-120b, reasoning in both looks | 14 | 11 | 0 | 24 |

All 4 documents that are too strict had been annotated as doubtful when they were labelled, before any model saw them.

**2. Four roles ask the same questions** (`scripts/03b_try_roles.py`). 20 invented demo documents, 4 for each row of the
first table, in English and German. All 20 got the correct label, and every role found exactly what the table says.

Values: `results/step3_documents_test_v3_v1.json`, `results/step3_roles.json`.

**3. All documents** (`runs/03_policy_tagging/record.json`, finished 2026-12-20). 5,020 documents with 48,773 passages: 3,716 internal,
1,014 confidential, 170 confidential and personal, 112 personal, 8 public. This counts what the model decided; nobody checked
whether these labels are right, except for the documents of checks 1 and 2. For 75 documents (1.5 %) the second look failed, also
when it was repeated. They count as confidential and personal (D8), so they are too strict rather than open. One known reason: the
list of alarms in a long document can be longer than the longest answer we allow. The seconds in the record are those of the last repeat only.

**4. A new file** (2026-12-20). One invented file was put into the shared folder: the connector labelled it as internal, an employee
got the answer from it, and after the file was deleted the assistant did not know the answer any more.

## Design decisions

**D1. The label belongs to the whole document.** If only the secret passage were hidden, its neighbours could still give
it away. The price: one secret sentence hides a long document.

**D2. Rules first, but only clear ones:** passwords, bank accounts (with their check number), tax numbers, dates of
birth, "CONFIDENTIAL" as the heading. They cost nothing, and the model cannot take them back. An email address is not a
rule: it can belong to a person or to the customer service.

**D3. qwen38-27b.** On the practice half it had 23 of 25 documents right; gpt-oss-120b had 17 and locked 8 normal
documents. The small granite-4.1-3b made 2 leaks in an earlier test with 30 short texts.

**D4. No reasoning in the first look.** The model then answers in about 2 seconds instead of 8 to 12. Alone it misses a
little more (on the practice half 1 leak and 2 secrets), but the second look found all of these.

**D5. A second look at the whole document.** A passage alone can be misleading: "the code is 4711" is harmless in an
example and secret in a guide for the alarm system. If the second look fails, D8 applies.

**D6. A document can be confidential and personal.** Our first prompts allowed only one label. A text about a named
person's dismissal then became "personal", and all of HR could have read the secret plan. That was a leak caused by the
form of the question, not by the model.

**D7. The database filters during the search.** A forbidden passage never leaves the database, so the language model
cannot repeat it, whatever the user writes.

**D8. No label means hidden**, from every role. The same holds for a changed document until it is labelled again. If the
model does not answer, the document counts as confidential and personal, so only the managing director can read it until the
request works. An error can hide a document, but it cannot open one. Until 2026-12-19 a failed request counted as confidential
only, so management could have read a personal document.

## Weaknesses

**W1. A small test.** 25 documents and 25 secrets in the final half, only 5 of these documents confidential. "No leaks in
our test" does not mean that there are never any.

Only three models were tested for the labels; another one could be better.

**W2. The labels and the secrets were written by an AI assistant.** The owner of this project looked through the 60 short
texts briefly and changed one label; the 50 documents had no human verification. Real documents from a company could be harder.

**W3. The groups are simple.** Four roles for the whole company; a real one has departments, projects and people on
leave. Where a company already manages access rights, this should come on top: "this file is open to all staff and
contains a salary, please check". It should not replace them.

**W4. Slow:** about 10 seconds per document with 8 requests at once, many hours for 5,000. Only new and changed
documents need it afterwards. A small classification model for the clear cases could be much faster; not tested.

**W5. The model can be deceived.** The prompts say that a document is only data, but a text written on purpose to
get a harmless label was not tested.

**W6. Added documents are visible to everyone on the page "Add a document"**, also before they have a label, because the demo
has no login. In a company, only the person who added one would see it there.

**W7. The model's reasons are kept after a document is removed.** Its answers are stored on this computer
(`runs/03_policy_tagging/answers.jsonl`, not in the repository), so that a stopped run can continue and the same text is not read
twice. They hold no document text, but a reason can mention a detail of it. In a company, removing a document must delete them too.

## Short version

A language model reads every passage and then the whole document, and decides who may read it. The search leaves out
everything that a person may not see. In our small test nothing secret was missed, and one in five normal documents
was locked although it did not have to be.
