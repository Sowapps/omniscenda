# Publication, custody and reuse

## Publication signals

The private instance owner runs `python3 -IB app/bin/publication-signals.py --home ABSOLUTE_DIRECTORY`. This read-only CLI lists eligible native decisions in the common catalogue. Its JSON `items` give the D09 decision ID, article ID and revision, and a withdrawal flag. Unavailable or unsafe stores fail. There is no HTTP exposure or Git access.

The shared decision and article records form a durable signal regardless of programme, import, incidental result, request, discovery or contribution provenance. Multiple origins yield one signal. Require a controlling applied approval, matching proposal, article binding and completed subject and wiki effects. D09 also excludes a revision copied from a prior producer. The signal excludes unpublished data except explicit applied withdrawals. Recheck the live decision and projection before committing.

## Targeted generation

After verifying the full parent and inventory, the [projection](../../../tools/dev/campaign-projection.py) regenerates affected records, incoming links, navigation, current and historic Markdown and application metadata. Both modes share the [page renderer](../../../tools/dev/knowledge-navigation.py) and inventory serializer. The targeted mode selects affected pages and reuses unchanged digests. It returns replacements and deletions. Pass `mode="full"` to rebuild from the same authorized input. Both paths reject inconsistent history and links without writing the checkout.

Run `python3 -IB tools/dev/tests/benchmark-campaign-projection.py --installed 1000 10000` for one change on copies of the installed edition and synthetic trees. Compare the output byte for byte. The benchmark reports logical bytes read and rewritten and elapsed projection and write time. It excludes Git and distribution. The full baseline and shared indexes still grow with the catalogue.

## Release boundaries

Follow each accepted decision through the applied revision and the intended public edition. Check the actual reader under its policy. Use [acquisition](acquisition.md), [the catalogue procedure](../../../app/catalogue/README.md), [reading](../../../app/manual/reader.md) and [maintenance](../../../app/manual/maintenance.md). Keep project-held support available to authorized verification separately from what the public may read or export.

The repository loader verifies the inventory, overlays local state and honors local restrictions. A draft, a decision, an applied public projection, a repository entry, a hosted article and an export are distinct checkpoints. Check earlier citations, source restrictions and conflicting local identities on upgrade, withdrawal and restore. The shipped projection by itself does not contain every private decision, original evidence byte, grant or media entitlement. No subsequent release can be inferred solely from its checksum.

Use the bundled holds, project, paths, reader, lineage, return and reconciliation checks. For legacy editions and private evidence use the commands only in their documented scope. See [publication targets](../target/publication.md) for unresolved dependency and transfer criteria.

The offline [reader tools](../../../app/manual/reader.md#offline-package-lifecycle) compare local packages, refresh a copy, manage a private repository and check reuse grants. Check eligibility again after a notice. The repository candidate omits the instance’s reserved paths. Match actual aliases and unavailable routes separately.

The [route recovery tool](../../../tools/dev/catalogue-routes.md) binds the exact closed public snapshot and inventory to a private reservation file. It restores an inert reader input with inactive owners and alias claims. An unmatched snapshot, conflicting owner or changed input is refused. Repeating an identical recovery keeps the existing output.

## Supervised synchronization

The private instance owner runs the [local synchronizer](../../../tools/dev/publication-sync.py) from a dedicated reviewed feature checkout. See the [command and recovery procedure](../../../tools/dev/README.md#follow-applied-publications). A bounded watcher or a single drain consumes the latest producing revision per in-scope subject. It uses the common decision reader and public projection under a SQLite writer reservation through promotion. It does not expose a Git interface to the application. No password, service credential or private review enters the commit.

One eligible subject advances the branch by one commit. A newer decision supersedes a pending one. A revision already installed or delivered is skipped. A lead without the required supported sections is deferred with a diagnostic. Inconsistent histories, unreviewed omissions and broken dependencies require reconciliation. A withdrawal removes the projection. Restoration on the same watch uses the retained reading group and the same technical ID. The journal stores scope, head, pending action and latest deliveries. Replay after a branch advance verifies the original transaction even if editorial authority has since changed. Multiple provenance labels never multiply commits.

## Campaign commits

The [campaign decision](../../decisions/README.md) authorizes a local, explicitly scoped handoff. A trusted coordinator calls [deliver](../../../tools/dev/campaign.py) with a pinned feature branch, expected parent, reviewed per-identity delivery permits and both specification updates. It supplies the public snapshot and live D09 reads. Each permit binds the applied decision, article revision, expected prior file and digest of the public revision set, independently of reader export. A withdrawal requires a scoped action, an unavailable public entry and a matching current decision. A restoration must be explicitly permitted.

The handoff rebuilds from the pinned parent and rechecks approvals before the commit and after native hooks, before promotion. D09 reports whether the requested decision produced the current article revision. An older proposal can still point to the article after correction, so the pointer alone cannot authorize delivery. The coordinator must serialize editorial writes until promotion because Git and OS have separate transactions. It refuses stale decisions, partial effects, divergent inputs and unrelated product edits. The untracked private workspace and installed dependencies stay outside delivery. A final authority refusal restores unchanged campaign files and the index. Native commit hooks run against an isolated candidate. Promotion compares the tree, message, parent and current branch tip. Replay with the same arguments and private journal recovers a completed commit even after supersession. A replay that would create a commit still needs live approval. It never pushes, merges or installs a standing trigger. See the [procedure](../../../tools/dev/knowledge.md#campaign-handoff).

## Knowledge source and delivery

The [catalogue](../../../knowledges/README.md) contains the [approved articles and revisions](acquisition.md) and the bilingual project article. The [four-level decision](../../decisions/README.md) places each subject by the first four pairs of the immutable ID suffix and the complete ID. Titles, insertion order, related subjects and topics do not affect that path. The reviewed index preserves aliases, delivery names, field order, depth and theme assignments. Reimport matches existing identities and rejects conflicting ownership or divergent retained revisions. Delivery reports omitted revision numbers and expansion compares those omissions with the exact reviewed list. Restoration after withdrawal keeps the ID path. Supply the reviewed group assignment again when the earlier index entry is absent. Identity assignment remains an editorial responsibility.

Each record carries prose, metadata, facts, citations and relations. The same renderer derives readable Markdown for current and previous articles. Follow the catalogue by domain and topic, then the article, cited sources, related articles and history. The French topic label Épistémologie uses the stable slug `epistemologie`. Repository archives retain public records independently of the live reader. A past citation whose ID is absent today is marked as replaced in the reading view. Historical links target only present subjects. Live reading restrictions still apply in the application. The bilingual project keeps its original metadata and both reading views. Historical releases remain accessible under their pinned revision. The application still reads its independent installed projection. Changes in repository addresses do not change wiki URLs.

[Build, verify and migrate](../../../tools/dev/knowledge.md) to a separate directory. Validate the reference against its generated views and the complete installed projection, including the Git index. A withdrawal that would orphan a current relation requires reviewed dependent revisions in the same delivery. Keep all retained revisions. Repeat the conversion to resume matching output. A legacy copy restores original names and files for this edition. Preserve the format 2 index separately for theme assignments. Rollback refuses attached files it cannot represent.

An optional per-subject asset inventory binds repository-only files to their digests. The current edition has no bundled subject attachments. For historical and restricted composition media use [separate recovery](operations.md). Keep private evidence and instance reservations outside the public directory. A restored file cannot override a current restriction.

## Historical source · e914c31

Preserved for comparison. Follow the active contracts above.

``````text
<!-- baseline:start -->
# Visitor delivery and reviewed releases

## Evidence for introductions and relations

A reviewed import can include `leadRefs` on each article and `refs` on each directed relation. Supply a nonempty, ordered list of distinct source IDs local to that article. A relation attests a specific target, kind and label. A general source list cannot justify a predicate by itself. Retain the original batch and pass its directory to `bin/trace.py` with `--review-directory`. Supply the import and each retained correction separately. The audit checks the article, predecessor, version, founder receipt, exact review bytes and any source replacement. Missing batches leave explicit gaps.

The private report returns source positions in `lead_sources` or relation `sources` when the reviewed fragment and citations still agree and are eligible. Missing links and incomplete proof have distinct gap codes. Individual reviewer authority and publisher custody remain separate. Existing articles without explicit bindings retain their gaps. A composed introduction with explicit bindings cites only its own eligible sources, including in a selective export. A legacy introduction may carry the article bibliography. That fallback cannot establish passage-level support. If an original can be read but cannot be exported, the full article stays out of exports. Where the article itself allows export, a node request can still select an explicitly supported introduction, individual section or complete supported group. Every required reference must allow export. These partial records never enter navigation, complete downloads or inclusions. Their relation links are stripped.

## Replace one reviewed source

From `app/` run `php bin/reader-import.php BATCH/articles BATCH/assessment.json BATCH/decisions.json BATCH/sources.json BATCH/plan.json --correct FOUNDER_FILE`. Set the absolute private `UK_PRIVATE_HOME`. Requires OS access, the active founder key and independent review of the retained editions and receipts. No web endpoint. A success returns id, version, revision and plan digest. A refusal leaves the prior revision in place.

Use the ordinary single-article correction with current store version, previous article SHA-256, next revision and reason. Set `sourceReplacement` to an object containing `from`, `to` and `claims`. Each edition has id, url, locator, edition and sha256. Use a distinct source ID and URL. The new article's source stores the latter checksum in `digest`. Claims give a boolean lead and ordered lists of original zero-based indexes for facts, sections and optionally relations. Retain the exact selected text, changing its references to the substitute. Remove unsupported passages citing the retired source. Other references and protected fields stay unchanged. A retained introduction must have matching leadRefs. Independent page compositions and workflow releases require separate review.

Both article decisions and the new source authorization bind the same `replacement` value, computed with PHP `hash('sha256', serialize([$id, $version, $previous, $articleDigest, $sourceReplacement]))` using the plan's field order. The source authorization also binds the new policy. The private store keeps the prior article, review digests, selected claims and restrictions. To reverse availability immediately, hold the new reference. Reinstatement of a retired source requires resolving its own restrictions.

Run `python3 -B bin/trace.py INSTANCE --review-directory ORIGINAL --review-directory CORRECTION` with OS read access to the private directories. JSON lists evidence and gaps. Exit 0 indicates complete recorded links, 1 an invalid input and 2 incomplete proof. Each batch contains the four JSON files above and its articles directory.

## Offline edition check

From the installed platform run `python3 -B bin/edition-check.py BATCH --plan-sha256 RECEIPT [--custody DIRECTORY]`. Linux file access only. Supply the original import, append or correction plan digest from an independent receipt. The plan binds the source register and article files. Every sealed source row needs id, url, locator, edition and digest (SHA-256 of retained bytes). Keep retained originals private. DIRECTORY contains editions.json with version 1 and an editions array. Each entry has url, edition and file, a plain filename in that directory. The source pair must resolve to one file. No network, credentials, store mutation or publication.

JSON lists article and reference positions and status counts. Exit 0 for matching bytes throughout, 1 for invalid inputs or an inconsistent plan, 2 for CLI misuse or incomplete evidence. A match checks byte consistency. Review authority, source rights and support for specific statements require independent checks. Do not edit historical batches or substitute current pages.

## Visitor routes

GET and HEAD on the configured loopback origin. None means no application identity, key, password, passphrase or cookie. No-store, read-only. Restricted mode requires a full reader session. Anonymous wiki links lead to sign-in. An administration key does not expand visitor access. Invalid input returns 400, an unavailable resource returns 404, and a temporary service failure can return 503. Locales are fr and en. The browser renders the initial HTML without needing JavaScript.

| Operation | Path and inputs | Output and errors | Auth |
| --- | --- | --- | --- |
| Home and search | `/{locale}/wiki/` with optional `q` and opaque cursor | HTML start page or bounded results with reasons and passage links. Invalid cursor 400, replaced edition 409 with restart | None |
| Read | `/{locale}/wiki/{slug}` and optional `/technical` suffix for subjects | HTML article, date, navigation page or technical view. One canonical URL per locale and view. Hidden or missing 404, invalid input 400 | None |
| Guide | `/{locale}/help/reading` | HTML with the same page renderer, no subject required. Missing 404 | None |
| Compatibility | `/reader/` with legacy lang, id, slug and q | Temporary redirect after an authorized match, otherwise neutral error. Keep the query and technical view. Never choose the first record on failure | None |
| R01 adaptation | `/api/reader/search` with lang, q, limit and cursor | JSON hits with target, type when available, anchor, match reason or introduction, edition and next cursor. Same errors as web search | None |
| Page projection | `/api/reader/pages/{pageId}` with lang and optional edition | JSON resolved visible tree, page and subject revisions, links, citations, credits and available language information. No internal selectors. Missing 404, changed edition 409 | None |
| Media | `/media/{assetId}/{revision}/{rendition}` | Authorized bytes and type, length, permitted ranges 206 or invalid range 416. Missing 404. Check rights on every request including ranges | None |
| R05 adaptation | `/api/reader/pages/{pageId}/export` with lang, edition and optional node key path | Versioned package with exact scope, data, body, permitted media, evidence, credits, manifest and checksums. Unavailable 404, stale 409 | None |

An empty query gives a start page with selected links. A search result distinguishes a subject from a match inside another page. Search and disambiguation links include the subject type and short context in the initial HTML. The disambiguation page identifies itself and moves export below the choices. Search limit defaults to 20 with maximum 50. A cursor is tied to the query, language, limit and edition. The application preserves URL history through reservations on publication. Calendar days use YYYY-MM-DD. Year pages collect typed dates at their actual precision. The [calendar contract](../../../app/calendar.md) describes the order and uncertainty rules.

## Reuse

GET or HEAD `/api/reader/package?lang=fr` with `Accept: application/vnd.uk.pages+json` returns the complete authorized page edition. No credential required. Without this selection the existing catalogue export stays available. A mismatched UK media type returns 406. The page export can take a node key or a slash-separated path of keys. Pin the edition from the page response for reproducibility. Both page exports default to [package format version 2](../../../app/page-package.md) with scoped author credits and individual media field languages. Set schema=3 to preserve the language of item reasons separately. Other explicit version numbers besides 2 and 3 return 400. Offline readers accept versions 1–3.

## Evidence and retained copies

These are private local commands from the platform root. No web service, login, provider or bearer key is involved. Keep identity records, grants and source evidence separately from exports.

1. `python3 -B bin/trace.py INSTANCE` requires the Linux owner of the explicit instance. It reads a verified snapshot under a shared lock. Its helper `php bin/private.php trace-projection` reads decoded private state on stdin, returns bindings and projection indices, and never opens a store. JSON coverage reports item ordinals, native IDs when available, revision, visibility, restrictions, support, uncertainty and evidence gaps. Exit 2 flags missing evidence, 1 indicates an unreadable store. Repeat --review-directory BATCH for each owner-only import or append batch. The plan must match an import receipt and bind assessment.json, decisions.json, sources.json and the original files below articles/. This checks local acceptance and reference scope for the original revision. A complete recorded chain still requires a separate custody, authority and translation check.
2. `python3 -B bin/repository.py add DIRECTORY EXPORT.json [MORE.json ...]` requires local write access. It returns an index digest and package IDs. Store the digest independently. Copy the closed private directory with the matching repository and page-package scripts. Use `verify DIRECTORY --expected-index HEX` after transfer, `restore DIRECTORY PACKAGE NEW_FILE --expected-index HEX` to reconstruct a supplied selection, and `compare DIRECTORY PACKAGE --digest NEXT` or `--file EXPORT` to compare. The index covers the provided packages. No external service supplies omissions or later withdrawals.
3. First locate affected copies with `impact DIRECTORY --source-url URL` or `impact DIRECTORY --asset-id ID` and the trusted --expected-index. Matching is exact across the supplied packages. Aliases and externally retained copies need their own checks. Use `notice DIRECTORY PACKAGE withdrawn --at UTC --reason TEXT --reference RECEIPT` for every affected digest. Use obsolete with an optional --replacement digest for a superseded copy. Pin the latest index for writes too. Notices stop subsequent restores through this tool. Earlier copies and retained objects require separate action.
4. `python3 -B bin/clearance.py PACKAGE.json INVENTORY.json --inventory-sha256 HEX --use commercial_integration` requires local read access. Repeat --use for each additional purpose, including redistribution, derivation and resale. The inventory contract and example are in the script. Pin its exact bytes against a separately verified decision. For retained copies pass both --repository DIRECTORY and --expected-index HEX. A missing package, stale pin or recorded notice then denies use, including a package extracted before the withdrawal. Without these flags the receipt says inventory_only. JSON reports the time, decision and component failures. Exit 1 denies use and 2 means invalid CLI. Verify the decision maker, original evidence, latest restrictions and obligations independently. No default UK licence is supplied.

## Private release

POST as JSON to `/api/preview` and `/api/publish` with the role bearer key. The private CLI takes the same inputs and a role key file. The [admission contract](../../../app/admission.md) lists inputs and receipts. A founder can also use `project` with `privateEvidence: true` or `protect` on an existing mission. Restriction is one-way. Evidence stays in the authorized queue. Publication is a separate transaction. The validator can release an eligible initial automated decision after reviewing rights. A replacement of the original record or a protected conflict requires the founder. Separately cited research supplements keep the approved record digest, generation and publication receipt. An additive change advances the reader revision. A later authorized replacement must advance the workflow generation and receive a newer reader revision. Legacy releases use the stored reader revision for both counters until the first supplement. Human intervention on a supplement protects the underlying delegated record against automatic replacement. Stale versions require another preview. Explicit holds take precedence.
<!-- baseline:end -->
``````
