# Catalogue question coverage

[coverage.json](../catalogue/coverage.json) stores manual assessments of the French research questions in [subjects.tsv](../catalogue/subjects.tsv) and [questions.tsv](../catalogue/questions.tsv) against current articles in [the bundled catalogue](../catalogue/knowledges/). Use the stable request key to find the original subject and its group question. Compare the whole question with the article before assigning a status.

## Schema version 1

The top-level object contains `schemaVersion` (integer `1`) and `entries` (a nonempty array). Each object in the array has these fields.

| Field | Contract |
|---|---|
| `requestKey` | Unique stable key from `subjects.tsv`. An article can serve multiple requests with separate assessments. |
| `subjectFr`, `questionFr` | Exact snapshots of the subject and its joined group question. Changes to either require reassessment. |
| `articleId`, `articleTitle`, `articleRevision`, `articleSha256` | Stable bundled ID, exact current title, positive integer current revision and lowercase SHA-256 of the entire article JSON file as stored. The digest also detects same-revision changes, including changes to citations, history or formatting. |
| `match` | `{"kind":"literal"}` for one literal title candidate or `{"kind":"reviewed","reason":"…"}` for a manually justified subject association. |
| `status` | `covered` requires covered portions and zero gaps. `partial` requires both. `uncovered` requires gaps and zero covered portions. Context alone can leave a question uncovered. |
| `covered` | Array of objects with a distinct `portion` description and an `anchors` array pointing to cited passages in the bound revision. Use `lead`, `sections/<id>` or `facts/<id>`. These are data locators within the article, independent of wiki URLs. |
| `gaps` | Array of distinct descriptions of missing parts of the original question. |

Read the coverage entries for Earth and the Golden Gate Bridge alongside their second revisions. The measurements of Earth now include how meridian arcs and seismic waves inform the model. The bridge article compares the earlier ferry route and subsequent traffic. The inventory binds these answers to the added sections. All 62 assessments are covered. For the first four numbers and the first four optical phenomena, read each topic with its question and compare the cited definitions or mechanisms and the limits of the example. Other research questions remain unassessed.

## Reproduce the inventory check

Run from the repository root with Python 3.

```sh
python3 -IB tools/dev/coverage.py --candidates
python3 -IB tools/dev/coverage.py
python3 -IB tools/dev/tests/coverage.py
```

The first command lists literal title candidates by request key. The second checks every recorded assessment and prints counts and any literal candidates outside the inventory. Exit status zero means the inventory is internally consistent with the bundled data. A stale or invalid entry exits nonzero and identifies the first error. Editorial decisions, actual reader visibility, rights and whether the passages answer the question still require separate review. The inventory is an offline reference and carries no authority to alter requests, rank acquisition work or approve an article.

To add entries, use existing TSV keys and the approved bundled files from the intended delivery. Compute each file's digest with `sha256sum app/catalogue/knowledges/ARTICLE.json`. Read the passages and their cited source locators, record the covered portions and precise gaps, and rerun the checks. When an input changes, revisit the question, subject association, evidence and gaps before updating the recorded revision or digest.
