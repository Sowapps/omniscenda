# Reviewable page composition

The installed edition may supply a reviewed original diagram for the current bundle revision. Open its article in the wiki for the caption, alternative text and credit. The generated media URL is placement-specific. A hold, replacement, missing file or invalid binding removes it. Readable article text remains available when only its illustration is withheld. Package inclusion requires both permissions. Use the founder list to obtain the asset ID and current assetRevision. Submit these with the current version, unique requestId, published flag and reason to reconsider. A held diagram can be released independently after review. Restoring the article alone keeps its diagram held. This optional placement does not create an editable private C02 document.

The composition module implements four private operations on the existing V1 page authoring document. Page and proposal revisions are independent. The author edits a draft in its current domain. The standard proposal check, submission, review and decision retain their existing roles.

| Operation | Input | Result |
| --- | --- | --- |
| C01 `GET /v1/proposals/{id}/composition` | Optional proposal `revision` | Current or historical attachment and proposal status. The current view can include the trusted baseline while the draft has no composition. |
| C02 `POST /v1/proposals/{id}/composition` | Current proposal `revision`, `action`, `reason`, and exactly one of `document` or `templateVersion`. Optional `mediaRevisions` maps figure keys to positive edition revisions. | Preview of the candidate, its media pins and affected surfaces, or a revision conflict. A successful apply creates a new proposal draft revision and invalidates the previous proposal check. |
| C03 `POST /v1/media/editions` | Asset `id`, expected edition `revision` (0 for creation), `reason`, and `renditions` | Metadata for a new immutable edition revision. Later revisions of the same asset are restricted to its registering account. |
| C04 `GET /v1/media/editions/{id}` | Optional edition `revision` | Domain-scoped current or historical declarations and evidence references. A declaration requires a current use check before display or export. |

C02 preview uses `action: "preview"`. Repeat the input with `action: "apply"` and the returned `previewDigest` to apply it. The digest covers the proposed document, exact media selections, affected surfaces, proposal and target revisions, actor and reason. Changes require a fresh preview. Conflicted previews return `conflicts` as arrays of path segments and omit the candidate digest. Only draft and changes-requested proposals accept a composition edit.

A first document starts at page revision 1 when the target has no prior page. A replacement must provide the next page revision. Use the existing page ID, purpose and subject binding from the trusted target. A template upgrade reads the previous template revision, the locally edited page and the requested newer template revision. It merges by stable node key, retains compatible edits and reconciles sibling order. Concurrent edits to the same value, incompatible moves, conflicting order and invalid combined trees require resolution. Unknown optional extension data round-trips. Unsupported required features are refused.

## Local media editions

Each entry in `renditions` supplies `id`, `source` and `evidence` references of the form `{"id":"…","revision":1}`, a `license` matching the trusted local source, `rights` booleans for `display`, `download`, `transform` and `redistribute`, and the UTC epoch-second interval `validFrom` through the exclusive `validUntil`. Use null for an open end when the source's grant allows it. An optional `derivedFrom` object names the exact parent `id`, `revision` and `rendition`. Custody attests the parent reference, measured dimensions, MIME, byte size, checksum and credit. C03 handles metadata for approved local files and generators.

The optional `fragments` list documents selections within the new rendition revision. In the page tree, use the same typed object at `figure.select.fragment`. A region uses `x` and `y` offsets from zero with positive `width` and `height`. A page uses a one-based `number`. A time selection uses nonnegative `start_ms` and an exclusive `end_ms`. All three forms carry the exact edition `revision`. Validation checks coordinates against trusted rendition measurements and requires display and transform grants. Whole renditions use the explicit media pin, the preceding composition pin for the same figure and rendition, or the current edition at preview. Related media require a unique evidenced edge for that exact edition.

Commission catalogue entries for existing built-in assets before editing pages that already use them. Keep their existing asset and rendition IDs so the stored V1 selectors can be reused.

## Publication

A session or bearer with the operation grant can inspect and edit the author's draft. The local C05 command requires a delegated human custodian. C06 saves a versioned template at POST /v1/page-templates/{id}. C07 binds supported media relations to the draft at POST /v1/proposals/{id}/media. Include the revision and reason on each change. The catalogue lists all required fields.

Submission and release check the reviewed document, evidence and pinned editions. The reader resolves permitted content on each projection. A selected fragment exposes only the resulting bytes. A restricted required dependency withholds the page. Export independently checks redistribution.

The pilot discography rechecks each reviewed release against the current discography projection. An independent prose revision preserves rows with a unique documented release fact, the reviewed date and the exact local citation ID and catalogue URL. References on a displayed row belong to the current discography revision. Losing the pinned citation removes that row even if another citation remains. An album link and type require a unique visible inclusion, the pinned album revision and a unique direct documented fact for the same date supported by the catalogue URL in the album's own citations. A still-supported discography row can display its own label and date without that link or type. Export checks the same dependencies against its separately authorized projection.

Run `php tests/discography.php` from the application root to check the pilot with synthetic records, without Composer or a server.

From the application root, run `python3 -B tests/v1-pages.py` for the integrated journey and `python3 -B tests/v1-composition.py --work-dir DIRECTORY` for authoring checks.
