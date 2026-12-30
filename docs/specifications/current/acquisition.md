# Acquisition and decisions

## Diagnosing a writing

The [supervisor command](../../../scripts/dev/README.md#diagnose-acquisitions) joins the authorized schedule projection to the private study receipts. It reports measured values, safe reason codes, unresolved technical interruptions and saved progress, without invoking a client or restarting work. An older missing reason is unknown even if the last research counter equals a former ceiling.

An agent can check and repair a draft after passing the research objective. A repeated identical query receives advice to reuse results. The existing document, transport, permission, evidence and time limits still apply. A later authorized attempt can reuse addresses opened in a failed draft as leads only. It must open and verify the evidence again. A settled draft and independent opinions are reused only on the same candidate.

## Granularity before automatic writing

The [performance rehearsal](../../../tools/dev/checks/operations.py) prepares the browsing pages of the synthetic baseline before testing incremental exchange. It reports the initial Markdown population separately and checks its changed paths. The current catalogue, limits and measured operations are unchanged.

The receiver and remote are both copied after the withdrawal trial. The actual send must report one knowledge or the rehearsal fails.

The title worker checks the initial allowance before choosing a subject. Both discovery stages keep measured tokens and a separate accounting total for confirmed dispatches without a reading, including failures. An implicit completion first resumes a pending reading of its just-delivered edition. A scheduled completion keeps the explicit request identity.

For non-web Codex turns an early notification from the isolated thread establishes usage even on loss of the start reply. The worker checks for a conflicting identifier before validating the item list in a start reply or a turn notification. A conflict invalidates the attribution. No early notification is accepted as an editorial answer.

The [title worker](../../../app/bin/title_acquisition.py) asks for a private outline before the first draft of a new title or a completion. This includes writings opened for unanswered points. A covered question has no writing. Work already drafted without an outline keeps its mandate. The [scope agent](../../../app/bin/v1_granularity.py) shares the common discovery questions and representation choices with draft discovery. A study keeps its answers and distinct proposals in `outline.json`. The author receives them as research leads alongside the requested point. The point does not define the whole subject.

The scope reading also looks for omissions in the final supported passages. An additional term must occur in the cited passage. These leads stay open in the [private inventory](../../../app/manual/references.md). No count by itself approves a factual statement or launches writing.

Before delivery a fresh reader checks the proposals against the accepted edition. Only an exact excerpt of a referenced part and an affirmative opinion can support a finding. The candidate must be unambiguous and distinct from the subject. A private target includes its edition. Missing subjects remain proposals. The private `outline-review.json` binds the results to the text and candidates. An interrupted or unaffordable reading leaves pending findings without targets. A delivery retry reuses unchanged decisions. This is a snapshot with no background scheduling, automatic public relation or separate publication. A later catalogue change alone does not reopen delivered work.

The [isolated tests](../../../app/tests/v1-granularity.py) cover creation order, non-evidence, ambiguous identity, conflicting scope and retry. The [exchange rehearsal](../../../app/tests/v1-exchange-rehearsal.py) exercises transfer to the author and delivery with a relation left open.

The reader distinguishes direct support from an example about one component or subtype. An existing target requires a second exact excerpt from its own introduction. The worker reserves the editorial estimate before dispatch, including room for the first draft at planning time. This is a preflight estimate. The client reports actual usage after the turn. Only a settled review is reused on retry. An explicit retry of the same delivered study can finish a pending reading against the unchanged edition without rewriting it.

## Live incident delivery

The dedicated investigation CLI records technical exceptions, incomplete reports, incomplete inspections and repeated invalid responses in an owner-only outbox. The two recipients have separate acknowledgments. Unacknowledged items persist through recovery. Delivery requires a supervisor transport and a configured operator channel. A local event alone is not delivery. A write failure during error handling retains the original error with a supervisor fallback notice. The FORGE supervisor checks available resources between authorized calls. This does not install a background service on another host.

## Correction measurement

Separate earlier author and opinion costs from new calls on a resumed investigation. The cumulative limit includes every previous editorial attempt except a proven pre-dispatch failure. Repeated corrections use the [consolidated review](decisions.md#consolidated-editorial-follow-up) and require new approval of the complete revision. A supervisor allocating a shared budget must account for all simultaneous reservations. No unused allowance is an instruction to spend it.

## Single-command revision

Since 27 December 2026 this command is closed: OS acquires [by title through its own process](exchange.md#acquiring-by-title). What follows describes the shared code that it used.

`python3 -IB scripts/dev/revise.py "Title"` finds the current published edition, prepares a dedicated instance, runs the live author and both opinions, then synchronizes the approved edition, checks the reader and merges through develop into main. The instance, its ledger and the progress stay private under app/var and local/state/revisions. The edition is an addition: the earlier text and its evidence remain unchanged. An error noticed in the earlier text is listed among the facts to complete, not corrected by this path. A new edition also drops its illustration, since a caption can become false beside another text. `scripts/dev/illustrate.py` has an independent reader look at each one again. The reader answers with numbers only: the image stays or not, and which sentences of the caption remain true. A program binds the same image and the same words to the exact edition. An illustration refused waits, and the command says why. `revise.py` does it for each edition, then `scripts/dev/losses.py` compares the edition with the one a reader has now. A measure, a link, a source, an address, a figure of the text or an illustration that would disappear stops the delivery, with its name. The same comparison with the public version comes before each release. When an earlier edition held a statement whose figure the current one no longer gives anywhere, the next run hands it to the writer and to every reader as a lead with its addresses, in the storage of the study: the application never reads the operator workspace. The writer states it again from a source opened now, corrects it, or says in the limits why no source supports it. A refusal before the first draft is reported with its own reason.

`--new` creates a planned subject. The [programme](../../../app/catalogue/subjects.tsv) holds 1,022 of them, with biology and bioinformatics. Six topics for food, illnesses, lakes and landscapes hold no planned subject yet, and [placements](../../../app/catalogue/placements.tsv) gives each group its domain and topic, with their names. A subject is refused when it is outside the programme or already published, also under a title that differs only by a qualifier in the same domain, such as Mercure and Mercure (planète). Medical subjects keep the clinical rules and their second reader. `scripts/dev/acquire.py --titles` takes the named subjects, with Claude alone. It chooses the next missing ones by itself, one of each group in turn, only when the operator sets `OS_ACQUIRE_NEXT=1`, and gives Codex no more places than `OS_ACQUIRE_CODEX` grants, none by default. A refused subject is noted with its reason and tried once more at the end. It never holds the others. A stop or a cut leaves the list in place. It waits only for a full window of a client, or for a run that a killed chain left at work.

From prompt version 15 on, the writer and the readers are told that what proves a statement depends on the subject. Two independent works, one of them direct, stay the rule of the program. Outside science and health a serious site for the general public is enough, and rule R6 asks why each source is convincing. Rule R2 welcomes an unsettled hypothesis or theory that is presented as one with who holds it. A reading already begun keeps its former wording. When the program sends a first text back, the control of the last attempt also reads how the earlier attempts reached each address, and takes no passage from them.

The live title path gives acquisition fifteen minutes, including source discovery, writing and all independent opinions. Delivery has a separate two-minute budget for its optional checks. Queueing and synchronization do not reduce acquisition time. The deadline bounds the next turn. OS supplies measured use and remaining allowance, accounting conservatively for missing charges. An unusually costly previous correction or reading is guidance, not the minimum for all subsequent work. The allowance is 1.5 million tokens for every subject, clinical or not. `--tokens` gives another total that the operator granted, up to 3 million. It starts with the first draft, counts the earlier interrupted instances of the same revision, and counts 250,000 tokens for a sent turn whose measure was lost. A first draft interrupted before its answer cannot be resumed, so the same command starts a new instance and counts the lost one. An instance works under a mandate of six hours. When it has expired and a text is written, the same command renews it for the same subject and limits with the [renewal procedure](../../../app/manual/investigate.md). The application freezes the client of a study and refuses to publish it with another one, so the command goes on with the client that began the text and says so. If OS refuses because a turn is not settled, a new instance starts and the output says so. The same happens when a publication was cut before its receipt: it is never replayed and stays for inspection. When only the repair of a complete first text was interrupted, OS goes back to that text. Two corrections count as the same text only when the author sent exactly the same changes for the same reason. A run stopped for another cause goes on. Such a repair returns only the changed parts, like any later correction, and the attempts made for the first text still count. The cited passages of one work can reach 65,536 bytes at every step up to publication, and those of one job 640 KiB, which covers the ten works an author may open. Delivery runs one article at a time. Between main and develop it accepts only the catalogue files of that article, the shared indexes and the two acquisition markers, and a resumed delivery promotes only the exact tree that passed the reader checks. A check that does not finish is a failure. An edition accepted in time but merged after the limit is reported as late.

The application and the reader apply one rule to the address of a source: a public host name, the standard port, plain or percent-encoded characters and one fragment at most. An encoded apostrophe is accepted. An address with an encoded control character, quotation mark, percent sign, angle bracket, backslash or backquote is shown without a link.

The run keeps the pages it opened in memory. Every role receives the same edition, recorded as its own inspection with the same passage receipts. Web prose is never stored. One thread per publisher preserves request pacing. A cited work that can no longer be opened as it was read goes back to the author before any opinion. A correction names the lead, sections and sources that change. OS builds the complete candidate from them, keeps the raw answer in the private ledger and returns an impossible change to its author. The title and publication year of a cited work are not treated as missing figures.

### Clinical continuation

`--group medecine/topic` publishes a clinical subject that has no article yet, from its stopped private study. A title already in the catalogue or a study commissioned neither for health nor as a general subject is refused. A general commission, such as the European Society of Cardiology, receives every clinical rule. The operator's scope and facets are given to the three roles. A later revision of an article filed under medicine keeps the same rules. The instance records the leads once, before the first draft, and refuses another dossier afterwards. A definite answer of the open archive, absent, not reusable or without a license, ends the attempt. The second Europe PMC address serves after any other failure of the archive. A public site gets 5 seconds per exchange and 10 in all. When it does not answer, OS leaves it alone during the run and the author takes another source. A page that moved to another site is followed once, under the rules of that site, and stays a confirmed source since the first site named the second. `max-snippet:-1` means no limit and does not exclude a page. The sites of `app/config/refusing-sites.txt` never answered an automated reader: the writer knows them and OS does not ask them, except for a work already cited. With the passages of a study, `os_read` gives the year of its first publication and its journal, as the archive states them, so that the text names and dates it at once. The program accepts that year only in a part that cites the study. A web page gets no year from OS. Before, 93 of 461 requests of the readers asked for a date or a name, and 58 visits to PubMed to find them had all failed. An address of PubMed Central or arXiv leads to the same work in the open archive or on ar5iv. A first writer is asked to research in three exchanges. On Claude, which tells its exchanges, once it holds four works, a later request is refused and it writes. On 26 December 2026 half of 1,889 readings had failed. The two archives of studies follow the same rule after two lost exchanges in a row. The only exception is one more round, for the works already cited, and never after the site asked to slow down. A page that OS did not ask for is not an attempt to find a missing fact. For a clinical subject, `os_read` and the request of both opinions mark each work `recognized` or `other` from the list in `app/bin/v1_clinical.py`. Another source is accepted and never sent back for that reason. The text needs at least one recognized work, and a clinical value never rests on another source alone. Requests recorded before version 9 keep their wording. A lookalike domain is not recognized. Every figure must already occur in the cited passages. The roles receive the additional rules on conduct, attribution and personal advice. The former multi-turn campaign and its records stay readable and unchanged. The recovery check compares the branch with the main edition it starts from, and refuses any published record that vanished or moved back. No number of records is fixed. The catalogue check separately verifies every listed record and its history.

## Title-only live creation

OS reserves an explicit cumulative editorial allowance separately from the initial author call. Without it the manuscript stays private. One editorial request permits the next required step. On an invalid draft the writer can correct it immediately. With no remaining slot for a new review, the revised draft waits under review-pending. An objection returns to the author. Two favorable decisions must apply to the same candidate. Earlier calls count on every resume. If material objections remain or validation cannot finish, the candidate stays pending. OS records per-role research and costs. On correction, previously unselected passages from a new read of the same URL, content digest and license are verified separately. A wider selection requires a new evidence registration. The ten-document discovery limit cannot suppress a later read of a citation assigned from the manuscript. The per-turn tool budget and evidence verification still apply. Automatic evidence checks do not decide editorial merit.

The audit action reassesses a previously published autonomous creation in its original dedicated instance. OS matches the actual article, text, citations, revision and decision to the initial receipt. Unchanged approval updates the private audit only. An approved revision uses the ordinary correction decision and retains the article identity and history. No manual replacement or implicit retry is permitted.

Dispatch without preselection. The optional connectivity probe measures one literature service and never supplies results to the writer. An outage there has no bearing on the author's ability to open other public sources. Preview is offline.

OS checkpoints the permitted portion of each read and binds the returned answer to the tool log and evidence before selection. Resume selection from that checkpoint without another model or network call. Selection atomically replaces transient material with cited passages and a bound digest. With a settled initial response and recorded reads, a writing error such as a missing source assessment goes back to the author. The failed response and charge stay in the ledger. The replacement establishes its own evidence before a fresh assessment. A changed receipt or uncertain dispatch requires technical reconciliation. New web receipts identify editions by content digest, including distinct results from the same query endpoint. The original origin calculation still verifies older receipts.

Normal `run` now dispatches the same author for a new dedicated general title with a budget of one and no routed brief or amendment. Published retries return the previous decision. Multiple-request, routed and clinical workflows remain separate. The [creation pilot](../target/acquisition.md#title-only-creation-in-one-author-turn) starts in a fresh dedicated general investigation at revision zero. The public title is the sole subject input to the live author. The agent discovers documents and chooses passages. OS checks the title for duplicates at commissioning and publication, binds the response to the empty starting state and generates the permanent article identity. The normal publication, reader, diagnostics and handoff interfaces remain in use. The private commission ID never serves as a public article ID.

## Live research by the author

Report whether the edition was published and whether an independent editorial audit is pending separately. Count observed index responses including empty results separately from failures with no response. Topic-prefixed terms use the author's subject phrase and alternative keywords. Reuse an index session only within its original time, byte and pacing limits. Failed reads count against the action budget only. Show distinct document reads, retained editions and open research limits without counting automated checks as human or model opinions.

Keep numerical bibliography markers separate from measurements in JATS prose. For an earlier flat reading, restore only those boundaries from the same document digest and paragraph locator. Exclude the markers from numerical evidence. A paired interval in calibrated thousands of years can support the exact French interval in years. Match both endpoints in one passage with decimal arithmetic on a comparison copy. Other numbers still need direct support. Preserve the author response and original receipts.

The [one-turn research pilot](../target/acquisition.md#autonomous-research-and-writing) also enriches a pinned general French article. OS supplies its public edition without prepared notes. The author independently submits public HTML addresses and PMC identifiers to `os_read`. The author may use native web discovery and can query Europe PMC with a public phrase via `os_search`. Neither is mandatory. OS pins DNS to a screened public address for direct reads, verifies TLS and publisher access rules, and restricts redirects to the same host. Private receipts bind the source choice, edition, passage IDs, assessment and response. For public HTML only the locators, digests and numerical observations accompany the original factual prose. Licensed archive excerpts remain private. Counts and checks do not prove editorial accuracy or independence. See the [operator procedure](../../../app/manual/investigate.md#live-research-pilot).

## Critical review inside the writing turn

The writer of a first text, and of a correction that answers requests, receives the [rules](../../../app/manual/editorial-rules.md) and the [self-review](../../../app/skills/self-review/SKILL.md), a plain text supplied by OS to every client. A pending step keeps the text it was given.

A first writer receives up to 8,000 bytes of each page it opens. A later turn receives the cited passages whole with 2,500 bytes around them, and 5,000 bytes of any other work it opens. The best passage of a page is kept up to 10,500 bytes, even beyond these shares. A reader receives up to 65,536 bytes of cited passages of one work, the limit of a publication. A page read again from memory was not asked again: OS confirms its address by the move noted at the first reading of the run, whichever role opened it, or in the record of the text, for the same bytes.

The desk of a writer also serves `os_check`, on Codex and Claude alike. It takes the draft in the form of the final answer, with the weaknesses the writer found. A first writer then repairs the text of a part with `os_repair`, sending only the parts that change. Any other defect needs the draft again. A deferred fact without two real attempts becomes a limit by program, in the words of the author, in a draft and in the final answer alike. The writer is told, and the article stays as it is. A program first checks that the cited passages and works can be used, and returns that defect alone. It then returns every defect of figure, deferred fact, reliability and structure together, and names a request said to be done whose place did not change. Nothing is recorded as evidence. Three checks per turn, apart from searches and reads. An unusable draft or an internal failure returns a message and never ends the turn. The settled answer passes these checks again, except the notice about an unchanged place, which only advises the writer. So a client without tools loses only the early warning. The private ledger keeps each check in `selfChecks`.

From version 13 a writer closes its turn with `checked`, the name of a draft it submitted, and leaves the other fields empty. OS keeps that draft word for word, then checks it as any answer. A full answer always replaces a draft. When a draft is named, anything else left in the fields is ignored unless it is a new text. An entirely empty answer keeps the last draft submitted. On Claude, OS stops the turn itself as soon as a draft has no defect and no notice, and records the measured charge. The writer would otherwise send its whole context once more, 40,000 to 70,000 tokens, only to name the draft. On 26 December 2026, 255 of 278 writing turns ended that way. Codex still closes with the name.

A unit conversion in parentheses right after the figure of the source, as « 300 pieds (91 m) », is the only calculation allowed. A program verifies it for lengths, areas, volumes, speeds and short tons. The figure must be the exact value rounded at a digit it shows. Any other wording, bounds, compound measures, fractions, ranges and qualified units are refused. The source figure is still required in a cited passage. Units with two meanings, the pound and the mile written « mille », are left out.

Figures are read passage by passage. Joined passages had turned neighbouring figures into one number: 17 of 47 figures refused on 25 and 26 December 2026 were in a cited passage. Tests in app/tests/v1-agent-research.py and v1-rules.py.

## Author-led enrichment in one additional call

The owner can explicitly commission a dedicated general enrichment at the final independently assessed checkpoint with one remaining request. The application sends the assigned author the approved original, the collected notes with their limits, the research findings and local passage identifiers. The author compares the material and writes the addition in one structured request. No extra web search is commissioned in this step. OS resolves the citations to current evidence, checks the exact source projections, looks for shared vocabulary and numerical support and validates the bound revision and structure. These checks are mechanical, not independent factual judgments by other models. The application keeps distinct reviewer and validator decisions labelled as automatic and marks the edition for later audit. It does not assert resolution of the original broader checklist. Earlier costs remain charged. See the [operator procedure](../../../app/manual/investigate.md#single-call-enrichment).

## Actionable references

The assessor sees up to 32 unvisited citation candidates from the same ranking as the bibliography worker. It is instructed to separate document needs from eligible addresses. The collector checks any supplied address again. Older prose entries are still parsed for embedded URLs. At least two terms from the same document request or legacy prose lead can prioritize a local link. URL terms are excluded from this bonus. No extra question or evidence match is inferred. Private diagnostics count entries without an address, distinct eligible links, untried links, attempts without a document at that address and opened addresses.

## Review scope over time

For a repeated question the independent evidence assessor receives its last classification without the old source indices and is asked to justify any change against the commission and safety obligations. The private diagnosis compares exact question strings. The comparison is unknown for an unmatched question. A scope change is a finding for review and cannot provide clearance.

## Original studies during public revision

A dedicated enrichment with a pinned original, editorial findings and pending research reuses the bounded literature search and complementary selection of routed studies. The public catalogue title supplies the search terms through the existing translation rules. Unrouted creation and unapproved originals cannot trigger this lookup. The private dossier keeps its original identity.

## Targeting an open finding

The bibliography reader ranks new links by subject terms and specific wording of unresolved findings. It interleaves publishers. During correction, previously discovered addresses not yet supplied to a role precede those already supplied. The ranking uses document titles and paths with a stable tie break. The worker remembers where the current discovery pass started in the consultation log, so a forecast does not demote its own new links. A new assessment, pending list, linked set or model attempt starts a new pass. All selected pages are fetched again. Matching considers both the title and public translation. A multiword subject needs two matching terms from one name. Previously cited material remains available for rechecking even without a match.

The [private index](../../../app/manual/investigate.md#diagnosing-stalled-work) and the evidence correction use the same paragraph selection. The index reports candidate positions by document address digest, zero-based question number and count. The model receives the actual passages and possible positions. Matches cannot change evidence decisions, role opinions or publication state.

## Finding the cause of an incomplete acquisition

The private [investigation worker](../../../app/manual/investigate.md#diagnosing-stalled-work) separates publisher access, excerpts supplied to successful turns, retained notes and independent coverage by question. Historical counts of references remain compatible. The Office shows retained references and distinct writer, reviewer and validator counts on the current draft. Unobserved opinions remain pending. A reference does not certify coverage.

When a publisher index is missing, the collector can follow two public directory links within its original host and time allowance. It deduplicates equivalent root addresses and prioritizes specific outstanding findings. When older citations fill a publisher batch, up to four previously untried reviewer links enter the same bounded follow-up as rechecked citations. A separate live prospect request accepts only observed links and sends eligible ones through the normal reader. Previous refusals remain recorded.

The independent evidence review on a correction distinguishes supported explanations, documented limits, partial answers, omissions, conflicts, rights and optional extensions. It receives the objections and positions of changed notes. Writers and readers reassess each core question against the current references. Reporting a limit never supplies an automatic approval.

A closed request for further research can stage a two-turn evidence correction independently of the three-role campaign. A cleared result with insufficient remaining capacity remains held. The same terminal assessment can resume after explicit allocation without another source review. No ceiling changes automatically.

## Registration after further research

For identical title, edition, locator and exact passage, a prior round supplies its original registration identity. A receipt miss, a different evidence ID, insufficient registered origins or lost authentication prevents reuse. The new assessment and its own independence, rights and coverage checks govern the new plan. A changed passage still follows normal registration.

## First study installation

A dedicated study stages the installation and role provisioning together. The original authority, keys, receipts and commission marker are ready before the existing no-replace installation primitive exposes the directory. An interrupted attempt before publication can reuse the same reservation. A pre-existing incomplete installation still requires reconciliation.

## Targeted follow-up and resolved findings

During health research, a held dossier can trigger distinct bounded searches for open syntheses and primary studies. Following editorial feedback, one additional index query targets guidance by title. All three groups share the same four candidate slots. Searches derive from the routed public subject. A repair prioritizes unvisited bibliography links across publishers over repeated attempts within the existing ceiling. The index supplies candidate identifiers only. Link selection for the same assessment survives preflight. Existing archive checks and independent evaluation still apply. The XML reader appends simple labelled table rows with their units after existing text positions. Ambiguous or restricted tables are excluded.

The latest author gap list replaces superseded wording. A later covered finding by the same role retires the corresponding active objection. Earlier findings remain in the private ledger. A required omission blocks publication while preserving actual votes, and a duplicate draft cannot qualify by changing claim identifiers, citation order or whitespace.

## Continuing a dedicated instance

For a pending audit of a published single-turn title the renewal rechecks the original receipt, assignment and unchanged visible article instead of screening for a new title. A recorded but unsent step may resume. An already applied approval must match the exact decision and next revision, then reconcile its existing outcome. A sent but unsettled attempt still requires reconciliation. Completed audits remain ineligible. An owner-approved renewal of an existing study verifies the original preparation receipts, history, subject, worker, unchanged permissions and settled reservations. A separate bounded decision sets an absolute expiry. A refusal or an unsettled turn is not remedied by granting time. The same receipt replays without another extension. A batch renewal uses the same decision reference on two separate installations, parent then child. Budget amendments preserve the initial routed request, reservations and recorded consumption. Only the selected, held child can receive an increase. The parent records it before the child. Recovery requires the same authorization.

## Private review and evidence continuity

A held study with fresh material and six or more turns left can request a single independent scope review. The review distinguishes a necessary explanation from related investigations without clearing a question or changing any approval. The writer sees the earlier draft and assessment history on correction. Earlier evidence identifiers do not carry into a new dossier. Each claim must be grounded in its current evidence.

A supported draft with a source, coverage or conflict concern may receive a private advisory review if capacity remains for a correction and two new opinions. The advisory answer cannot approve that draft. Corrections can use the current evidence where the reviewer identifies a writing problem. Missing evidence returns to research. Rights vetoes remain in force. The application preserves critical questions, reasons and observations from the lead and article. Its next evidence review can see retained notes when their cited passages are still present. Neither an omitted source nor a reordered dossier is positive evidence of progress.

Research can select new, relevant segments from a previously seen reference. New consultation events include normalized text digests to reject cosmetic changes across locators. Historical events have only their original locator-bound digests. A new segment must support a returned note before another evidence review. A new search or a successful simulated publication alone does not demonstrate live approval.

## Matching preflight

The same library selection now constructs the preflight and correction input. Recently opened bibliographic links precede unverified leads in the bounded extra-document selection. Each address is requested once per selection. Preserved passages still require a matching digest and source review. Rechecking an affected dossier identified a new topical document missed by the previous preflight.

## Parent allocation

A separate `allocate` action reserves an absolute child allowance from previously unassigned requests within the original parent budget. The pilot ceiling includes routing. The original child identity, subject and base limit are immutable. Both authorizations and locks are checked. The parent records its commitment first. An interruption can leave unused reserved capacity but cannot grant unreserved work. Replay the same absolute amount to finish a partial update. A lower reservation, active plan, missing evidence request, unsettled turn or overrun cannot be authorized by this action. The index includes new bibliography links and the relevance screen uses both routed titles.

## Empty subject searches

A successful empty literature lookup for a multiword commission can trigger a second constrained query. All significant words must appear, in any order. Exact and unordered results have separate receipts, including empty selections. Transport and permission failures are never treated as evidence of an empty index. Both selections are excluded from a later complementary search. An actual routed subject with zero initial results reached six eligible documents in preflight, without a model call. No publication or completeness follows from that count.

## Missing exact responses

The private study retains the original answer. Omitted questions, including a paraphrase without the original, receive an explicit missing-response finding, no claim IDs and no approval. The existing limit on total findings still applies. The writer receives the unresolved finding. A previously rejected author dispatch with an explicit request for sources or conflict resolution can be reconciled only on an executing-phase application-400 report with matching reservation, job, attempt, dispatch counts, pending settlement and no result or effect. Reconciliation never grants a publication decision.

## Open references

The specialist reader extracts up to 128 distinct titled references with an unambiguous PMC identifier per eligible article. Self-references and arbitrary XML links are ignored. These addresses enter the normal topical ranking and host limits, and must independently pass the same archive checks. Bibliographic metadata does not supply evidence for the cited report.

## Operating the reader

The [study manual](../../../app/manual/investigate.md) distinguishes non-generating preflight from budgeted resumption and identifies the external index and archive host. Archive and index access do not grant rights to publish.

## Scenario inventory

The [scenario matrix](../../governance/acquisition.md) includes the observed intake failures. The documentation check requires a unique existing regression for each row and checks its minimum coverage. A successful offline test neither publishes an article nor establishes live completeness.

## Second-round reservations

After a verified, incomplete one-shot round OS refreshes the same active window with the next expected capacity revision. Its gross allowance is the study balance plus settled editorial debits inside that window. The scheduler deducts these once. A new window after expiry excludes old debits already reflected in the study balance. The first preparation retains its original receipt key. The second-round test exercises a source request, changed evidence, fresh approval, publication and repeat delivery without another call.

## Bibliographic context

Where present in the XML, journal, publication years, DOI, PMID and PMCID accompany the excerpts as provenance context. They supply no factual passage. Authors and verifiers identify the underlying work, grouping common evidence regardless of distributor or accession. Duplicate document and origin controls remain in force.

## Relevance of library results

OS ranks at most 96 index records, excludes explicit corrections and withdrawal notices, then selects up to four addresses with a preference for full title overlap and a mix of studies and syntheses. The classifier only ranks candidates. When a routed study still has evidence requests, one complementary selection excludes the first set of addresses and remains available to future reads. A general study uses this index only on unresolved work. The archive uses the ordinary 2 MiB aggregate discovery allowance per host read, not the dedicated legacy XML report allowance.

## Open archive editions

For new full texts from Europe PMC identifiers OS requests the first version from the [NIH public distribution](https://pmc.ncbi.nlm.nih.gov/tools/cloud) and [file manifest](https://pmc-oa-opendata.s3.amazonaws.com/README.txt). This never asserts that the first version is the most recent. Exclude missing or ambiguous metadata, withdrawals, manuscripts, OCR and non-open editions. Check the distributor checksum, XML identity and explicit licence, with independent review of applicability and currency. Keep earlier document URLs for verification. Both distributions of a given PMCID share one source identity. The normal host budget applies to the archive. The inventory, media files and linked objects are never downloaded.

## Evidence preflight

For previously assessed notes, `investigate.py index` reports newTopicalDocuments using the same passage comparison as repair. This is a discovery count, not an assessment of adequacy. The command `request-research` archives only a verified closed round with an evidence request or reconciliation and existing replies. It reuses the normal recovery transition and consumes no provider work.

## Reading a selected edition

On a second verification pass OS retries only missing addresses whose sole observed failure was a transport timeout. The extra read cannot use cached text or override a changed document, crawler restriction, DNS or TLS failure. The original source assessment still checks the resulting selection.

## Survey receipts

On resumption OS can project the last typed survey receipt of the assigned role in the current study. A survey needs actual readings, questions and at least one lead or comparison. The subsequent checklist still requires two distinct comparison references. Missing relationships or primary documentation remain work for research and independent review.

## Routed scope

Only the intake turn receives the complete request. Each clinical study projects the OS-selected title, translation, facets and scope for that subject. The parent keeps the original request for reconciliation. Independent research roles receive guidance about primary evidence for a specific use. Record suitability separately from breadth.

## Batch observation

Status and metrics verify the recorded reservation and use the read-only study snapshot. They do not lock the child dispatcher. The handoff can reach the original publication receipt when the title already exists. Only prepare reserves a new subject.

## Correction after an evidence request

Wording corrections stay with the writer. Explicit missing source or conflict findings and material coverage warnings move an incomplete, settled attempt back to research. Before a new round OS checks the old one-shot job, attempt, blocked result or confirmed lack of effect, and charge. The preserved round includes its original programme, evidence, assessment reference and outcome. The fresh source assessment must produce a changed dossier before another programme. A new review never inherits a vote from a previous edition. The remaining call budget applies across all rounds. Full-text XML reads have a bounded 12-second socket timeout under the original host deadline.

## Publisher pacing and open publication indexes

Research fetches respect explicit crawl delays of up to ten seconds with a per-host interprocess lock and a monotonic timestamp under app/var/cache. Unsupported directives, unavailable pacing and exhausted windows fail conservatively. Generic public discovery is unchanged. For health studies, OS queries the Europe PMC index with the English subject from its own route. Only identified full-text reports with an explicit eligible licence can supply candidate passages. Metadata alone supplies no facts. XML shares the report host budget of 8 MiB with a 2 MiB page bound. Rechecking an edition still requires reopening the original. This flow does not grant model use or publication by itself.

An existing completed routing reply is reusable even at the pilot boundary. An explicit inconsistent request count blocks recovery regardless of telemetry.

## Long studies and terminal receipts

The service limits the dedicated study lease to five minutes per reserved request and 25 minutes for the whole run. Smaller authority, evidence, quota and execution windows always take precedence. Ordinary leases are unchanged. Usage counts confirmed dispatches even on an interrupted turn. If token telemetry is missing it remains unknown. The investigation adapter verifies the terminal worker report, absence of any result, exact reservation, actor and attempt before stopping and settling a pre-submission failure. It does not retry implicitly. The lake discovery profile points to the current district water management host without changing old citations or bypassing DNS, TLS or crawler restrictions.

## Preparing an approved campaign

A private checkpoint binds actors, validated evidence, the initial reservation and roles. Each preparation write uses the original receipt on retry. OS refuses to create another plan or preview when the receipt no longer corresponds to a known action. The pre-dispatch check confirms application of the approved decision and detects replaced or expired inputs. This protects programme preparation separately from an interrupted provider turn.

Specialized intake interleaves links from independent publishers. A failure at one path does not disqualify an entire domain from prospecting. Transport and crawler restrictions still apply.

## Application routing and scope

The batch CLI records a raw request and an application-generated scope for each requested subject. One ledger limits the first two studies and the aggregate allocation, including routing. Numbered subjects have independent application instances. Only the matching request, route and allocation can resume dispatch. The health profile uses bilingual discovery, a host policy and safety instructions throughout assessment, writing and review. Research HTML can use the remaining 2 MiB per host. Ordinary discovery retains its per-page cap. Live acceptance is tracked separately from synthetic scenarios.

## New articles, private revisions and research documents

Revision zero in investigate creates a new subject via the normal campaign. The commission identifier is distinct from the final article identifier. A title collision prevents creation. Existing editions still require explicit clearance for model use. OS returns findings on the article and its lead to the writer before fresh review. It can follow references and request substantive additions to an eligible draft before opening its programme. When none are available the existing eligibility remains. Reuse exclusions stay binding.

Only research requests can ask the isolated decoder for report text up to 8 MiB input, 128 pages and under 512 KiB output. Public media limits are unchanged. The provider can repeat a failed quota observation before dispatch and considers both measured windows. A measurement is distinct from a debit, account authorization or replenishment.

## Original reports linked by publishers

On a held dossier OS can check previously untried links in supporting documents without a provider request. Approved publishers may supply PDF reports through the existing isolated media decoder. Page and paragraph locators and digests bind the evidence. A consolidated repair reserves provider work only for a selection containing a fresh address and topical passage. A new address alone, a duplicate segment or a changed page wrapper is insufficient. Retained passages are checked again. The author must use new evidence before another review.

## Reconcile an existing source verdict

A local settlement matches the final validator response to its exact note set. Repeated settlement leaves charges and refusals intact. The assessor and author may use different labels for one publisher. Overlapping origin identifications are merged to prevent double counting. Further prospecting asks for original publications. Publisher access and note eligibility are checked separately.

## Rechecking a changed publisher edition

Before requesting clearance the worker checks the latest document and the previously supplied paragraph set. When the enclosing bytes differ, it keeps both observed digests. The selection excludes an unavailable document or any changed supplied paragraph. Matching segments still require a new independent assessment of the current selection. Recheck can resume an interrupted evidence check without rerunning the author.

## Publisher selection by region

The collector allocates a separate bounded batch for regional catalogues and avoids contacting hosts already found unavailable through DNS, TLS, rate limits or unsupported robots timing in the same search. Larger repair selections have a bounded excerpt allowance for the subject checklist. Web access alone never promotes a document to evidence.

## Grouped work and independent editorial judgments

One dossier groups the thematic checklist. The shortest complete path uses eight turns on synthetic inputs. Profiles can supply regional starting points. OS can extract unambiguous table rows, rank further links, propose missing leads in one pass, and verify a fresh copy of the exact evidence and its paragraph digests before assessment. A finding of extensive literal overlap triggers a hold. Approval requires separate assessments of the entire lead and article. Warnings about rights, conflict, sources and coverage veto clearance. The journal includes historical worker settlements. An owner-authorized amendment preserves earlier charges and does not change the editorial decision. The [local metrics command](../../../app/manual/investigate.md#cost-and-continuation) reports observed per-turn cost and missing measurements.

## Source eligibility and writer corrections

An independent assessor checks the retained notes and distinguishes permission to use them from the completeness of a finished article. Gaps and conflicting findings go to the writer. An explicit legacy refusal remains in force until a fresh scoped assessment of the current paragraphs. A mandate can carry up to 24 questions and 32 sources in a bounded working batch. No permission is inferred from a missing response.

The [normal campaign](../../../app/manual/investigate.md#corrections-during-acquisition) can send the actual findings of either reviewer back to the research writer. Revision-specific attempts consume the original ledger and reservation. New claims require fresh votes, including separate judgments of the lead and article. A repeated unchanged proposal, insufficient capacity or a rights exclusion may leave work pending. Simulations include two rounds of changes before a single publication. They do not prove live editorial success.

## Independent evidence checks and progress

The research worker records the exact document and paragraph digests, independently reassesses the full factual note with its limitations and retains refused work. It checks for new material before repeating retrieval. The question contract accepts 1024 characters per question. A02 exposes aggregate counts before commissioning to the founder and authorized supervisor only. A local feedback command lists grouped outcomes and restricts resolution and cleanup to the founder. The ordinary supplied-passage addition preserves the introduction. Only explicitly authorized whole-article research can extend it.

## Research worker and source assessment

The [dedicated investigation command](../../../app/manual/investigate.md) starts a separate blind survey, collects candidate URLs and real web consultation receipts, develops a subject checklist, and reviews original factual notes before commissioning the existing three-role campaign. A request ledger reserves each attempt before generation. A03 exposes summary counts on commissioned plans. Later rights and human protections remain controlling. Limits, repeated or missing delivery receipts and prior application decisions must be reconciled before resuming. No hosted activation is implied.

## Cited introduction extensions

The projection accepts an internal campaign decision to append independently supported introductory text as well as named sections. Only the trusted enrichment context can set the stored flag. Both installed and native readers preserve existing sentences, merge citations, reject duplicate additions and invalidate stale lead translations. An authenticated evidence locator may become a public HTTPS link after strict syntax checks. Default additions still preserve the introduction verbatim.

## Redirected sources

A web source keeps the identity of the address first submitted by the author. Reviewers and correcting authors receive its final address. Opening that address designates the same source, so an inspection counts after a redirection. Two cited addresses that reach one page are one work and return to the author. The page, passages and publisher are checked as before. An address that no confirmed read of the dossier reached stays a different source.

## Deferred facts

The author answer has a `deferred` list. Each entry names the section, the missing fact, at least two different addresses or PMC identifiers and the exact sentence that informs the reader. OS checks that the section exists, that the sentence is in it and that the author really submitted those sources to `os_read`, in this turn or an earlier one of the same dossier. A defect goes back to the author without a new opinion. Reviewer and validator judge the relevance of the attempts and the wording. A justified omission is not a reason to revise. They list facts still to be found in `followup`, which never blocks approval. Two spellings of one document count once. Failed reads of every earlier author turn count as attempts. The completed dossier keeps both lists privately as `openFacts`. The article contains only the sentence. Turns recorded before this rule keep their original request and remain valid. [Tests](../../../app/tests/v1-deferred.py) cover a substitute, no substitute, a single failed site, an invented attempt, a misplaced sentence and a later correction. They use no model.

## Research provider boundary

A worker selects Codex or [Claude](../../../app/manual/provider.md#use-claude) for all its live roles with `OS_MODEL_PROVIDER`. Codex stays the default. Both follow the same prompts, answer schemas, desk, validation, usage accounting and editorial roles. Plans, role settings and decisions name the selected provider, and turn telemetry names the Claude model actually served. A prompt already sent is reported as a possible charge even when the client never answers. Claude turns require a subscription login and verified absence of paid extra usage. The synthetic suite covers isolation, limits, search evidence, interruption and attribution. Two small real turns on the development host confirmed structured output, the desk and native search. A complete article under Claude remains to be qualified.

The [Codex adapter](../../../app/manual/provider.md) can retain the ordinary file-backed login with a separate disposable client configuration. Readiness opens an isolated thread without a model prompt. A web invocation requires its own live search receipts. Source approval and the local execution sandbox remain separate controls.

## Revision provenance

The offline revision-audit.py tool validates the reference tree and matches individual editions to approved application decisions by exact title, lead, headed prose and predecessor. It distinguishes imports, direct submissions and linked jobs. An absent or ambiguous match stays unresolved. Its whitespace counts exclude headings and structured fields. Its instruction scan identifies review candidates only. Run with repeated --ledger paths to private receipt directories. Keep its JSON private. Neither a programme name nor an approval proves online research.

## Coverage and targeted additions

[Scheduled campaigns](../../../app/manual/campaign.md#coverage-and-additions) collect independent coverage findings from the author, reviewer and validator. Required questions need supported claim references from all three. A material omission from any role holds the result, even if both assessors vote to approve. The server groups equivalent whitespace and case, keeps individual assessments and distinguishes uncertainty, optional extensions and justified exclusions. A missing assessment is invalid for a new campaign approval. Manual programmes retain their existing contract. No automatic reclassification of previous decisions or automatic commissioning of suggested questions.

A one-off programme can name an existing French article and its exact revision. Approval applies only to the scoped addition. Recheck title, incumbent, access and source eligibility before model work and before applying an editorial decision. A human protection or stale target stops the operation. Only additional cited prose is supported. Preserve the lead, existing sections, structured facts, relations, versions and existing media. Custom compositions and stacking an addition on an existing legacy overlay require reconciliation. A title alone never turns a creation into a correction.

A03 gives the latest result's counts for the selected plan. Access to A11 permits inspection of reasons and per-role findings, including the individual result history. Shared inspection shows counts only. Unavailable evidence hides details. Coverage is a review of the commissioned scope. A count does not establish accuracy, authority to publish or completion of a whole subject.

An initial decision on a commissioned result or its linked draft rechecks the approved programme, pause, assignments, refusals and consulted evidence. Keep every consulted passage revision in the result, including uncited context. An authorized later reconsideration is a separate recorded decision. Ordinary corrections and editorial safety actions remain available. Recommission an edited campaign draft.

## Programme operation

The [campaign worker](../../../app/manual/campaign.md) processes one due or already queued occurrence at a time for pinned plans or explicitly followed programme families. It runs under the author and service identities and two independent editorial actors. The general-domain French article path requires registered passages, accepted role revisions, a Codex request reservation covering three turns and a complete supported proposal. It uses the application decision, attribution, evidence and publication paths. A queued job alone proves no execution. A provider refusal, unavailable service, unresolved use or lack of eligibility cannot count as publication. Local publication is separate from Git confirmation.

Operational revisions preserve the author and original creator. Three-role Codex schedules and explicit reservations need three requests or more. Pausing an unclaimed Codex job settles at zero. Claimed work requires reconciliation. A27 requires the complete team for a three-role campaign. When preview and claim cross a clock tick the worker uses the earlier deadline for passage reads and execution. W08 verifies the binding and the campaign rechecks grants. In restricted mode the author and validator need R02 before dispatch. An incompatible old schedule is blocked individually and a stored reservation must meet the minimum before attachment. Calendar-only human changes retain the creator even before initial approval. Reviewer and validator receive the same claims without prior judgments. Private campaign journals retain adverse findings and identify unfinished effects by job across restarts. The worker requires reader visibility at application and the same decision and revision on export.

The [additions suite](../../../app/tests/v1-enrichment.py) shares the campaign fixture and checks evidence loss, pinned additions and conflict recovery separately. The disposable campaign fixture covers refusal, missing sections, duplicate checks, interruption, a late source restriction, an intervening pause and repeat operation. The browser test exercises a single launch. Provider responses are simulated. The external service, ongoing capacity observations and scheduling process require explicit host commissioning.

## Catalogue baseline

Last synchronized change · article-92e43fa1622ea551ef80d51b revision 1 (upsert). 230 subjects, 400 public revisions, 1995 current citations and 26 relations.

Each file in [the catalogue](../../../app/catalogue/README.md) keeps the stable identity, current article, available versions and public history. Private requests and source files stay outside this inventory. The automatic catalogue revision loads this baseline in memory on new and existing standard installations that contain the project article. Changing the checked-out files invalidates cached reader editions. The same catalogue feeds publication path reservation, editorial origin lookup and the ordinary read paths. Local records take precedence by identity even when a withdrawal or a failed projection removes a subject from view. Existing reviewed overlays remain bound to their origin. No new approval, duplicate import or replacement of private state is needed. See app/tests/v1-project.py. Hosted acceptance remains separate.

The offline [repository delivery CLI](../../../app/catalogue/README.md#prepare-a-repository-delivery) compares the supplied public projection and explicitly authorized identities against the SHA-256 inventory. It previews additions, revisions, withdrawals and restorations, or creates a deterministic complete candidate ZIP with no-clobber creation. Unselected entries retain their original bytes. Inconsistent inventories, divergent revisions, unsupported projection fields and conflicting output stop the batch. Public facts retain typed values, including null for unknowns. Each overlapping event must retain its date and operation. In a disposable upgraded reader, addition, revision, withdrawal and restoration passed both visibility and replay checks without changing the persistent project state. The source checkout is preserved for review.

The delivery safeguards revision checks file membership and hashes during preflight, readiness and loading. Missing or inconsistent files fail readiness. The public source locator supplies a structured HTTPS URL for source holds. Founder reconsideration may suspend a bundled identity or an online reference. Restoring a historical PHP store holds the bundled identities until individually released. The tests cover selective release and replay. Readability depends on current source identity. The two older versions of Mercure and Washington Monument lack matching current citation identities and remain excluded by the history policy.

Under the 21 December editorial revision, named agents can carry a proposal through the ordinary decision and reading interfaces. Separate the author, evidence verifier, reviewer and validator. Use the [mandate matrix](../../../app/manual/accounts.md) and current domain grants. Humans can review, challenge and replace outcomes under existing protections. Eligible native proposals can complete without a human decision. Eligible historical corrections and withdrawals follow the [delegated legacy path](../../../app/manual/legacy.md). A protected subject or an explicit controlling human decision still prevents automated replacement.

A26 registers an import package and A29 imports request targets. Both accept the founder or an authorized author agent. A29 maintains separate author checkpoints. In a programme the service leases and reports the attempt and accounts for its reservation. P10 records a declared digest. P14 records a separate verifier’s attestation of custody and rights, with a verification reference. It does not read the source bytes. Eligibility also checks independence from the proposal author. A verifier may revise an edition profile with S02 and must preserve a human ruling. P07 and P08 check any adopted discovery questionnaire against the current draft. An incomplete questionnaire returns a conflict.

D04 records the review. D06, D07 and D13 require a separate validator, matching revisions and a live dedicated reviewer mandate. D11 permits an independent reassessment of an automated decision. A protected human decision cannot be superseded by automation. After application, verify the reader projection with R01 and R02. Reassess coverage with A23. A private request and a direct draft have separate identities. A23 link and A21 review retain the explicit association. For an unresolved provisional subject a new link requires the matching normalized draft title. Decisions on a subsequently retitled subject do not inherit that attribution. Earlier links lack an independent subject check.

The 21 December provenance revision adds console-only A30 and A31. See the [programme guide](../../../app/manual/programmes.md) for permissions and replay. A30 follows contributions, requests, discovery conversions, manual results and structured imports to applied decisions and later article corrections. Work may serve several origins. Only the original request revision receives the L03 discovery attribution. A22 edits preserve earlier links and do not transfer the discovery to a replacement subject. Claim-specific decisions require the original finding to remain present. A31 binds an eligible finding to an existing draft. Neither operation approves work. P03 and A31 retain scoped replay references across backup. See app/tests/v1-origins.py and v1-requests.py.

Initial qualification on 21 December covered a 24-article development catalogue, three subjects per comparison group and all five routes. Twenty used manual programmes. The other four entered through a contribution, request, discovery and structured import. The isolated restore retained the article identities, decisions, citations and reading results. This is separate from availability in a hosted catalogue. Qualified or approximate measurements and undated current monument heights can be readable without being comparable.

The [measured acquisition qualification](../../decisions/README.md) on revision f3f62ac extended the ordinary development catalogue from 72 to 80 approved articles. The primary route was a manual programme with one settled reservation per item. Four items took this route and one each used a request, discovery, contribution and structured import. The import replay reused the same job. A30 returned the expected origin and applied decision for every new item. Two existing articles were corrected. A restored instance matched all 80 reading responses apart from snapshot identifiers and all nine comparison responses. The private engineering report distinguishes single-item controls from shared research, reviews and corrections. Complete token counts did not establish context occupancy, reset counts or a cost per article. The application provider and hosted catalogue still require separate qualification.

The recovery update rechecks D04 for legacy agents too. A suspended or revoked reviewer blocks an outstanding decision. Current evidence applies human refusals and time limits per use across automated renewals. A native wiki receipt can report `readerVisibleAtApply` separately from processing status. See the [decision contract](../../../app/manual/decisions.md). Programme service leases are bounded by author, account and grant validity. A10 requires the assigned active attempt for this service. A26 preserves new package registrations through recovery, and a committed A29 page can replay while new imports are blocked. [Reconciliation](../../../app/manual/maintenance.md) checks import continuity.

D03 and D09 suppress evidence details once the citation right expires, including historical assessments. A projection outside the general reader catalogue cannot report reader visibility. The trusted local worker helper is for internal legacy claim and report calls. Routed A10 requires a matching A27 lease even on a legacy service.

In restricted reader mode a programme service can receive R02 for automatic target checks. Wrong-domain grants cannot authorize a claim. A27 replay rechecks the full original lease without extending it. A29 reconciliation recomputes added and skipped counts and the resulting cursor and completion flag for each page, including later additions.

Unless explicitly marked local, operations below require an authorized actor in the relevant domain. A job, personal request, subject and editorial decision each have their own identity and lifecycle. Use the contract lookup for required path fields, revision numbers, responses and grants.

| Stage | Entry and result |
|---|---|
| Request | A19–A24 create, retrieve, revise and qualify a request and prioritize a shared target. A28 lists targets. A29 imports requests. Existing coverage can answer all or part of a need. |
| Plan | A01–A13 cover plan revisions, simulation, scheduling, reports and impact. T01–T02 connect eligible targets to plans. An eligible occurrence is not an execution receipt. |
| Prepare | A14–A18, A25–A27 cover staging, registration, capacity, reservations and claims. W06–W10 bind a console worker to a mandate, authorized passages, usage checks, pulse and report. |
| Propose | P01–P14 cover measurements, drafts, submission, evidence and restrictions. L01–L03 resolve relations or missing subjects. C01–C07 handle composition, templates and media. C05 requires a CLI actor. |
| Assess | D01–D05 cover inbox, claim and assessment. Source profiles S01–S03 distinguish edition identity, permitted uses and support for an assertion. |
| Decide | D06–D15 preview, record, challenge, reopen, supersede, apply and reconcile decisions. D16–D19 support sampling and batch decisions. Human decisions require a human replacement. |
| Operate | O01–O20 cover actors, grants, audit, policies, jobs, notices and health. O22–O26 are local maintenance. |

In the private request view, A20 summaries carry the recorded state. They cannot establish current availability. Open A21 to check the latest assessment for the current revision. Only parts marked available display their current value and citations. A definition uses the subject title, type and introduction when supplied. Withdrawn, restricted or superseded parts do not count as currently available. Reopening the receipt reflects restored access without changing the historical assessment.

Retain reasons, supporting and contradicting evidence and the settings used for each assessment. A new assessment may use current parameters while preserving earlier decisions. Check downstream effects after application. A withdrawn request cannot silently remove another requester's target.

The [application workers](../../../app/manual/runner.md) run under separate credentials. G01–G05 expose role settings, comparisons and reports. W01–W05 and W11–W12 cover the queue, leases, recovery and occurrences. Do not replay an uncertain claim against another reservation. A technical success never substitutes for an editorial assessment.

The 22 December development campaign used the manual execution mode of application programmes with a delegated worker. Two subjects passed before the remaining eighteen entered the same workflow. The application recorded assignments, reservations, results and article decisions. The ten existing subjects used the contribution path for corrections. Named agents handled the editorial roles separately. Application origin lookup confirmed the applied decisions. This exercise did not test a direct provider adapter. A public delivery selects only the approved projections and retains prior revisions.

## Incidental findings

An authorized actor can report an incidental finding through [A10](../../../app/manual/programmes.md) or [Report discovery](../../../app/manual/programmes-web.md). Without a job ID, the operation requires an origin and accepts the edition, access basis, supported claims and gaps. It creates a pending result and review. A programme service must instead identify its assigned running attempt. See [report_result](../../../app/bin/v1_programmes.py) and the [decision path](decisions.md).

This describes submission of an existing finding. The wider [capture and reconciliation workflow](../target/acquisition.md#discoveries-during-other-work) remains in the target.

## Cross-channel operations

The [optional supervisor tools](../../../tools/dev/corpus.md) inspect individual receipts and up to five pages of twenty items per authorized work list through the ordinary console. One page is the default. Multi-page reads recheck grants and retain the first observation per identifier in each list. They do not form an atomic snapshot. Resume changes through the standard operations under the acting identity and current revision. The local usage log separates supervisor observations from application reports and keeps unavailable measurements unknown. The [provider guide](../../../app/manual/provider.md) explains the limits of context and compaction observations.

The 21 December measured acquisition revision adds [private mission usage](../../../scripts/dev/agents/usage.md). An approved Codex assignment can bind one or more opaque item identifiers. The local supervisor records elapsed time, brief and report sizes, account window observations and available token counts per attempt. A single item can receive an exclusive total. Shared efforts stay separate and partial token counts remain visible outside totals. A new task, a compaction and a reset are distinct. Missing counts remain unknown even with complete token usage. The local read-only report reads no client events or article text. See scripts/dev/tests/mission.py, telemetry.py and usage.py. Application provider diagnostics remain separate.

The 21 December intake revision tests a browser request resumed through the console in app/tests/v1-handoff.py. A different owner and a stale revision cannot edit that receipt. The disposable service test in app/tests/v1-channel-replay.py traces a scheduled result and a staged item to separate proposals. These tests establish no live editorial decision. A14 checks stable item content within the same registered package stage and verifies the original page offset and size on replay. The supervisor can observe full quota windows at the stop threshold. Provider admission remains blocked at that threshold. See the [programme guide](../../../app/manual/programmes.md) for rejection and retry rules.

## Requests, discovery and capacity

The [offline coverage inventory](../../../app/manual/coverage.md) records manual comparisons between public TSV research questions and current bundled article revisions. The 62 reviewed questions have cited answers. Numbers and optics each contribute four, through six programme results and two direct contributions. The second revision of Nombre réel distinguishes measurement uncertainty from display resolution. The second revision of Diffraction states the uniform coherent illumination assumption in the article and the fact. These eight belong to the same catalogue, including the reflection result acquired after an insufficient finding was declined. Ten previously incomplete assessments, including the JSON association, now refer to corrections on the same identities. Twenty new programme results cover ten geometry questions and ten statistics questions. The earlier 24 applied articles came through 18 programme results, two imports, two contributions, one request and one discovery. Their 41 citations and stable IDs are part of the repository inventory. The inventory records answered portions at cited passage IDs and keeps the remaining gaps explicit. The development check detects stale wording, missing articles, changed revisions or file digests, duplicate entries and inconsistent statuses. A section without a stable ID cannot serve as an anchor. It does not prevent assessment of another cited passage. Editorial decisions and runtime request assessments remain independent of the inventory.

A19 recognizes scoped length, elevation and maximum-depth needs in French and English. It prefers complete matching titles and accepts a leading condition on a measurement question. A21 matches the original answer kind even if a different field now shares its label. It verifies the stored answer and its citations against the current authorized projection even when the parent revision is unchanged. The reader suite exercises withdrawal, restoration and projection indices for linked items. A match requires an eligible direct measurement of the selected subject. See the [request guide](../../../app/manual/requests.md) for scope and exclusions.

For an unknown subject, an explicit single property outside the built-in vocabulary can create a provisional target keyed to the private request, revision and part. Only the generic predicate `explicit_property` reaches the index. A private question position, part origin and normalized subject bind a new provisional link even when earlier questions change their number of parts. Reassess a legacy provisional target before adding a new link. Existing links remain recorded. The spectroscope discovery and barometer request both passed A23 linking, publication, answer verification and private origin checks. A pinned identity cannot fall back to a different subject. See app/tests/v1-resolve.py and app/tests/v1-requests.py.

The 21 December catalogue revision recognizes “inventory number” and “numéro d’inventaire” for a missing object. A19 can record a provisional need and A23 can reassess it after publication. An identifier must be documented and cited for that object. Another identifier type, a heading, estimates, unsupported values and conflicting facts across the two languages leave a gap. See app/tests/v1-resolve.py.

A19 accepts a need without a draft. The receipt preserves wording and revisions. The resolver checks current coverage, separates gaps and can offer candidate subjects. Compatible research targets can be shared while the receipts stay private. A22 archives a closed receipt independently of the current subject. A29 imports pages with a continuation cursor, scoped to a domain, programme and revision. Conflicting replays reject the page. A14 records staging rejections per item within a batch. See [requests](../../../app/manual/requests.md) and app/tests/v1-requests.py.

The [L01–L03 questionnaire](../../../app/manual/discovery.md) is optional for draft authors. It records scoped findings, candidates, missing knowledge, deferral, absence of evidence and inapplicability. Supported typed links require evidence. Only a selected gap marked for investigation can become a private request through L03, subject to L03 and A19 grants. No automatic acquisition follows.

A24 records the active policy, rationale, confidence and reassessment conditions. Default dimensions are benefit, completeness, demand and preservation. T01 exposes ranked candidates and blockers. T02 binds a target under revision and reservation checks. Claims record the priority revision. Uncertain usage or effects require reconciliation before a retry. See app/tests/v1-priority.py and app/tests/v1-workers.py.

## Decision boundaries

S01–S03 distinguish edition identity, permitted uses and support for an assertion. Evidence of an attribution can establish that a statement was made without establishing its truth. Upstream origins, contradictions and uncertainty inform review. D03 and S03 expose scoped dependencies. D09–D12 preserve prior decisions, freeze settings for reassessment and separate comparison from replacement. A comparison cannot displace a human decision. D13 checks domain authority and revision. D14–D15 inspect and reconcile failed wiki effects. D16–D17 freeze samples by verdict and report disagreements and corrections. See the [decision guide](../../../app/manual/decisions.md), app/tests/v1-lineage.py and app/tests/v1-decisions.py.

## Corrections in the V1 consolidation

A22 can select a namesake by question position using context.subjectChoices. A selection alone preserves unrelated reviewed gaps and rejections by question and local position, even when preceding parts expand. Private assessment metadata binds each gap to its original question, local position, subject and query. Neither A22 nor A23 needs to reconstruct those positions from a later catalogue. A22 and A23 recover older reviewed gaps when the original target and query match uniquely, including a recheck before subject selection. Ambiguous legacy bindings need manual review. A23 rejects unknown actions without replacing other parts. A24 checks dimension names against the active policy. L01 marks obsolete dependencies for rechecking. The office displays localized gap reasons and timestamps. See app/tests/v1-requests.py, v1-priority.py and v1-discovery.py.

D04 returns abstentions to the queue. D01, D02 and D04 respect reassessment job stops. O16 immediately stops local reassessments, including a claimed review. D03 reports reviewActive and canTrackJob. Tracking requires both O15 and access to the individual job. O15 exposes the job under the job field. The review workspace reads that field. Frozen samples link to the decision that controls whether another review is possible. See app/tests/v1-decisions.py and v1-operations.py.

## Explicit links to reviewed work

The 21 December catalogue revision adds A23 action `link` to [request qualification](../../../app/manual/requests.md). Submit the current request revision, assessment, unresolved part, target and matching proposal revision with a reason. A subject hint alone cannot establish publication identity. Each assessment has its own links. Several private receipts can refer to the same work. Linking leaves coverage unchanged. Recheck coverage with `resolve`.

A21 with `scope=review` returns intakeOrigins and matching appliedDecisions with reviewed and applied revisions, current flags, Unix timestamps in seconds and wiki effect status when known. A historical decision alone cannot establish current visibility. Ordinary receipts, lists, shared targets and public reading omit this private trace. Older unlinked receipts start with an empty list. A corrected proposal needs an explicit link of its own.

Repeat a successful link under the same actor and request ID with identical input to read the current review receipt, including after restoration. Conflicting reuse returns 409. A new link requires a current open part and assessment. The same coordinates with a different rationale conflict. See app/tests/v1-requests.py and v1-channel-replay.py.

The 21 December development exercise verified 48 additional articles across science, computing, history and art. The primary route used 44 manual programmes with a settled reservation each. One article each came through a request, discovery, import and direct contribution. The independent assessments, decisions and resulting articles were checked again against an isolated restore. The development catalogue is separate from application installation data.

For a correction, retain the returned draft and submit the authorized revision. A challenge can identify the decision to reopen. The previous finding and the new assessment remain separately readable. A replacement takes effect on application. Check the publication effect, current article and citation availability separately. See app/tests/v1-return.py, v1-legacy.py and v1-workflow.py.

## Reconciliation with the earlier service

The A01–A18 planning and execution contracts coexist with requests, allocation, import and tracing. Use [programmes](../../../app/manual/programmes.md), [requests](../../../app/manual/requests.md) and [workers](../../../app/manual/workers.md) with the live registry. A19 and A22 have date-time response fields. A21 review scope requires additional authority. A23 can link a provisional need and a draft. See [contributions](contributions.md) for publication dependencies. Use [operations](operations.md) to locate development rehearsals. Earlier team-start examples require a separate historical environment.

## Reversible storage checks

The [pinned storage rehearsal](../../../tools/dev/storage-trial.md) reconstructs the catalogue at the recovery baseline on temporary storage. The [inventory comparison](../../../tools/dev/reconcile-catalogues.md) checks two isolated distribution copies, including retained history and link targets. Treat every finding as requiring review. An explicit withdrawal list records intent only. These tools operate independently of runtime distribution, authorization and evidence storage.

The complete pinned bundle supports verification and restoration with the original inventory offline, including resumption into a validated partial output. The comparison evaluates the PHP history projection for older versions and revisions that become historical, in French and English. A loss can result from an intended restriction. Review it without restoring access automatically.

## Two scheduling contracts

On the programme service use A03 to inspect, A05 to simulate without writing and A08 to commit work and its reservation. The earlier scenario’s A03 and A17 labels for forecasting and launch are obsolete. Verify duplicate handling and recovery separately. In the PHP pilot `researchauthorize` is a local check on the assigned lease before provider use. Stop on denial. After restore apply both [reconciliation steps](operations.md).

The delivery CLI uses fixed ZIP member timestamps. A later retry with identical inputs reuses the candidate without replacing its inode. Different output at the same path remains a conflict. The [route trial](../../../tools/dev/tests/catalogue-paths.py) shows why the article ZIP cannot recover reserved names. Paired instance state preserves the tested homonym and withdrawal bindings in an inert preview.

The [source compiler](../../../tools/dev/knowledge.md) expands an authorized delivery into the repository tree and rebuilds the exact application files from the reviewed sources. Preserve prior subject directories and IDs. The research prompts and coverage assessments retain their separate workflow.

## Philosophy of knowledge

The [campaign](../../decisions/README.md) includes epistemology, knowledge, belief, truth, epistemic justification, scepticism, the Gettier problem and testimony in epistemology. Six accepted programme results and two direct contributions provide original French articles with attributed references, distinct technical facts and seven thematic relations. Gettier and testimony entered as contributions. The two linked subjects from the pilot anchor the group. The records use ordinary proposal, review, application and public reading paths. Reader export rights are independent. See the [thematic index](../../../knowledges/navigation/philosophie/epistemologie.md).

## Historical source · e914c31

Preserved for comparison. Follow the active contracts above.

``````text
<!-- baseline:start -->
# Acquisition and mission lifecycle

A founder can request a corrected description with `POST /api/researchrevise` (bearer) or `php bin/private.php call researchrevise KEY_FILE` (owner-readable founder key). Send JSON with version, requestId, id and reason. A matching changes verdict on a new subject permits one successor in a fixture or with a pre-existing `allow_one_revision: true` publisher budget. The configuration, rights, capacity, identity, contributor and time limit must remain current. The action returns a versioned case receipt. The previous proposal and opinion remain on record. The successor needs a new source binding, assessment and content decision. A hold cannot use this action. The four-question pilot did not grant extra revisions.

When a publisher policy enables both `allow_new` and `linked`, the service checks visible, pending and held identities locally. Only matching titles and types go to the author. A single dated heritage protection may link to the Monument concept. BnF credits require the matching role and a single canonical authority number. A name alone needs independent resolution. Distinct supported work types with the same title can coexist if the record and edition checks pass. An ambiguous same-type match remains pending review. Admission repeats the checks, including protected decisions. An absent person requires the corresponding authority number in the credit and an additional, distinct reviewer assignment. Each draft uses the existing record and rights process. The validator must bind the assessment and identify all affected IDs. The transaction publishes the dependency first, then its referring article. One failure rolls back the release. A held pair remains private. Each model assignment receives the service clock, exclusive UTC expiry and the computed authorization.within_window flag. The live configuration revision includes the shared instruction to rely on that result for the time check alone. A model hold stays on record. The server checks rights again on return.

From the platform root, `python3 -B bin/release-check.py [--previous PLATFORM]` runs catalogue migration, backup and restricted restore with disposable local data and fresh CLI readers. It requires OS access to both installed builds and private temporary storage, with no supplied role keys or HTTP service. JSON reports a single-root rehearsal or a comparison with an installed fallback. This does not certify external deployment.

**Current** · Implemented locally

## Research on an existing subject or a linked work

Before any search or provider call, the worker invokes CLI-only `researchauthorize` under the assigned role key with the job ID and lease. It rechecks active authority, assignment expiry and rights. A refusal stops dispatch. A withdrawal after dispatch cannot recall a sent request. The service rechecks rights when the result returns.

Use the private service POST `/api/{operation}` with a founder bearer key and a JSON object or `php bin/private.php call OP KEY_FILE` with that role's private key file and the same JSON on standard input. Read the version, configuration revision, runs and events from `list`. This pilot accepts additions to imported subjects and to releases with a verified fully delegated approval and publication trail. New subjects follow the existing admission flow. Automated matching covers a limited bilingual vocabulary. A human-protected subject, an unresolved identity, incomplete support or conflicting prose blocks automatic amendment.

- `researchstart` takes `topic`, `domain` (tower or music) and `configRevision`. It queues one discovery. `researchstop` cancels outstanding work. `researchretry` requeues a blocked assignment after interruption or expiry only within the original time window after operator reconciliation. Both take case `id` and `reason`.
- `researchpause` and `researchresume` take case `id` and `reason` with the same founder access. Pause removes a queued step from dispatch. For running work the pause is pending until the next step. The current decision can still commit. Resume checks the original deadline and capacity and keeps the original settings. An expired pause can be stopped.
- `reassess` takes `id`, `reason` and `configRevision`. It evaluates the frozen claim and evidence against the current guide in a linked case. Comparison records the two verdicts and changed settings. No original decision changes. `researchhold` and `researchrelease` take `id` and `reason` to suspend or reinstate one application of a claim. Existing original-wide restrictions still apply.
- Every mutation also requires integer `version` and UUID `requestId`. Success returns case ID, version and status. Repeating the same intent returns its original receipt. Stale versions or changed intents fail.
- `researchpreview` reads current settings, pending count and optionally the effect of holding an original by `url`. `researchhistory` reads chronological events with optional run, subject, role, model, revision, source, from, to, outcome and limit filters. Missing quota, usage and pre-migration observations remain unknown. The private case holds decision reasons. The audit stream omits raw passages, private reasoning and assignment credentials.

The founder list includes the observed local worker lock state, grant availability for each current assignment, position in the queue, deadline, protected status and current reference visibility where applicable. A lock establishes process presence. It cannot confirm provider readiness. The administration workspace previews a source hold against directly affected visible articles before a decision. A hold on one application and a hold on a whole original remain independent.

Source reports use only `discover`, `store`, `model`, `read`, `reference`, `quote` and `export` codes in the permitted and excluded lists. A condition outside the supported enforcement mechanisms requires a hold. The final validator receives the effective source decision, scope, revision and assessment. The service checks each binding before applying an addition. A schedule or competing dates and times in one clause can force deferral. Matching remains heuristic.

Only the local PHP CLI handles `researchsetup` (resolved config), `researchclaim` (empty object), `researchreply` (job, lease, report, optional usage) and `researchfailure` (job, lease, reason, optional usage). After obtaining the exclusive local lock the worker passes `restart=true` to setup. It blocks any abandoned reservation for explicit reconciliation. An exact repeated reply or failure with the same actor, operation, lease and payload returns the original receipt without replaying effects. A modified or stale reply is refused. The configuration digest covers the resolved settings, worker mode and policy digest. Fixture setup requires the disposable marker at the service boundary too. The worker grant reserves one step for 150 seconds and receives the role, time budget, frozen settings and context. Each model stage uses its own role grant. The validator qualifies uses, the author proposes, the reviewer assesses, and the validator binds approval to the assessment and subject. A successful response advances the case or returns its disposition. The service rechecks authority, currency and the projected claim comparison inside its write transaction. Backup restoration clears worker readiness, cancels outstanding cases and holds public material for reconciliation.

### Catalogue reports

The worker's approved policy selects a domain adapter. A catalogue response must be complete within the three-record limit and yield one eligible notice. A larger result set or unresolved identity leaves the topic for refinement. The operator can inspect `diagnostics` codes and returned and total counts when available. A missing result says nothing about the existence of the subject. The heritage path recognizes a single dated protection event on an exact existing title. It distinguishes classification from registration. The music path distinguishes editions by publication fields and credits by structured role. Recognition is deliberately limited to supported question forms.

On the optional new-work path the start receipt commissions one private mission. The author receives eligible public candidate identifiers, titles, types and languages. The effective submission schema adds required `description` and `relation` strings when `allow_new` is true. Use `subject=new` only with the notice title, an existing related contributor and no unresolved uncertainty. Use `none` for the extra fields on an existing subject. The worker constructs a private record from the approved passage and the service assigns the ID. A missing contributor, ambiguous title or unmatched role cannot justify publication. Textual identity checks remain heuristic.

The authenticated author submits the proposal. A validator grant binds the already qualified source locally at `bind_source`. The reviewer assesses the claim, description and relationship. The validator must identify that assessment and exactly one affected subject. Approval, rights review, preview and publication commit together. The decision log records the intervening steps. An approved duplicate without any affected subject has no effect. If a replacement awaits publication through an uninterrupted chain of approvals the prior published edition remains readable, subject to current holds and rights. A withdrawal breaks that chain.

Founder `list` exposes the research run, submitted link and description, proposal, assessment, verdict, diagnostics, usage and current reference visibility. An independent reassessment copies the proposal context and creates a comparison only. A founder hold removes a new publication in its entirety or suppresses one supplemental use on a pre-existing subject. Restoring one use cannot release another restriction. Expired queued and paused work closes as deferred on recovery or the next claim.

## Private missions

The private workspace accepts the following founder operations via POST with a bearer key or via the matching console operation with a key file. Supply the common version and request ID on every mutation. Each success returns a mission ID, version and status.

| HTTP and CLI | Additional input | Allowed transition |
| --- | --- | --- |
| `/api/project` · `project` | `topic`, optional boolean `privateEvidence` | Open a mission, optionally restrict evidence to the private queue |
| `/api/protect` · `protect` | `id`, `reason` | Keep evidence in review, remove the mission's records from ordinary private reading and export |
| `/api/pause` · `pause` | `id`, `reason` | Open to paused |
| `/api/resume` · `resume` | `id`, `reason` | Paused or finished to open |
| `/api/finish` · `finish` | `id`, `reason` | Open or paused to finished |

Unknown missions and conflicting transitions fail with HTTP 409. A mission receipt confirms the request. Actual processing requires [commissioned dispatch](../../../app/dispatch.md), permitted input and three delegated roles. The dispatcher selects candidate passages and relays replies. Inspect `list` for current status and history. The author submits before review. A restored instance pauses open missions.

## Team startup and replies

The operator runs `python3 -B bin/start.py --manifest NUMBER --collection DIRECTORY --limit N --seconds S` from the platform root. This requires local OS access, authenticated GitHub CLI access to the private mandates, local Codex sign-in and the assigned instance's role grants. On first initialization the operator command issues the keys. Without the manifest and collection, startup serves the application alone. Opening a topic in the workspace does not start agent clients.

The approved JSON manifest binds three Codex executors to the same Git base. The role comes from each assignment's ID suffix. The launcher checks `gpt-6.2-sol` and per-assignment effort (`low`, `medium` or `high`). Limits apply to the team, 1–20 missions and 1–3600 seconds, defaulting to one mission and 600 seconds. Three interactive clients and a separate dispatcher run in tmux. A matching live team can be reused. A changed scope or expired terminal requires reconciliation. Dispatcher expiry alone does not close interactive clients.

Each role uses local mailbox access through `role.py receive` and `role.py reply`. The dispatcher sends JSON containing a job ID, role, step, mission, selected sources, proposal and optional targets. It holds the private service keys and submits checked replies to PHP. A delivered message acknowledges transport. A service receipt confirms an applied step. The private history records the actor, role, action, version, time, reason, status and evidence hash for proposal decisions. A declined or invalid reply blocks automatic progress and remains in the private exchange. Approval and visitor release are separate.

## Scheduled research

The founder reads `research.plans` and `research.planHistory` in the list response. Send the founder bearer with JSON to `POST /api/researchplan` or `POST /api/researchdispatch`. The console takes the same JSON on stdin through `php bin/private.php call OPERATION KEY_FILE` with the owner-only founder key. Both writes require the current store version and a requestId. Both return id, status and version.

- `researchplan` accepts id (a lowercase letter followed by up to 47 lowercase letters, digits or hyphens), expected revision (zero for creation), topic, domain, configRevision, reason, status (active, paused or permanently stopped), priority (−100 to 100), limit (1–100 total submissions), timezone (IANA), start, expires, interval and skip. Times are integer Unix seconds. The window excludes its end. Interval zero runs once. Otherwise use 60 to 31,536,000 elapsed seconds. The zone gives display context. The skip array contains exact slots within the window. An ordinary edit preserves used and last. History records the actor, time, reason and plan.
- `researchdispatch` takes id, revision, configRevision and slot from the current eligible plan's due value. The highest priority wins, with ID as tie-breaker. Only the latest elapsed occurrence can qualify. Check blocked before submitting. Next is a possible future time, without a capacity guarantee. One store transaction checks eligibility, debits the plan, enqueues the research case and records its receipt. A successful response names the queued case. Existing provider limits and approvals still apply.

Restoration pauses active plans. Every restored, nonterminal plan reports `blocked=reconcile` until the founder activates it with `confirmedUsed`, the verified lifetime submission count including any since the backup. This integer must be between the saved count and the plan limit. Other writes must omit it. The resulting total and reason are recorded in plan history. Keep a plan paused if the total is unknown. Slots at or before recovery remain ineligible (`restored`) even after editing or recreating a plan. Reconcile activity and consumption after the backup before authorizing a future slot. The snapshot cannot reconstruct later debits. No dispatch starts a provider process.

After restoring a live pilot, the founder must also reconcile the shared allowance. The founder list shows `research.config.pilot` with `pending`, `queries` and `rechecks` after live setup. While pending, counts are lower bounds and new live inquiries, scheduled dispatches, revisions and reassessments remain blocked. Review prior receipts across all plans and manual starts. Confirm a plan's own usage separately, including submissions since the backup. If the total is unknown, keep the hold.

From `app/`, use `php bin/private.php call researchreconcile KEY_FILE` locally with the owner-only founder key. No web route. Send one JSON object on stdin with current version, fresh UUID requestId, reason, queries (0 to 4 cumulative live inquiries) and rechecks (0 or 1 cumulative advisory reassessment). Neither count may reduce known spending. For older backups, restoration counts missing inquiries by comparing each live plan’s total with its retained scheduled inquiries, including stopped plans. Confirmed plan debits and the shared count cover overlapping work. The response includes id `pilot`, status `reconciled` and version. History records the actor, time, reason and counts. Identical request replay returns the original receipt. A further restore requires new confirmation. This operation grants no new allowance.
<!-- baseline:end -->
``````
