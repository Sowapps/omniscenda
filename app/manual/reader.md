# V1 reader and reuse

## Wiki route inventory

From the application directory as the private instance owner, with the same instance and knowledge homes as the reader, run `php bin/page-addresses.php inventory`. The output is private JSON. It uses current preparations in both languages and may warm the cache. Retry on concurrent change. Count wiki routes, not unique records. Primary routes include generated pages. A redirect points directly to its primary. Check the export destination independently. Hidden reservations are counted only. The legacy query reader is a separate interface.

## Type proposals

Check the [meaning and slug](naming.md) before proposing a type.

Use the local instance owner's shell in the application directory, with an explicit private `OS_PRIVATE_HOME`. There is no public write endpoint. The versioned type catalogue uses the instance store and its lock. Keep the receipts and proposals private.

1. Run `php bin/page-addresses.php types list` for the latest and active revision numbers. Use `types show` for the latest definitions or `types show N` to read an older revision. Revision zero is empty.
2. Start from the [worked example](slug-types.json) for a new instance. Otherwise keep the complete current list, replace the top-level `revision` with `base` set to the latest number, and give the edit a short `reason`. Removing a definition from the list proposes its removal. Add the new type to this list. Omit private data. Use JSON with unique keys, at most 1 MiB.
3. Use a permanent lowercase `id`, French and English `labels` and unique `synonyms`. Set `parent` to the parent type ID or null. A subtype must repeat all required identity facts of its parent. Declare fact IDs in `requires`. Use 1–64 ASCII letters, digits, dot, underscore or hyphen. Start with a letter or digit and avoid all-digit IDs. Do not include invisible controls or default-ignorable characters. Include `{title}`, `{type}` (the local label) and each required fact exactly once in both language patterns. Patterns are plain text. Supply at least one bilingual example per rule. Its expected values are the exact expanded phrases before conversion into slugs. Examples are tests only.
4. Run `php bin/page-addresses.php types check < proposal.json`. Inspect additions, removals and changed IDs. Unknown or circular parents, competing names and failing examples invalidate the proposal. Run `php bin/page-addresses.php types save RECEIPT < proposal.json` on the same input and instance. A concurrent change requires another review. Repeating an identical save creates no duplicate. Inspect the saved version with `types show N`.

The [literal definition examples](slug-definitions.json) recognize longer public types on records still classified generically. The opening French sentence must name the subject and supply the whole registered class after the linking verb, with a direct citation. Inspect the proposals in both languages and the actual meaning before activating. Preserve previous types when composing a new revision.

Saving a proposal leaves the active rules and links alone. To transfer definitions, review the exported type list against the receiving instance and use its own base and receipt.

## Reviewed changes and history

Work as the owner of the instance data directory. OS checks the local account and rejects group or world writable data directories. There is no public write route. Use a single JSON object per change with one of these forms.

- `{"action":"activate","revision":1,"reason":"Use the reviewed bilingual type"}` selects a saved revision for new arrivals. Only changed offers on existing pages qualify. Revision zero selects built-ins.
- `{"action":"correct","lang":"fr","id":"one","slug":"athena-divinite-grecque","reason":"Editorial correction"}` sets the primary slug for that language and protects it against later automatic changes.
- `{"action":"alias","lang":"fr","id":"one","slug":"athena-deesse","reason":"Keep an alternate spelling"}` adds a permanent direct secondary link. An alias cannot be reassigned, even after undo.
- `{"action":"release","lang":"fr","id":"one","reason":"Follow documented facts again"}` ends an exception using the current safe proposal.

Run `php bin/page-addresses.php plan < change.json`. Check the intent and the changes for both languages. Activation lists unchanged unresolved IDs by cause under `pending`, separately from the affected subjects. Run `php bin/page-addresses.php commit RECEIPT < change.json` with that exact input. Use a lowercase hyphen-separated slug with at least one letter and at most 64 characters. Dates, years, other owners, invisible subjects and competing reservations cannot be taken. Only use information allowed in the public slug. An owner must verify the meaning of an exception.

Use `log` to see receipts, reasons, changes and the reversible operation numbers. Each `reverse` and `rollback RECEIPT` pair undoes one operation, latest first. Every former primary stays attached as a direct alias. Adding a permanent alias does not add a reversal step. A second preview after an uncertain write shows what is left. A stale receipt cannot reapply a change. Keep proposals and logs private.

Run `preview` again after correcting a fact. Resolve missing or contradictory facts through editorial review. A registered rule that lacks required evidence supplies no replacement. An unregistered label uses the generic rule and is flagged for review. Confirming the live primary with `correct` also creates an exception. When a calculation disagrees across projections, select a literal slug derived from the public title and optional public type. First correct the primary to such a public label, then add aliases. A new alias must also point to a safe destination. Review the current rights before reversing an earlier correction. Use a shorter documented type or a reviewed exception when the candidate exceeds the length limit.

### Practice without a running instance

From the app directory set `export OS_SLUG_LAB=/tmp/os-slug-UNIQUE` with an unused suffix. Run `php tests/slug-lab.php init` once. For the entire exercise replace `php bin/page-addresses.php` with `php tests/slug-lab.php`. The latter runs the same commands on the synthetic copy and needs no installed dependencies beyond the application PHP extensions. The test subject is `one` with type `Déesse` and documented fact `identity.tradition` equal to `Hellas`. Start with [the example](slug-types.json), choose your own type ID and labels and keep a synonym matching the subject. Adjust the expected phrases. Check, save, activate, make two corrections, then reverse each and inspect the log.

Run `php tests/slug-lab.php paths` after activation, each correction and each rollback. This read-only practice command lists slug owners in `primary` and `aliases` per language. Note the French primary after activation. For two French corrections try `one-first` and `one-second`. The second then owns the primary position and the first appears in the aliases. After undoing both corrections, the primary recorded at activation must point to `one`. The initial `athéna`, `one-first` and `one-second` must all map directly to `one` under `fr.aliases`. The English mapping stays unchanged throughout the French corrections. An empty map before activation does not prove a redirect. Check HTTP separately on a running instance.

## Address changes

Use the application directory, the intended instance's absolute `OS_PRIVATE_HOME`, and its `OS_KNOWLEDGE_HOME`. Run as the local instance owner. The command does not log in to a remote site or touch Git.

1. Run `php bin/page-addresses.php preview`. Review the JSON summary and the old and proposed destinations per language. Only rows marked `move` are eligible. Resolve missing evidence through the normal editorial workflow.
2. With authority to change this instance, run `php bin/page-addresses.php apply RECEIPT` using the preview digest. The command recomputes the proposal. A change to the edition, private state, installation or decisions invalidates the digest. A busy exchange defers the change. Inspect a fresh preview after any uncertain result.
3. Use `php bin/page-addresses.php reverse` to preview a reversal and `php bin/page-addresses.php rollback RECEIPT` with that digest to restore the previous canonical links. The promoted links remain aliases. An absent or changed owner requires reconciliation before reversal. A reversal does not revert editorial revisions or erase new arrivals.

Check the former address, its target, search, Markdown and history on the reader. A clean replay has no outstanding moves. Keep the report private.

## Reader commands

From the application directory, call `php bin/console COMMAND --input request.json`. The table gives one example JSON request per command. Use IDs and revision values returned by the reader. GET routes receive the same fields as query strings, apart from the fields bound in the route itself. POST routes receive a JSON object.

| Command | Example request |
| --- | --- |
| `knowledge:search` | `{"q":"cinq disques","lang":"fr","limit":10}` |
| `knowledge:show` | `{"id":"selma","maxDepth":1}` |
| `citation:show` | `{"id":"selma:2:s1"}` |
| `knowledge:traverse` | `{"target":"selma","direction":"in","role":"has_part","depth":2,"bound":30}` |
| `export:create` | `{"targets":["selma","mobiles"],"schema":3}` |
| `snapshot:list` | `{"scope":"general","lang":"fr"}` |
| `knowledge:history` | `{"id":"selma","period":"2026-12-01/2026-12-20"}` |
| `knowledge:revision` | `{"id":"selma","revision":1}` |
| `knowledge:diff` | `{"id":"selma","from":1,"to":2}` |
| `knowledge:impact` | `{"id":"selma","revision":1,"depth":2}` |
| `source:show` | `{"id":"<source.id>","edition":"<source.edition>","use":"export"}`. Substitute the values returned by `citation:show`. Use `"unknown"` for a null edition. |
| `export:verify` | Read the preceding export response with a local JSON tool and put its `package` value under the `package` key of the verification request. Pass its SHA-256 separately as `expectedDigest` when you have retained that value independently. |
| `export:changes` | `{"id":"<export id>","cursor":"<cursor>"}`. Substitute the values from `export:create` and include the original `lang` if it differs from `fr`. |

For example, after saving an export response as `export.json`, reconstruct its inventory offline.

```sh
python3 -B -c 'import json; import sys; print(json.dumps({"package": json.load(sys.stdin)["package"]}))' < export.json > verify.json
python3 -B bin/v1_reader.py --verify < verify.json
```

The Python entry point reads only the JSON request and the bundled package verifier. It also handles packages above the console transport size limit. When using the PHP console, send the package object's exact JSON as the string value of `package` if it contains fractional numbers. The V1 transport treats fractional JSON inputs as strings.

## Comparing published measurements

Send `{"q":"bridge length > 2 km","lang":"en","limit":10}` to R01, or use `GET /api/reader/search?lang=en&q=bridge%20length%20%3E%202%20km`. The [wiki guide](wiki.md) lists the supported comparisons. Use the same endpoint, language, limit and comparison to continue with `cursor`. Equivalent units work within an endpoint. Enter the threshold as decimal digits even if the record uses scientific notation. For a live comparison, restart at midnight UTC. A new source edition or an application upgrade can also invalidate earlier cursors. Restart on HTTP 400 for an invalid filter or incompatible cursor, or HTTP 409 for a changed edition.

The optional `comparison` contains category, property, operator, decimal metres as a string, scope and optional cutoff (`asOf`). A specific French watercourse type can include `subtype`. For an ambiguous bridge, `property` is null, `hits` is empty and `choices` supplies alternative queries. Repeat with the selected `query` as `q`. Otherwise `comparison.evaluatedOn` gives the requested date or the current UTC day. The field `comparison.comparable` distinguishes a threshold with no matches from a lack of eligible measurements.

Each matching hit includes `measurement` with its original label, value, label language, normalized metres, property, scope, validity start where recorded and sources. A source can include a public edition identifier, edition label and reader URL. Follow the URL for citation details. Results also expose permitted parent paths with a truncation flag. Ordinary text hits keep their previous shape.

Use `planet volumetric mean radius ≥ 6 371.000 km` or `planète rayon moyen volumétrique ≥ 6 371,000 km`. The filter reports category `planet`, property `volumetric_mean_radius` and `metres` of `"6371000"`. It compares only direct, cited planet facts labelled **Volumetric mean radius** or **Rayon moyen volumétrique**. The measurement retains the published label and value. A cutoff requires a recorded measurement date.

An unambiguous comparison also returns `comparisonExplanations` with an `items` list and a `truncated` flag. Each item identifies the visible subject and gives a stable code and a reason in the search language. Codes include `approximate`, `disputed`, `conflicting`, `attributed`, `after_cutoff` and `missing_date`. An explicitly attributed label such as “Maximum depth according to the survey” receives `attributed`. This alone establishes no conflict. Among the remaining statements, a date restriction takes precedence over a value qualification. Its `evidence` lists the published labels and values, status, label language, direct article anchors and cited source identifiers and titles. `validFrom` preserves the recorded date precision or is null. A conflict includes two distinct comparable statements that establish the disagreement. The wiki shows these explanations below the results.

Explanations cover eligible subject and property evidence regardless of the numeric threshold. A subject may have a strict match and a separate explanation for another statement. Explanations use only direct facts with visible citations and never contribute to `hits`, the total or the search cursor. Up to 20 explanations in subject and fact order appear on every page of the same search. If further explanations exist, `truncated` is true. A text search or a bridge clarification omits the field.

## Selection and access

The reading operations use the visitor projection of the general catalogue. Use `fr`, `en` or a supported regional variant. Search, show, citation, traversal and export accept the current `snapshot` ID. Search returns an opaque `next` cursor and matching anchors. A cursor is tied to its original search parameters and edition. Start a new search if the edition changes. Use `sources[].citationId` from `knowledge:show` for direct citation lookup, including legacy local source identifiers. Only the current catalogue snapshot is addressable. Revision commands select the retained and currently readable versions of an individual article. The historical dates available from publication and correction receipts can be filtered using inclusive dates. An empty decision link list indicates that the visitor history has no published decision links.

Open a search hit’s `url` directly to keep its regional language and passage anchor. A hit with `pageOnly: true`, such as a generated calendar year, opens as a wiki page. Article detail and relation traversal take subject IDs. In citation and source responses, `editionLabel` gives the recorded source edition when available. Use the opaque `edition` value in the source URL.

Source references link to readable pages. Their revision describes the page while an individual citation refers to the source-bearing subject revision. For a multilingual list of facts, read `factLanguages` in the same order as `facts`. A single label language uses `factsLanguage.lang`. The detail page uses these languages for assistive technology.

A traversal returns visible nodes with their shortest distance within the selected walk, and edges with stored direction. `limited` indicates that the depth, node or edge bound excluded an expansion. A relationship may lack a public evidence reference. The recorded revision is the source article's revision. Effective relationship dates are unavailable in the current relationship projection. Impact reports compare resolved composed views and include current reverse dependencies. Coverage beyond a direct composed comparison is marked incomplete.

An unavailable reviewed composition cannot be exported as a generated replacement page. If a previously exported selection becomes unavailable, check R13 for `stop-use-and-review` and obtain a new authorized edition before reuse.

To export a complete authorized edition use `{"scope":"edition"}`. For one extract, supply one `targets` entry and a `node` key or slash-delimited node path. Multiple target pages share one edition and each retains its own dependency inventory. The package contains resolved content, revisions, source references, credits, media and recorded omissions. Keep both the package and its notice cursor. A local digest verifies the supplied inventory. Retain the source documents separately where permitted and check refresh advice before using a previously issued package. Unavailable selections require stopping reuse and reviewing the retained package.

## Dates, access and offline verification

`snapshot:list` with `scope=general` lists the current edition and dated groups of permitted article revisions. Filter by ISO `date` or follow `next` as `cursor`. A group identifies publication and correction events. Open its members with R08. Only the current edition is an export snapshot.

Default wiki and public reading routes need no credentials. With `OS_READER_MODE=restricted`, sign in at `/reader/versions`. Composed wiki pages require every general public reading grant. The API description operation O21 is separate. A missing reader operation or suspended session denies access. Individual operations accept their specific grant with a bearer key or session. Legacy access without that session stays closed.

The console command `php bin/console export:verify` reads an R12 JSON object up to 64 MiB from standard input or `--input FILE`. It needs neither a key nor a running or installed instance.

## Offline package lifecycle

Work from the application directory. Keep packages and the private copy outside the web root. Use the trusted scripts that accompany the selected application revision.

- [page-refresh.py](../bin/page-refresh.py) compares a previous and current package. Pin the expected digest independently and use `--refresh DEST.json` only for compatible selections. Exit 2 reports incompatible selections.
- [repository.py](../bin/repository.py) adds, checks, compares and restores packages. Record each new index digest independently and check it on subsequent reads. Inspect impact and issue notices before attempting a restore. A blocking notice prevents an unsafe restore. It cannot retrieve a copy already distributed.
- [clearance.py](../bin/clearance.py) checks explicit uses against the package, an inventory and its trusted digest. Pass the repository and current index for notice checks. Reevaluate existing copies after a withdrawal or expiry. Release instructions remain separate from package integrity.

Send the exact Accept value `application/vnd.os.pages+json` to /api/reader/package for a composed package. The former UK vendor type is accepted with the same scope and its original type. Legacy page mode refuses either with 406.

### Short public names

Before shortening a name, check the exact title, class, competing identities and both projected languages. For an otherwise oversized title plus class, the writer can supply one documented fact with ID `identity.short-name`, a short public value and visible references. Use the normal independent editorial process. The class, year and distinguishing reference still apply. Repeated conflicting values or a missing citation cannot justify a shortcut. Keep the existing route and inspect the preview when a result would exceed 64 characters. A title alone never replaces a missing identity fact.

The bundled short forms pair an exact public title and resolved class with complete alternative names, one per language. Review the distinction from similar titles before accepting either form. A single RFC title qualified as an Internet standard or specification retains its full RFC number. Local administrator formats remain authoritative. Use the same preview, application, replay and reversal procedure as for other naming changes.
