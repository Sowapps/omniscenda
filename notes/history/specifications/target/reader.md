# Reading, relations and reuse

**Target** · Proposed changes

## What readers find

Extend the local subject search to highlight the matching passage and show the relationship and full entry path of every subarticle. A match in a permitted detail, such as “cinq disques”, should open its subject, the Selma mobile, with the matching section in context.

For R01, R02 and R04, assign stable subject identity and distinguish article content, supporting statements and operational evidence at intake. Resolve older ambiguous records before exposing them. Apply eligibility before indexing, ranking, counts, links and exports, even for an authenticated operator using ordinary reading mode. Retain the Selma export check in private test evidence. A title filter would hide legitimate subjects and fail on renamed controls.

Provide clearly marked stubs for thin evidence and an explicit path from the operational acquisition queue into a reviewed article. Never fill gaps with invented history. A separate search across assertions or citations remains optional.

Acceptance requires both a sparse case and a substantive article. In the Selma demo, search by name or by “cinq disques” returns one subject. The operational control is absent even in backlinks and counts. On a familiar topic with enough permitted material, verify a definition, context, multiple sourced sections, a link to another genuine subject and return navigation. Correct a supporting fact and check both views and export against the same revision.

### Representative reading example

Extend the Eiffel Tower example with explicit statements of how each source supports or contradicts another. Documents from the same operator can have different purposes without constituting independent corroboration.

### Connected knowledge beyond a hierarchy

A subject can belong to several contexts. For R01, R02, R04 and R08, distinguish a concept, an instance, a part, a dated event and a thematic article. Each substantive relationship needs a direction, a meaning, supporting evidence, applicable dates where known and a revision. Compute reverse navigation under the same visibility rules. Use the entry path for the breadcrumb. Preserve identity across paths, limit traversal and avoid duplicate hits or cycles.

| Reader journey | What the system must preserve |
| --- | --- |
| Monument → Eiffel Tower → history of the Eiffel Tower → antenna installation | The concept describes monuments generally. A sourced timeline explains how this particular monument changed. The 2022 event can also appear on the antenna page. Keep editorial revision history separate. |
| Lift → Edoux lift ← lifts of the Eiffel Tower | The general technical concept and the equipment group both lead to one apparatus. Its piston stroke belongs to that apparatus. The concept can list other examples. |
| Person → biography → event → project | A biography can be found, cited and revised as knowledge. The person page can summarize it. Keep a person's role in a project distinct from authorship of every component. |
| Artist → discography → release → recording → work | Distinguish the artist's role, a work, a recorded performance and releases containing it. Reissues must not create duplicate recordings. A selected discography states its coverage and sources. |

Offer relevant sections when supported. A short summary can lead to a dedicated article with its own stable ID, references, language variants and revision. Reuse shared events and relationships across summaries, detailed views and exports. A correction or withdrawal must propagate without erasing independently supported facts. A relation alone cannot authorize an article or expose a withheld neighbour. Test a new subject in another domain without adding a subject-specific template or empty headings.

### Later structured search

The founder deferred `monument >300m` beyond this release. Proposed interpretation for R01, subject to a visible height definition, is a monument category and total height strictly above 300 metres at the selected date. Normalize compatible units. Show the matched value, measurement scope, date and source. Exclude equality, unknown measurements and numbers attached only to components or plans. A 330 m tower including its antenna qualifies for that definition in March 2022. The 6 m antenna, 300 m design brief and 81 m piston stroke do not. Keep syntax, filters and category selection open. Never infer a structural height from an overall height.

## Scope and independent retrieval

R02, R04 and R08 should preserve the exact subject and granularity, claim status, effective dates when known, recorded revision and competing interpretations. Selecting a component must not silently expand a claim to its parent. An absent value can mean unknown, withheld or outside the selected scope. Keep these cases distinguishable without disclosing protected information.

For R05 and R12, the target covers both an authorized full release and a bounded selection. Include release ID, selection, dependency scope, revisions, permitted evidence, omissions, use conditions and a verifiable inventory. Check that a separate client can reconstruct the selection without the original application. Rebuild indexes from the release and compare visible IDs, revisions and citations across CLI and HTTP. Never claim complete coverage from a partial response.


Include language, snapshot, access scope and revision in any future cache selection. Public releases and incremental distribution need a capacity and rights review.

## Localized text

Design proposal derived from the [multilingual study](../../research/w02-access/multilingual-access.md) and [retrieval design](../../research/w03-scope/functional-scope.md#retrieval-and-use). A knowledge ID and revision can have several language variants **per translatable field**. The project keeps an English reference. The original source may be in any language. A translation does not create another knowledge item.

- Input includes knowledge ID, revision, field, requested language and visibility scope. Use BCP 47 tags such as `en`, `de`, `fr` and `fr-CA`. Store a regional variant only when needed. Each text has its language, source revision, origin, review status and attribution. Translate descriptions and titles independently. Keep identifiers, values and original quotations intact. Present any translated quotation separately.
- Prefer an eligible exact variant, then a compatible general language, then the reference when allowed. For example, `fr-CA` may use `fr` for general prose. Do not silently substitute a different jurisdiction or script. Mark unavailable text explicitly. Keep interface locale independent of content language.
- Return the text, requested and resolved languages, reason for fallback, revision and translation status. Render fallback and machine-generated status visibly. For a corrected source invalidate affected derivatives and suppress withdrawn material across search, exports and caches. Preserve the existing string response for older clients until a versioned contract is agreed.

Example for one record at revision 7. A request for `description` in `fr-CA` resolves to the reviewed Canadian variant if present. With only `en`, `de` and `fr` available, a compatible description resolves to `fr`. The client receives both language tags. The reference title can independently resolve to `en`. An original German quotation remains in German. A correction at revision 8 must never silently reuse the old translation as current.
