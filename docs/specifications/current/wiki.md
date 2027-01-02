# Wiki, composition and reuse

## Instance route inventory

Every owner must have one matching primary in both directions, independently in each view. A slug may identify different owners in different languages.

The [owner inventory](../../../app/manual/reader.md#wiki-route-inventory) reads both prepared language registries. It separates effective primary and secondary wiki slugs by stable owner, including generated pages. It reports whether the same route has an export destination, counts saved but inactive reservations without names and rejects conflicting owners. An effective link alone says nothing about external use.

## Portable subject addresses

A reader-only record can retain an explicit public type or use a reviewed entry for the exact public title, broad type and published navigation group. The public group is checked again on preparation. The reader falls back to a public title on loss of the group or a return to a generic type without evidence, retaining old links. Only a unique reverse class translation is used. A title alone does not qualify.

The shipped bilingual class vocabulary covers explicit types and complete, supported opening definitions. When the wording needs judgement a classification is bound to the exact cited opening or documented measure plus subject and class. Unavailable evidence disables that binding. Administrator definitions take precedence. An official BANATIC commune citation can supply an INSEE code only for the corresponding French commune. OS reconciles it with any structured code before proposing a change. The same projection and conflict checks apply to both languages.

A qualified slug that exceeds 64 characters after normalization gets one more attempt with a documented compact name. The year, reference, rights and length checks still apply. The retry changes only the rendered title for standard types, communes and configured patterns. A municipality citation is checked against the original name, then the same distinguishing facts as for other standard types are applied. OS preserves complete references and skips French word removal for configured patterns and reference-bearing names.

### FORGE monitoring

The observer separates an examination of the terms from a successful verification of both slugs. With a current examination ledger, each count requires the same public projection and slug pair. A verified row also needs a passing decision and no outstanding route alert. The original observation remains visible separately.

Review receipts belong to the exact observed subject and its two slugs. Later arrivals are counted separately and require their own review. The [supervisor report](../../../tools/dev/naming/README.md#forge-coverage) freezes a private reference set and reports arrivals and losses separately. The bilingual owner preview distinguishes unchanged slugs, types outside the vocabulary, missing evidence, excess length and unresolved changes. Only stable results with a matching review receipt qualify as verified. The report retains both language diagnostics and tracks lost reviews against an accumulated private set. Stale data is marked explicitly. The [prepared-page verifier](../../../tools/dev/naming/README.md#checking-a-migration) compares bilingual projections to the pre-change owner preview, including translation links, former routes, available revisions, searches, Markdown and export grants.

### Type registry and workflow

The [address command](../../../app/manual/reader.md#address-changes) prepares a bilingual inventory using admitted names, publication decisions and retained claims. Existing readers use the legacy allocator until an explicit activation. Active sites can qualify new subjects on first reservation. Titles, subject IDs, exchange payloads, the four-level storage paths and the source of the generated Markdown stay intact. The instance owns the reservations and their reversals.

The local administrator can [list and test type definitions](../../../app/manual/reader.md#type-proposals), including bilingual formats, parent requirements and synonym collisions, and save a new immutable proposal under an installation-specific preview. A proposal alone has no effect on existing links. Exporting a revision retains the object shape of empty example fact maps.

A recorded reason needs visible text including a letter or a digit. Type proposals reject duplicate JSON keys, including escaped equivalents, default-ignorable characters, invisible formatting controls and purely numeric fact IDs that could change shape in storage.

Instance owners can preview and apply type activation, primary corrections, permanent secondary slugs and the release of manual exceptions. The private log records a reason, receipt, time, local UID and reversible changes. Reversal restores the latest primary changes and rule selection while preserving all former destinations. See the [operating guide](../../../app/manual/reader.md#reviewed-changes-and-history).

Confirming the current primary records an exception for that language alone. When projected offers differ, a manually supplied public title slug can still be added without including any restricted fact.

### Evidence and first arrivals

Without a matching proof the curated name stays unavailable and the ordinary path rules apply. A confirmed class in the cited opening can also be retained in the portable vocabulary so an installation without local patterns uses the same class.

The curated vocabulary can carry an English navigation name. For an already specific public type, only its exact title and type determine the name. A measured fact that the export cannot use must not influence it. For broad or generic records the name requires the same evidence as the reviewed class. A matching name takes precedence over acquired wording. Shared names retain their spelling. The mechanism changes neither the displayed title nor the knowledge text.

The [title replay](../../../app/tests/v1-naming-replay.py) runs the OS commissioning and delivery code on two disposable installations with different identifiers and opposite arrival orders. It substitutes writer and reader responses and the accepted text. It measures the wiring of reviewed decisions through the catalogue to reader and export, without estimating how often an independent writer will choose the correct class.

The [reviewed reductions](../../../app/manual/class-reductions.json) replace exact descriptive class proposals with a registered pair before independent judgement. They never rewrite a title or remove words from arbitrary types.

Corrections outside the naming evidence keep the reviewed terms if the sources and opening references remain identical. When identical texts arrive with competing terms, exchange reports the discrepancy and retains the branch decision. A matching curated binding takes priority over an acquired class.

For commissioned French titles, the writer can supply one pair of class labels and the established English navigation name. The proposal cites a passage of the opening. The subject check independently assesses identity, classification, necessity of qualifiers and usage. Its existing receipt retains the decision or lack of evidence. A missed criterion or a conflicting registered translation leaves the suggestion unused without rejecting the knowledge. The review instructions call for a classification authority and a rank for organisms. The software cannot establish the scientific validity of a passage by itself.

The exchange carries only approved navigation terms and the digest of the title and first 320 characters of the cited opening. The public projection must still match. A changed opening cannot inherit the original suggestion. Withdrawal removes it. No label creates a translated text or changes reader or export permissions. Existing reservations and administrative rules still apply. See [the naming checklist](../target/homonyms.md#discriminating-criteria-for-slug-review).

The first rule uses the public title and a specific type. A generic record can supply a literal one- or two-word French type from a cited opening definition of the named subject. A broad field or an inferred private classification does not suffice. A direct, documented and cited year or registry reference can distinguish identities. French communes require France and one concordant direct Insee code. No postal code or department substitutes for the code. A reader-only page can use its existing title and type. Facts or a lead used to extend a path must survive export. Long titles can use an independently reviewed short form for the exact public title and resolved type, or a single projected documented identity.short-name fact. A single named RFC uses its full standard number. Apart from recognized HTTP version labels, any other numeral or RFC mention rules out this shortcut. Local administrator formats and evidence checks take precedence. The allocator folds Latin diacritics and spells out plus and sharp. It shortens long French candidates by removing connecting words and declines candidates still above 64 characters. It preserves calendar paths and excludes competing offers and retained reservations.

The [offline exercise](../../../app/manual/reader.md#practice-without-a-running-instance) exposes the saved owners of primary slugs and aliases in both languages through the read-only lab command `paths`. It checks the instance owner and adds no reader endpoint. Actual redirects require a live reader.

The reader and exporter examine the same first line, within 320 characters. A later paragraph cannot change the result. An enabled installation can recognize a complete registered type phrase immediately following the named subject in a cited French definition. This also supplies its bilingual label. The opening clause rejects competing classes. The remainder of the same bounded line is checked conservatively for French alternative and correction markers, including a competing phrase introduced by ‘ou’ after punctuation such as a full stop. A bare negation in a separate sentence does not disqualify the opening assertion. The conservative checks may leave a valid definition pending. An appositive uppercase abbreviation after a qualifier is allowed. These syntactic safeguards still require inspection of the meaning before activation. Unrelated names, unsupported text and excluded facts cannot qualify a slug. [Fixture replay](../../../tools/dev/naming/README.md#offline-bilingual-replay) compares both orders per language.

An active rule resolves the first occurrence from its projected type, cited definition and direct documented facts. Activation separates pending IDs by cause from affected subjects. Preview details distinguish unknown type, missing or contradictory evidence and length. New overlong provisional slugs receive a bounded suffix. Existing claims persist.

Translation links use the target language's own projected registry. A non-exportable identity fact cannot split another subject's slug. With custom types active, generic labels outside the registered and built-in types remain usable with an unregistered-type diagnostic.

A translated fact alone can change the target-language slug. A provisional link on an enabled instance must not use a withheld year or relation, or generate an overlong alias. Existing long claims stay valid.

An exportable homonym chooser uses the reader's bounded primary slug and matching group metadata. Only visible members participate.

### Ownership, visibility and reversals

The active allocator resolves folded spelling collisions before filtering export. For distinct public titles sharing a candidate of up to 53 characters, it adds a ten-character digest of the normalized public title. Ties and unavailable claims stay unresolved. The former route remains with its original subject. The export projection reuses the visible subjects’ assigned addresses.

The former owner of a competing address is selected again only on current projection agreement. A reversal recognizes an intervening split by its exact public spelling suffix and the retained alias of the stored destination.

An alias on a subject with divergent projections requires a fact-free public destination as well as a public alias. A reversal cannot restore a destination containing a withheld fact when the projections disagree.

An existing primary with divergent projections that is not derivable from public labels is temporarily masked on read, including translation and redirect destinations, pending an owner correction. The stored owner is unchanged.

An unproved address keeps a readable fallback. A spelling match never establishes identity. The rule does not translate arbitrary aliases, reconcile inconsistent titles, decide subject types from descriptions in general or promise the editorial spelling of every suggested example. Existing aliases and homonym selectors keep their owner. See the [remaining requirements](../target/homonyms.md#independent-naming-across-instances).

## Invalid search

An invalid comparison returns HTML 400 with a short localized heading and the explanation in a paragraph at normal text size. The search field retains the expression, marks it invalid and references that paragraph. The user can correct and resubmit in the requested language. JSON search keeps the original 400 error object. Syntax hints describe valid input, even when the comparison has no matches. When the edition supplies matching examples, the list opens on a failed comparison. Other reader errors do not mark the query field invalid. Edition conflicts and unavailable services render their next action in a separate paragraph while retaining the complete JSON message. Once the search parameters pass validation, cursor errors and edition failures keep the query and regional language in the form. Switching languages preserves the query. Neither action carries over the cursor. An invalid search cursor also shows a separate restart instruction in HTML, including a direct link with no other parameters. Its API message stays unchanged. The canonical wiki redirect retains the cursor for validation at the destination. Reader search accepts exact decoded parameter names only. Repeated and normalized keys return 400. Invalid parameter shapes are never echoed. Restricted service errors omit reader scripts and styles.

## Language entry and missing pages

An unauthorized history page request in French or English returns a localized HTML 403 with no protected resources. The response conceals whether the subject exists. HEAD omits the body. The corresponding API denial remains JSON.

The router accepts anonymous GET and HEAD on `/fr`, `/fr/`, `/en` and `/en/`. A 302 sends the reader to the matching wiki home. Local legacy mode selects the corresponding language on `/reader/`. The path takes priority over Accept-Language. The redirect carries only an unambiguous nonempty scalar search `q` of up to 512 characters without ASCII control characters and a compatible region in `lang`. Repeated or normalized parameter names drop the query. Restricted error pages require no reader stylesheet or script. The destination still enforces the active reader policy.

An unknown extensionless web path returns a localized HTML 404 with home and search navigation. An explicit French or English prefix selects the language. Otherwise the fallback uses Accept-Language with English as the default. No requested address or private record is printed. HEAD responses have no body. API namespaces, readiness, media, missing file requests and unsupported methods retain their own responses. Run `python3 -IB app/tests/v1-reader.py --navigation` with installed dependencies and the [hosted checks](../../../app/hosting.md) on Apache.

## Markdown reading

Installation verifies all sixteen parts of the Markdown index and all reading copies. The individual reading path reuses the edition grant and reads just the directory and the selected part. A single reading looks up the digest for the last hexadecimal digit of the subject ID in `markdown/index.json`, then verifies the corresponding `markdown/index-X.json` before using its document metadata. The bilingual project article shares partition a. A missing, altered or misrouted part cannot authorize reading. The prior flat index can be restored with the previous application. The authoritative four-level paths and visible Markdown URLs are unchanged.

On a readable article or technical record, Markdown opens the formatted view. Append `/markdown` or `/markdown/raw` to an article address for the formatted or raw HTML view. Both use the same verified UTF-8 bytes from the [installed catalogue](../../../tools/dev/knowledge.md). The language label identifies the document even when the interface uses another language. The mode switch retains the search, regional language and optional positive `revision` number. Returning to Wiki opens the current article.

The formatted view renders headings, paragraphs, lists and approved local destinations. Repository destinations without an authorized web equivalent remain text. Raw shows escaped, selectable text including Markdown syntax. Neither view runs markup from the document or creates a new right to download, reuse or export. Normal wiki and technical views keep their existing controls.

The application checks the current subject, its retained versions and the visibility of the entire selected document under the edition's reading rules. Historical links require an available revision. When a correction replaces any previous evidence identifier, the generator omits the direct link to that archive. The current record still links to filtered history. The repository retains the original revision and all historical access checks apply. When a current file names a withheld revision, both modes are unavailable for that file. The ordinary article stays readable. No current article is in this case. The installer and hosted readiness probe check the reading copies against the delivered inventory. A restored directory is available on the next authorized read. A withheld relation, a partial projection, a divergent local article, an absent document or a digest mismatch hides the control and direct access returns HTTP 404. Malformed revision numbers return HTTP 400. Restricted deployments require reader access. See `app/tests/v1-wiki.py` and the browser journey in `tools/dev/tests/wiki.cjs`.

## Navigation

The mobile view uses a compact subject or keyword hint for the wiki search field. The accessible name remains descriptive in both languages. The browser check measures the text against the available input width at 320 pixels on the article and technical record.

A subject has an identity independent of its title, localized address or parent. GET /fr/wiki/omniscenda opens the seeded article. Append /technical for facts. Public reading is anonymous unless the deployment restricts access. Blank searches show the home page. Search results can match a passage and identify its containing article. A disambiguation page routes to subjects. It does not create an assertion.

The home page selects up to three readable subjects from the current edition, preferring different subject types. The project uses one slot when readable and appears in a separate panel. Suggested articles share the available width and stack on small screens. Its article, technical record and history links retain the requested regional language. Explore the catalogue renders only when the selection contains a non-project suggestion. Each section is named by its heading. Search and requests remain available on empty and project-only home pages. The bilingual fixtures in app/tests/v1-wiki.py cover these rendering and selection rules.

The account icon opens three full-width actions with named destinations and decorative icons. A single rule separates the heading from the actions. Each row supports hover, visible keyboard focus and a minimum 44-pixel target at standard sizing. The menu scrolls on short screens. Run `node tools/dev/tests/wiki.cjs --member-menu` for both languages, both themes, touch and keyboard checks at four widths.

The public wiki header exposes the member area, language menu and light theme switch. Opening the menu does not fetch private data or indicate a session. The destination checks the account. The wordmark reads OmniScenda. The project name, article title and canonical paths are unchanged.

Related subjects link to current, readable articles. A citation can include a separate link to the publisher. For a recognized address followed by a locator, the wiki shows the host and precise locator alongside the external link. The reader data retains the full address. Fact statuses are plain text. See app/tests/v1-wiki.py.

Read the authorized edition before resolving references. GET /api/reader/search accepts lang, q, limit and cursor. GET /api/reader/pages/{id} returns a page. The corresponding /export route accepts edition and optional node. Reuse permission is evaluated separately from reading. For a complete composed edition request /api/reader/package with Accept set to application/vnd.os.pages+json. An edition identifies one projection, use and language. Never combine fragments from incompatible revisions.

The reader preserves a related fact's target in the technical record only while that relation and its subject are visible. A comparison cannot attribute the value to the containing article. Partial extracts that omit relations withhold a facts group containing such a reference. The reader regression in app/tests/v1-reader.py checks both search routes and technical data before and after withdrawal.

## Page document

An article binds a subject through knowledge.record. A guide or disambiguation page is independent. A date or year can have a subject. Every document supplies schema_version, page_id, revision, purpose, title and ordered body. Keys are unique across the page. A revision preserves surviving keys. Localized text resolves per field.

| Node | Source or structure | Use |
|---|---|---|
| section, layout, separator | Children with a heading or a display flow, or a separator alone | Compose a hierarchy, columns, gallery or stack. |
| paragraph | text.localized, knowledge.field, knowledge.passage or pages.fragment | Introductory text or a referenced passage. |
| include_page | knowledge.related_page, pages.by_id or pages.fragment | Embed another page or its selected parts. |
| list | knowledge.related_collection or pages.title_group | Render a collection or route between namesakes. |
| figure | media.asset or knowledge.related_media | Resolve an asset by ID or by directed relation. |
| sections, facts, timeline | Corresponding knowledge source | Render a projection of the subject. |

For a biography included in the artist article, a node can explicitly request both title and body.

```json
{"key":"life","kind":"include_page","source":{"provider":"knowledge.related_page","relation":"biography","target_id":"life-record","page_role":"article"},"select":{"parts":["title","body"]}}
```

The example illustrates a node, not an installed record. The full document validator accepts up to 256 KiB, 512 nodes, 64 siblings and 12 levels. From app/ use `php bin/page-validate.php --input PAGE.json` with optional `--fixture FIXTURE.json`. This offline command needs file access only. Exit 0 means resolved, 1 invalid input and 2 unresolved references. See [composition operations](../../../app/manual/composition.md) for proposal revision and media handling.

## Dates and significance

Use YYYY-MM-DD for complete dates and YYYY for years. Distinguish chronological precision, factual confidence and prominence. A timeline groups dated facts within its scope. It need not expose every known fact as a highlight.

Assess significance against named reference events in the same scope. Record breadth, persistence, magnitude of change and independent retrospective recognition, including contrary evidence and the assessment date. Mark unknown persistence provisional. A birth can lead a biography without leading a global calendar. Popularity and repetition alone do not establish impact.

## Article addresses and source scope

The catalogue keeps separators in display titles such as HTTP/3. Address allocation converts separators into hyphens, preserves prior claims and reserves calendar paths. A title without any usable words still receives a distinct article path. Follow the URL from a fresh search. See app/tests/v1-paths.py.

The repository delivery revision uses schema-compatible ASCII identifiers for disambiguation pages. The bilingual route test covers a reserved local homonym, its chooser and old alias alongside the home and project pages. A long or accented address can keep its full slug and use a deterministic 38-character identifier. Existing valid group identifiers are reused with their reserved paths. The path registry maps previously stored invalid identifiers to their replacements while retaining canonical paths and aliases. The French and English fixtures in app/tests/v1-paths.py resolve the bundled United States Bill of Rights article and its local namesake in the same edition as an unrelated article.

Resolved inclusions preserve direct ancestry even when original link display is off. An optional inclusion that loses a required passage disappears along with its citations and credits. Independent parent text remains available. A required inclusion still enforces the missing-content error. Resolution budgets and cycle checks continue to apply. See app/tests/v1-pages.py.

Source details and backlinks use resolved readable pages in this edition, including authorized technical-only citations. A backlink names the page revision. A citation identifier uses the underlying subject revision. Source references use the translated label language for facts, with an ordered factLanguages list for mixed languages. See app/tests/v1-reader.py and v1-wiki.py.

## Offline use

A reviewed composition that becomes unavailable has no generated replacement extract. R05 refuses the unavailable selection with 404. R13 reports an unavailable prior export and advises stopping use for review. Ordinary extracts still require their own authorization.

From app/ run `python3 -B bin/reuse.py RECORD.json` to check a record and its quotation. Add `--collection DIR` to compare with local records. Run `python3 -B bin/page-package.py PACKAGE.json --render` for a portable composed page. Both require local file access only. Verification cannot restore omitted credits or grant permission to republish. Keep the edition, source references and rights alongside any extract.

The repository delivery revision was checked on a fresh instance and an upgrade from a953c7d. The French query “montagnes de plus de 4 000 m” returns Denali and Mont Whitney. Comparison links display an edition once when it is already present at the end of the source title. All 11 displayed search examples in each language returned multiple hits. The browser check follows the home suggestions by keyboard at 320, 390 and 1440 pixels and checks the panel in both themes. These observations refer to the unmodified installation, before any local decisions.

## Verified reader boundaries

The wiki searches authorized pages. A directly matching passage ranks ahead of its inclusion in a parent. Matching context can identify a parent without exposing internal validation records. The [comparison guide](../../../app/manual/wiki.md) defines 34 syntax candidates per language. The wiki evaluates them against the active permitted edition. Each suggested query returns at least one result and at least four in five return two or more. A singleton may add a new subject category. Empty and ambiguous queries never appear as suggestions. The guide disappears if no set qualifies. Ordinary text search and manually entered comparisons remain available. See app/tests/v1-wiki.py and tools/dev/tests/wiki.cjs.  Ordinary text lookup retains its existing ranking. The page cursor binds ordinary query text or the normalized comparison, language, limit and edition. Equivalent thresholds share a comparison binding. Both reader APIs bind the effective comparison date, using the current UTC day when the request omits a date. A changed public citation identity changes the reader edition, including the paired export. Restart on a rejected cursor after an upgrade or day change.

### Comparing measurements

The second revisions of Lake Tahoe and Willis Tower mark the rounded technical values as approximate in agreement with their leads. The [USGS description](https://www.usgs.gov/media/images/lake-tahoe-hydro-mapper) reports 1,645 feet and the [tower announcement](https://www.willistower.com/news/iconic-willis-tower-becomes-largest-building-in-the-u-s-to-earn-leed) gives 1,450 feet. At 0.3048 metres per foot these are approximately 501 m and 442 m. They remain searchable by name and are excluded from strict comparisons. Prior revisions stay available under the ordinary history policy.

English and French thresholds accept millimetres, centimetres, metres and kilometres in words or standard abbreviated form. Decimal digit shifts retain exact strict and inclusive bounds. Invalid bridge queries give separate length and height examples. An ambiguous bridge threshold keeps the value and cutoff for each offered interpretation. The rules for admissible measured facts are unchanged.

A local development sample searched for “montagnes de plus de 4 000 m” via the PHP history bridge on a prepared instance, with one cold call and nine warm calls. At 80 and 104 bundled subjects, the warm medians were 146.9 ms and 150.1 ms respectively. The cold calls took 234.9 ms and 249.4 ms. This small sample does not predict production latency.

The [additional evidence review](../../../app/manual/measurements.md) retains all eight exclusions in the original comparison set. The reasons and additional source links distinguish corroboration from a replacement measurement.

The wiki, GET /api/reader/search and R01 accept comparisons for nine subject groups. The [wiki guide](../../../app/manual/wiki.md) documents 34 sample queries per language. A recognized subject and operator select measurement search. Match the exact public type and direct, referenced facts of that subject in the authorized projection. Traverse sections and layouts only. A matching included subject does not make a parent a match. Height, elevation, length, maximum depth and volumetric mean radius use explicit localized labels and units. Current monument height requires a recorded start. An original height can have its own date. Other measurements can be undated unless a date was requested. Compare the recorded precision of year, month or day against the cutoff. Exclude missing units, references to another target, unknown, disputed, conflicting, incomparable or future values. The supported grammar and exact decimal conversions are covered by app/tests/v1-comparisons.py.

A planet comparison requires the full property name in English or French. A diameter, equatorial radius, moon or dwarf planet cannot qualify. Only direct facts with authorized citations are eligible. On unambiguous comparisons, comparisonExplanations lists up to twenty excluded statements with a reason, references, original label and value, date precision and article anchor. It reports truncation separately. Explicit attribution alone implies no disagreement. Approximation, disagreement and missing or out-of-range dates are distinct reasons. The same explanations appear across pages independently of the threshold. They have no effect on hits, totals or cursors.

A bridge query without a property returns two choices. An unambiguous comparison reports whether any eligible measurement was available, even when no value met the threshold. Results include the original value and label, normalized metres, language, effective start where available, public source references and parent paths. The source edition is the public reader identity where known. Paths are bounded and can be marked incomplete. See the [API guide](../../../app/manual/reader.md) and app/tests/v1-reader.py. The optional fields are additive. No article conversion, reindex or additional permission is required.

Measurement hits and the evidence of excluded statements can carry an optional `conditions` object in the reader API and R01. It carries the precision of `validFrom` as `datePrecision` (year, month or day), `qualifiers`, and `heightConvention` when the label of the fact includes the antenna. Every condition comes from the measured fact by the same rule for every knowledge. The code names no knowledge, paragraph or edition. A condition described only in the prose stays in the knowledge itself and is not repeated in a comparison. The wiki displays the conditions in the interface language. Only the direct fact and the existing date rules determine eligibility and cutoff behavior. See app/tests/v1-wiki.py.

Knowledge fields select reviewed language variants independently within French and English, including regional requests. A fallback retains the subject identity. Composed documents use the base language. Address allocation uses localized names and contextual qualifiers for namesakes, with reserved date and year routes. Registered aliases can redirect to a canonical address.

C02 compares the previous template, local document and proposed template by stable key. It reports conflicts and preserves compatible local edits. Application requires the draft owner's authority, the current revision and preview digest. Invalid cycles and unsupported required features fail validation. A missing required dependency withholds the composition. See app/tests/v1-composition.py and the [composition guide](../../../app/manual/composition.md).

R13 rechecks a known export under the current rights. An export check covers the selected record only. Track broader invalidation in the [oversight target](../target/decisions.md).

A malformed monument comparison returns HTTP 400. The wiki keeps the input and regional language for correction. The API returns an error object. Future measurements are excluded. A competing disputed measurement prevents comparison even if its value is expressed as a range. A numeric fact uses its stored JSON precision, expanding exponent notation to decimal digits before comparison. The returned language identifies the selected label. A numbered title such as “Bridge over 42nd Street” stays a text search. The edition includes inherited bodies on readable articles without replacement compositions. Changing one invalidates old cursors and export links with HTTP 409. An earlier revision marks the current title with its own language. History identifies the displayed revision with bold, non-interactive text and aria-current. Other revisions remain links. The current label stays with the latest revision. See app/tests/v1-reader.py. History marks language changes in the preview when available. Source detail displays recognized common permitted uses from the authorized projection. See app/tests/v1-wiki.py and the browser checks.

[Investigation evidence](../../../notes/history/evidence.md#current-wiki).
