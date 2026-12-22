# Compare two public catalogues offline

Run the checker on stable, isolated copies with Python 3.9 or later and the
standard library. History checks also require the checkout's PHP reader source
and its supported PHP CLI on PATH. Supply each catalogue root containing `knowledges/` and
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

For a revision present in both inventories and archived in at least one, the
checker asks the PHP history reader for that revision in each inventory's
public context in English and French. The bundled loader's locator-to-URL
enrichment runs on the validated bytes. The reader applies the current head's
eligibility, citation ID, URL, edition and locator checks, offline citation
title checks, and read, reference and quote rights. It also checks field
continuity and visible relation targets. A correction can therefore change
readability even when the archived payload is preserved.

A `historical_readability_loss` finding gives the affected revision and
`losses` by language. The value `["revision"]` means the previously readable
revision is now unavailable. For unchanged revision payloads that remain
readable, the receipt lists collections with fewer previously visible items
or a lead that has become empty. A revision already unavailable in a language
adds no history finding in that language. A deliberately withdrawn subject
is accounted for by the withdrawal declaration. Its effect on another
subject's history is still reviewed.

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
- **2** means argument validation, input validation or the local PHP history
  check failed. The PHP check has a 60-second timeout.

This command opens inputs for reading and writes only to standard output or
standard error. It runs independently of publication, installation and
withdrawal workflows. Its status is for trial review.

## Coverage limits

Stored slugs support legacy route checks at the catalogue level. The inventories
do not contain the deployed path registry, alias ownership, localized route
allocation or independent reservations. An address or alias can change due to
another article or a reader configuration change. Verify those outcomes in a
separate reader rehearsal. External URLs are never fetched. The PHP check
uses only the bundled inventory context and performs no application startup.
Deployed reader configuration, regional variants, overlays, live holds,
composed pages, media, private evidence custody, rights decisions and storage
recovery require their own evidence. Supply
quiescent copies because two directory reads do not form a transaction.
