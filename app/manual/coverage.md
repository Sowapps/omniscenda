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

A partial assessment can preserve a relevant observed feature while leaving the method that establishes it open. For instance, the Earth article documents polar flattening through its radii, while how the radii were obtained and how the interior is inferred remain open. The Golden Gate article supplies chronology and dimensions. Its effects on travel remain uncovered.

## Reproduce the inventory check

Run from the repository root with Python 3.

```sh
python3 -IB tools/dev/coverage.py --candidates
python3 -IB tools/dev/coverage.py
python3 -IB tools/dev/tests/coverage.py
```

The first command lists literal title candidates by request key. The second checks every recorded assessment and prints counts and any literal candidates outside the inventory. Exit status zero means the inventory is internally consistent with the bundled data. A stale or invalid entry exits nonzero and identifies the first error. Editorial decisions, actual reader visibility, rights and whether the passages answer the question still require separate review. The inventory is an offline reference and carries no authority to alter requests, rank acquisition work or approve an article.

To add entries, use existing TSV keys and the approved bundled files from the intended delivery. Compute each file's digest with `sha256sum app/catalogue/knowledges/ARTICLE.json`. Read the passages and their cited source locators, record the covered portions and precise gaps, and rerun the checks. The same schema accommodates the next 24 subjects with one entry per request key. When an input changes, revisit the question, subject association, evidence and gaps before updating the recorded revision or digest.
