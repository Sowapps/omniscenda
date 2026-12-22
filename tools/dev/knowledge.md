# Build and review the knowledge catalogue

[Browse the source tree](../../knowledges/README.md) by domain, topic and article. Each item has a technical address independent of its title, alias, classification and creation order. Format 2 uses the first four pairs of hexadecimal digits after `article-` and retains the full ID as the last directory. The [Moon](../../knowledges/91/4d/76/3e/article-914d763e7e371008c1d8bc66/README.md) illustrates the reading view. Generate paths with `dossier` in [knowledge.py](knowledge.py).

The index stores the format and depth once. Each entry retains its original alias, permanent ID, delivery filename and top-level field order. Groups map the same IDs to editorial domain/topic slugs. Keep the index with the source tree. Installation files alone cannot recover prior custom aliases or groups. A fresh incoming ID is listed under the unclassified topic until assigned. Resolve duplicate concepts before assigning a new identity.

| Item | Purpose |
|---|---|
| record.json | Current structured article, prose, facts, sources, support, permissions and directed relations. |
| README.md | Generated full text with citations, navigation and history. |
| history.json | Ordered public events. |
| revisions/ | Earlier revision numbers with their structured articles and generated reading views. |
| assets/ | Optional repository attachments. The local index.json maps each safe lowercase filename to its SHA-256 digest. Keep only reviewed files here. A missing, altered or unlisted attachment fails verification. Only a reviewed diagram.json with diagram.png can enter the optional illustration inventory. All other attachments stay outside the application. |

For the separate project article, bilingual metadata is the source. Its two Markdown pages are verified reading views. The 1,000 research prompts and coverage assessments retain their own [workflow](../../app/catalogue/README.md). The diagram metadata binds id, revision, digest of the installed article, asset, bilingual alt and caption, and file attributes. Use the reviewed PNG with its MIME type, SHA-256, byte size, dimensions, credits, licence scope and export decision. Build supplies bytes in base64. Remove both source attachments and their inventory entries to unpublish. Rebuild and compare the entire package before replacing the installed edition. A revision change removes the placement until the next review. Keep private evidence, composition media, history restrictions and [reserved routes](catalogue-routes.md) in controlled custody.

## Wiki reading copies

For format 2, `build` also emits `markdown/` under the installation catalogue. The format 2 Markdown inventory lists the SHA-256 digests of sixteen JSON files by final hexadecimal digit of the subject ID. A reader verifies the selected part. Installation verifies all parts. It copies verified article and revision Markdown verbatim and indexes them by permanent identity, revision and source language. Each entry binds a delivery digest, document digest and resolved local destinations. Deliver this directory with the matching catalogue outside the web root. The [wiki](../../docs/specifications/current/wiki.md#markdown-reading) needs neither Git nor the development tools. Rebuild the directory as a unit after changes. Both normal and staged checks compare every byte with the reference, including its link targets. The legacy format carries no reading copies.

## Campaign handoff

The [one-shot coordinator interface](campaign.py) runs on the supervisor side. There is no daemon or automatic merge. Call `deliver(root, journal, branch, base, permits, specifications, message, read_snapshot, read_decision)` only from an authorized campaign. Use an absolute worktree root on a clean dedicated `feat/` branch and a private persistent journal directory below `local/`. Supply a reviewed parent commit ID, a single-line commit title and the reviewed current and target specification contents as repository-relative paths mapped to bytes.

Key permits by permanent article ID. Each entry contains the delivery action (`upsert`, `withdraw`, `restore`), `expected` (prior installed file SHA-256 or null for a new file), `decision` (applied approval ID), `revision` (current article revision), `digest` (use `revision_digest(snapshot, identity)` on the approved public projection, null for withdrawal), `group` (reviewed domain/topic for additions and restorations, otherwise null) and `omittedRevisions` (exact list, normally empty). Hold a single writer for these identities until the result is reconciled. The handoff cannot transact atomically across the editorial database and Git. Reconcile any subsequent reversal before promoting the branch.

The trusted caller supplies two callbacks. `read_snapshot()` returns a new public snapshot from the same authorized instance. `read_decision(id)` consults D09 under a scoped identity. Retain the permit, mandate and inputs privately before dispatch. Credentials, review details and decision IDs never belong in the delivered files. Normal reader export rights remain independent. Require D09 with `producedCurrentArticle` true. The coordinator compares the release at entry, before committing and after hooks before promotion. Serialize editorial writers for the duration of delivery, including the final Git reference update. Git cannot lock an independent OS writer. A conflict raises an exception. A final refusal restores an unchanged preparation. If the branch already advanced, receipt recovery verifies the original request, branch and content without another publication. Keep the journal private because it holds the original changed files for rollback. Native hooks run with a detached candidate HEAD. Branch-dependent hooks must support this context. Never track the supervisor workspace or installed dependencies. Review edits and pending Git operations before resuming with the same journal and inputs. Preserve any competing change. A successful call returns the local commit ID. Verify branch contents and authority again before a separate pull request.

The handoff defaults to `project_commit(..., mode="targeted")` in [campaign-projection.py](campaign-projection.py). The direct path checks the pinned catalogue and loads repeated Git objects once per call. The archive path handles Git export rules and provides the full rebuild through `mode="full"`. Both produce a byte delta for the existing delivery transaction. Run `python3 -IB tools/dev/tests/benchmark-campaign-projection.py --installed 1000 10000` to measure logical reads, temporary index writes and final delta writes independently. See the [projection contract](../../docs/specifications/current/publication.md#targeted-generation) for the measurement boundaries.

Run `python3 -IB tools/dev/tests/campaign.py`, `python3 -IB tools/dev/tests/campaign-projection.py` and `python3 -IB tools/dev/tests/campaign-commit.py` on the developer checkout.

## Commands

From the repository root with Python 3, use a fresh destination outside both input trees. Commands never update the live application or replace an existing divergent file. Retry an interrupted write to the same output. The check compares exact bytes and membership, including version history and the project record.

```sh
python3 -IB tools/dev/knowledge.py check
python3 -IB tools/dev/knowledge.py build --output /tmp/os-built-catalogue
python3 -IB tools/dev/knowledge.py expand --catalogue /tmp/os-built-catalogue --output /tmp/os-reference
python3 -IB tools/dev/knowledge.py check --source /tmp/os-reference --catalogue /tmp/os-built-catalogue
python3 -IB tools/dev/tests/knowledge.py
python3 -IB tools/dev/knowledge.py migrate --depth 5 --output /tmp/os-five
python3 -IB tools/dev/knowledge.py migrate --source /tmp/os-five --depth 4 --output /tmp/os-four
python3 -IB tools/dev/knowledge.py migrate --legacy --output /tmp/os-original
```

The migration reads both formats. Omitting the depth preserves the existing partition depth, or selects four for a legacy input. Depths 1 through 12 consume complete pairs of the current identifier. Use `--groups FILE` for a complete reviewed mapping. The optional `--legacy` writes a copy in the earlier split format. Preserve the original format 2 index for a later upgrade because the split format cannot store groups. Attached subjects prevent a downgrade. Never replace the reviewed input until the rebuilt projection, link traversal and rollback have been compared. For recovery from installation files without a reference use `expand --fresh` explicitly. Review newly assigned aliases and groups before adoption.

For a subject restored after withdrawal, the delivery process uses the ID as its new installation filename. Restore any prior classification explicitly through the reviewed groups mapping. A restricted public projection can omit previous revisions. The delivery receipt lists those numbers under `omittedRevisions` for each affected ID. Expansion rejects any such difference unless `--omissions FILE` supplies exactly the reviewed mapping from ID to sorted revision numbers. Never reinsert a held revision to resolve a mismatch. A legacy conversion also fails if the old Markdown grammar cannot represent a future structured title or heading without loss.

For an approved editorial change, generate a delivery candidate through the ordinary decision and publication process. Extract only its validated catalogue members into an isolated directory and include the approved project JSON alongside its inventory. Run `expand` on this directory and compare the resulting tree with the reference. Review changed text, provenance, scope, previous revisions, alias reservations and declared withdrawals. Preserve the existing identity mapping for unchanged subjects. Build from the reviewed source and use the [history comparison](reconcile-catalogues.md) before staging the reference and the matching application projection together. Review all deletions explicitly. Do not edit the installed copy independently.

The Git guard runs `python3 -IB tools/dev/knowledge.py check --staged`. Verify the displayed and technical views, history, source holds, fallback languages and denials against the previous edition. An approval to store a note is separate from permission to publish its original source. Maintain offline installation from `app/` alone.
