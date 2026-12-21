# Compare two public catalogues offline

Run the checker on stable, isolated copies with Python 3.9 or later and the
standard library. Supply each catalogue root containing `knowledges/` and
`knowledges.sha256`. Both inventories must satisfy the existing repository
delivery validator, which requires at least one entry per catalogue.

```sh
python3 -IB tools/dev/reconcile-catalogues.py --before /path/to/before --after /path/to/after
```

To account for planned withdrawals, pass `--withdrawals /path/to/withdrawals.json`.
The file contains a JSON array of distinct article IDs, for example:

```json
["article-aaaaaaaaaaaaaaaaaaaaaaaa"]
```

A declared ID must exist before and be absent after. The receipt counts these
removals under `withdrawn`. Unknown declarations, declarations for retained
articles and undeclared removals produce separate findings. Any remaining
relation to an explicitly withdrawn article gets its own finding so reviewers
can check link handling independently of the withdrawal. A historical relation
can remain in its immutable revision while the reader suppresses the link.

The checker joins by article ID and then revision number. Every prior revision
and its dated event must survive on retained articles, including after an
advanced head. Comparison covers the entire validated article payload:
citations, rights, translations, relations and typed facts. Object key order and
JSON whitespace can vary. Array order is preserved and decimal values are
compared at their stored precision. Booleans, integers, decimals, strings and
null remain distinct. Additional identities and revisions are allowed.
A renamed repository file is reported even when the identity and revisions
survive.

The checker tests relation targets in every destination revision against
destination identities. It also reports removed current relation keys
(kind and target) unless the target was explicitly withdrawn. It reports
identical stored slugs shared by current articles and flags changes to a
retained head's stored slug, title, language, type or reviewed title variants
for address review.

## Receipt and exit status

Standard output contains a deterministic JSON receipt with counts and findings.
A finding can refer to a one-based line number in either validated manifest,
a revision number and a one-based relation position. The receipt omits
identifiers, filenames, slugs, URLs, paths, fact values and raw input errors.
Use the corresponding local copy to investigate each finding.

- **0** means the comparison completed without findings.
- **1** means the comparison completed with findings to review.
- **2** means the arguments or an input could not be validated. The error
  identifies the input by its role.

This command opens inputs for reading and writes only to standard output or
standard error. It runs independently of publication, installation and
withdrawal workflows. Its status is for trial review.

## Coverage limits

Stored slugs support legacy route checks at the catalogue level. The inventories
do not contain the deployed path registry, alias ownership, localized route
allocation or independent reservations. An address or alias can change due to
another article or a reader configuration change. Verify those outcomes in a
separate reader rehearsal. External URLs are never fetched. The check covers
structured catalogue relations and existing citation validation. Rendered links,
live readership, overlays, composed pages, media, private evidence custody,
rights decisions and storage recovery require their own evidence. Supply
quiescent copies because two directory reads do not form a transaction.
