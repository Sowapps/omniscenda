# Reading and retrieval

Start with [the wiki](wiki.md) and [reading operations](../../../app/manual/reader.md). Resolve a title, alias, homonym or exact ID in one authorized snapshot. Keep that snapshot through article, citation, traversal and comparison requests where the interface accepts it. Inspect the effective language and fallback for each field. Restrict results, snippets, counts, links and historical revisions according to current access. Avoid treating an empty search as evidence that a private item exists.

For automation use [agent reads](../../../app/manual/agent-reads.md) and the enabled registry. Check source and publication restrictions before reusing a result. The optics routes in the historical appendix have a distinct snapshot and export scope. Verify reader, wiki, comparison, paths, agent reads and history cases against the relevant service.

For GET /api/reader/package the exact Accept types `application/vnd.os.pages+json` and `application/vnd.uk.pages+json` select the same authorized composed edition. The response echoes the requested vendor type. Legacy page mode refuses either with 406. An unsupported vendor selection cannot fall through to a different catalogue.

## History preview

In composed mode, `/{locale}/history/{id}` renders history in HTML and `/api/reader/history/{id}` returns JSON. A reader-wide access refusal returns 403. Once reader access is granted, a missing or hidden article or revision returns the same 404. Positive integers `from` and `to` select the comparison endpoints. The preview uses the revision selected by `to`, which defaults to the current revision.

The HTML preview displays the selected revision's projected facts with their wording and effective label language. The separate comparison can show changes between visible revisions. It formats fact differences from the projected fields before the 240-character limit, omits generated citation identifiers and preserves substantive qualifiers, reasons and bracketed text. JSON retains the source identifiers and the original comparison fields.

## Prepared pages

[A preparation](../../../app/src/PrivateV1/PagePreparation.php) writes every page of one language in [one private file](../../../app/src/PrivateV1/PageShelf.php), for reading and for export. A visit opens the parts it needs: its page, the addresses, and for a list or a search a few words of each page. A page shared by several titles also opens the other language. The address in the other language, the exports and the sources of a page stand in its own part, so they change and expire with it.

A preparation works by groups of 40 subjects. A group holds them with their text and history, and outlines of their direct neighbours: name, type, links and what decides whether they can be seen. The addresses, the calendar and the groups of homonyms come last, from a few words of each subject. The address of a page is added when it is opened. A page is therefore taken again as it is when neither its subject nor what its neighbours show has changed, and a partial preparation gives the same bytes as a whole one.

The pages belong to one state of the private records, the decisions, the rights, the code and the catalogue. Their file is named by all of it, so several instances of one account share only the pages that are the same for them. A preparation takes the unchanged pages of the last one made with the same code, holds and corrections, whatever the instance. Twelve files stay at most, the last used ones, and those that nobody opened for three days leave the disk. When a received edition only holds more than the former one, byte for byte, the visit reads the former pages, with the texts, copies, links and marks of their own edition, and one process [prepares the next ones](../../../app/bin/prepare-pages.php) beside it. A subject that was withdrawn, corrected or restricted waits for its own pages, so it is never shown as it was. Any other change waits for its own pages, and so does the release, which is replaced in its place. The start of the container prepares both languages. A damaged part is never shown: it closes these pages, and the next visit prepares them again. Private compositions are prepared at each visit and never kept.

A visitor waits 8 seconds at most for one reading of the catalogue by the application. The editorial command waits 60, and reads up to four times: the delivery of another knowledge can replace the catalogue during a reading, which is then refused. An approved text whose publication stopped before any job is published by the next run, without a new request. [Test](../../../app/tests/page-edition-cache.php).

## Browse by domain

The home page links every domain of the catalogue with its number of readable subjects. `/{fr|en}/wiki/?domain=SLUG` lists the subjects of one domain by title, each with the start of its introduction. The domains come from the catalogue path at the head of each installed Markdown copy, so a new subject appears without another file to maintain. A withheld subject is neither listed nor counted. An unknown domain answers 404. Without domains, the home page keeps its examples.

## Subjects to complete

`app/catalogue/to-complete.json` names the published subjects whose text remains to be completed, each with the exact revision and a reason. The only reason today is `short`. The technical record shows the status and links to `/{fr|en}/wiki/?status=to-complete`, which lists the readable ones by title. The article itself does not show it. A new edition clears the mark, since it names another revision. A withheld subject is neither listed nor counted. A damaged file is ignored, and another status answers 404. The mark is a decision, never a count of words, and it starts no writing. `scripts/dev/incomplete.py` lists, sets and removes marks. [Test](../../../app/tests/reader-status.php).

## Short excerpts and laid out texts

A search result shows the sentences that hold most words of the query, with the next ones while they fit in 240 characters, and marks those words, except words of one or two letters. A cut shows an ellipsis and never falls inside a number or between a number and the word after it. The page says where a match comes from only when it is another page or a parent. The interface names a general record « Connaissance » in French. The stored type stays `Article`.

A layout says where a published text is cut into paragraphs and lists. It is stored beside the catalogue in `app/catalogue/layouts/ID.json` and holds word positions under the digest of each text. It holds no text, so it cannot add, remove or change a word, and no source, reading or validation is repeated. The reader joins the same words in the same order. The published record, its revision, its history, its Markdown and its export stay as they are. A corrected text loses its layout and shows its own paragraphs. A damaged layout is ignored. The page, the preview of a version and the formatted Markdown copy show the same blocks. The raw copy keeps its bytes. Outside links, the page and the preview never end a line inside a number, nor between a number and one of the unit symbols listed in `TextLayout`, such as km², % or °C. A unit written in full can start a line. Only the kind of space changes, on the screen. A source shows its name first, then its address and the day it was read. When an earlier reading stored the name of an icon, such as Lock, the site is named instead. The technical sheet folds identifiers and digests. On 26 December 2026, 59 knowledges have a layout, and no block of theirs exceeds 88 words.

`python3 -IB scripts/dev/format.py "Title" --write` asks a model for numbers only. The program refuses a number that would cut a sentence, a list that is not announced by a colon, has fewer than three items or crosses a paragraph of the writer. In an announced enumeration, « et » and « ou » after the last comma can begin the last item, and the model decides whether they join two items or two words of one. It cuts any block above 90 words at an end of sentence when it holds one, then proves that every word is present once and in order. `scripts/dev/revise.py` does the same for each edition it delivers, while the reader checks run, and puts the layout in the same commit. If the layout fails, is refused by its proof or is not ready one minute after the checks, the accepted edition is delivered with its own paragraphs and the output says why. Neither command limits the windows of the client: only `OS_MODEL_STOP_PERCENT`, when the operator sets it, does. The reader checks choose their subjects in the installed catalogue, and expect no named subject to stay at a revision. [Tests](../../../app/tests/v1-layout.py) compare the program and the reader on every published text and [check excerpts](../../../app/tests/search-excerpt.php).

## Cost of a visit and of a preparation

A visit costs the same whatever the number of knowledges, apart from the list of addresses and, for a search, the different words of each page. A search opens only the pages that can answer, in the order of the results, and stops once the asked part is complete. [A test](../../../app/tests/search-words.php) gives the same hits, words and order without these words. A release is proved whole at each visit, against its inventory. A received edition is named by its content and was proved before it was shown, so a visit proves its inventories.

[One command](../../../tools/dev/checks/operations.py) measures every operation alone under the memory of the production, and refuses the one that exceeds its limit or has no measure. On 28 December 2026, with 583 knowledges then with 2,000:

| Operation | Before, 583 | 583 | 2,000 |
| --- | --- | --- | --- |
| One page | 0.31 s, 140 MiB | 0.10 s, 8 MiB | 0.12 s, 22 MiB |
| Home | 0.25 s, 158 MiB | 0.11 s, 8 MiB | 0.19 s, 24 MiB |
| Search a word | 0.54 s, 124 MiB | 0.15 s, 16 MiB | 0.23 s, 26 MiB |
| Prepare every page of a language | 6.2 s, 268 MiB | 3.9 s, 35 MiB | 26 s, 64 MiB |
| Prepare them again after one new knowledge | the same | not measured | 1.9 s, 59 MiB |
| Accept a knowledge | 8.4 s, 303 MiB, 28.8 MiB of disk | 0.7 s, 58 MiB, 0.1 MiB | 2.4 s, 103 MiB, 1.8 MiB |
| Export the whole edition | 0.58 s, 129 MiB | 0.65 s, 4 MiB | 2.4 s, 10 MiB |
| Export it by the program | 1.4 s, 163 MiB | 1.1 s, 35 MiB | 3.5 s, 39 MiB |
| Reserve an address | 0.7 s, 45 MiB | 0.2 s, 39 MiB | 0.8 s, 47 MiB |
| Resolve a request | not measured | not measured | 1.0 s, 40 MiB |

With 5,000 knowledges, on the same day, every page and every search still answered under the memory of the production: 0.13 s and 62 MiB for a page, 0.4 to 0.5 s and 74 MiB for a search. A whole preparation took 82 s and 108 MiB, the process included, the check of a whole export 19 s and 39 MiB, and a new knowledge was accepted with 86 MiB. A registry is read row by row and [holds its rows as they are written](../../../app/bin/knowledge_edition.py), because as objects they weighed ten times more. The words of the pages leave the memory of a preparation some pages at a time, and the sections that hold something of every page leave row by row. The limits of time and disk above are those of 2,000 knowledges.

The history of a subject reads its own record and its direct neighbours, and a list of dates or of links never opens a text. An export of the whole edition leaves page by page. It is written whole on the disk before the first byte leaves, so a fault gives an error and never a cut file. Its bytes and its seal are the same. The older routes `/api/reader`, `/api/reader/package` and `/api/reader/export` read the same prepared pages. [Each long operation](long-operations.md) tells where it starts and ends.

A section of an earlier revision that kept its heading, its whole text and its evidence is recognized even when another one cites the same works. A preparation restores the anchors of earlier revisions and decides which of them the reader may open. Each revision is projected with its neighbours only: its links, the records that link to it, any sharing an address with one of them, and the records their admission requires. [The test](../../../app/tests/section-anchors.php) compares every revision with a projection of the whole catalogue.

## Historical source · e914c31

Preserved for comparison. Follow the active contracts above.

``````text
<!-- baseline:start -->
# Reading, relations and reuse

**Current** · Implemented locally

## Visitor catalogue on the private service

The composed search result carries lang for its title, type_lang for its type label and context_lang for a nonempty excerpt. The HTML result and standalone disambiguation choices use the language of the displayed excerpt, including a numeric first sentence. Text from a single known language retains its tag. Mixed languages use mul, unknown language uses und and nonlinguistic content uses zxx. A composite measurement with an untagged citation title uses und. The loopback service describes its JSON routes at `GET /openapi.json`. HEAD returns headers only. Neither requires credentials. The description includes configured visitor routes and identifies protected POST bodies, bearer requirements and roles. It omits CLI-only worker assignments. Current authority, cross-field conditions, evidence and output detail remain subject to the individual contracts.

Composed search accepts a constrained measurement expression such as `monument >300m`, `monument hauteur d’origine >= 0,3 km` or `monument current height < 400 m`. Only known monument types with unambiguous supported measurements qualify. Current height is the default. The response names the measurement, scope, source and recorded period when available. It cannot infer an original height from current height. A blank query has no hits. Date and year pages distinguish cited events from publication dates and explain exclusions. The calendar uses chronological order without an approved importance comparison. The method is displayed in the reader. Exported items preserve the context text.

GET and HEAD requests require no credentials on loopback. A disabled reader returns 403. Responses use no-store. Only explicitly published, allowed subjects with readable source terms enter the projection. Internal checks, private workspace records and drafts have no automatic release path.

- `/api/reader?lang=fr` returns JSON with the requested language and a list of articles. Supported language families are French and English with optional two-letter region. Titles, leads and section fields use reviewed text of the same revision. The response exposes actual field languages, including fallbacks.
- `/api/reader/export?id=ID&lang=fr` returns one authorized JSON attachment or 404. `/api/reader/package?lang=fr` returns the complete exportable projection. Each export checks article and source terms. The browser rechecks the current selection and export after receipt. The offline package tool compares two reads before writing a new file.
- Each article carries an opaque ID, title-based slug with encoded ID suffix, type, revision, original language, lead, sections, facts, references, attribution and directed relations. Source IDs are local to an article. Facts carry a value, status, explanation and source references. An unknown value is null. Uncertainty remains explicit. Chronologies use documented dates and marked years. Discographies use marked releases.
- See [composed retrieval](publication.md) for search against visible subjects and included passages. Part, subtype, instance and thematic links remain distinct. Reverse links are computed among visible subjects. Generic links yield to more specific relationships. A shared title is insufficient to join two subjects.

A sealed import or a released proposal supplies the visitor catalogue. The authenticated queue shares its store. Protected acquisitions keep the original excerpts in review even after content approval. Visitor admission produces a separately filtered article.

## Public history and reuse

The composed JSON page, search, download and notice routes accept a French or English language with an optional two-letter or three-digit region. Selection prioritizes reviewed fields at the requested revision. Region-specific results retain their own edition. Canonical paths, package interface language and media use the base language. The document title and included text carry actual language tags. Use the same language preference for refresh.

Run `python3 -B bin/page-inspect.py PACKAGE [--expect FILE] [--expected-digest HEX]` with local file access, no credentials or server. It validates a version 1, 2 or 3 package and emits an ordered inventory, languages, references, attribution, media descriptors and omissions. Optional JSON expectations compare selected fields and ordered arrays. Exit 0 indicates success, 1 invalid input, 2 invalid command and 3 differences. A digest verifies bytes against an expected value. It conveys no permission.

In composed mode, anonymous GET or HEAD `/{locale}/history/{id}` and `/{locale}/sources/{key}` give localized reading views. JSON counterparts `/api/reader/history/{id}` and `/api/reader/sources/{key}` take optional `lang`. Both honor the regional locale for JSON and current reader restrictions. Missing and inaccessible items return 404. Positive integer `from` and `to` select historical versions. By default compare the latest two visible revisions. Results include permitted article fields, bounded changes and revision numbers. `related` lists linked articles. `impact` identifies composed pages and selections affected by the comparison in the current layout. `comparisonOmitted` signals withheld or unmatched fields. `impactIncomplete` warns that the affected set may be partial. Source keys come from the citations view. Unknown editions remain separate and may represent the same original. Source details include authorized references, uses, attribution and linked public claims.

Anonymous GET or HEAD `/api/reader/notices/{id}` takes `edition`, optional `revision`, `lang`, `node` and `schema`. Supply the original package schema (2 or 3) to keep it on refresh. The edition alone cannot identify the package version and the default is 2. For a selective download, send the original `selection.node_path` joined by `/` as `node`. The response preserves the selected path or advises stopping reuse if it is unavailable. A unique valid section ID survives text changes. Composed pages can preserve links across translations and edits by matching an unambiguous set of retained citations. Previously issued text fragments can resolve as HTML aliases while visible and uniquely attributable. An ambiguous fragment, a withdrawn section or an old package path can require a new selection. It compares a page with the current exportable catalogue and returns an advisory status and refresh location. Unavailable IDs always yield the same stop-use advice. No subscriptions, remote deletion or private lookup. A changed edition can reflect other pages. Verify the actual selection locally before reuse.

Run `python3 -B bin/page-package.py PACKAGE --inventory --expected-digest HEX` with OS read access to verify a full edition, page or extract against a separately retained manifest digest. The JSON inventory describes revisions and explicit dependencies. `--render` reconstructs readable text. Integrity alone cannot prove current permission or factual accuracy.

With local file access, `python3 -B bin/page-refresh.py PREVIOUS CURRENT --expected-digest HEX` verifies the two packages, checks the expected current manifest and reports changes, omissions and possible withdrawals. A full catalogue comparison returns one `page_absent` per missing page sorted by identifier. Each notice includes `page_id` for public identifiers. A dependency_absent notice can name the removed public source ID (including a revision-scoped key such as `child:7:s2`) or the asset ID and rendition digest in dependencies. Absence alone does not establish a legal withdrawal. A forced kill before replacement can leave a private staging file. Verify the last good copy and the process exit before clearing it. Add `--refresh DEST` for atomic replacement of a matching previous file or creation at a new path. Keep a separate original for repeat comparison. An incompatible selection stops refresh. Regional packages keep the requested locale in lowercase. Offline refresh refuses a different locale, including a change from `en-ca` to `en`. Earlier packages that only record the base language cannot establish which variant was requested. Use a private local directory whose writers honor the same lock.

## Optics HTTP API

| ID | HTTP | Input summary | Output | Availability | Auth |
| --- | --- | --- | --- | --- | --- |
| R01 | `POST /v1/search` | Snapshot, text or identifier, language, limit, cursor | Visible candidates and next cursor | Opt-in | None |
| R02 | `GET /v1/knowledge/{id}` | ID, snapshot, optional max depth | Exact record, revision, context, omissions or abstention | Default | None |
| R03 | `GET /v1/citations/{id}` | Citation ID, snapshot | Source edition, locator, permitted quotation or reason | Default | None |
| R04 | `POST /v1/traverse` | Snapshot, target, relation role, direction, depth, bound | Visible nodes, edges and limits | Opt-in | None |
| R05 | `POST /v1/exports` | Snapshot, 1–16 distinct targets, optional format | Local package manifest, digests and omissions | Opt-in | None |

R05 writes to the configured host state. The [navigation schemas](../../../tools/prototypes/w06/contracts/navigation.schema.json) carry exact field constraints.

## Private workspace

`list` receives `{}` and returns actor, version, records, queue, missions, history and operational status. `export` receives a record ID and returns one available record. The [record contract](../../../app/src/PrivateV1/Workflow.php) uses one UTF-8 string for each title, description, claim and quotation. No language variants are stored. The pilot has English interface labels and displays supplied text unchanged.

The private Reader indexes every returned record separately, including its claim, quotation and source metadata. A software test admitted as a record can therefore appear in search and related records. The Wiki tab renders the supplied description verbatim, then a dated claim, citation and evidence. It does not assemble a contextual article from multiple claims.
<!-- baseline:end -->
``````
