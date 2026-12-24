# Research-led investigation

## Live research pilot

The optional `check-agent` action exercises live retrieval with no model request, using the same arguments as `preview-agent`. Each real dispatch first refreshes the subject index and checks two accessible works. The author queries this live index and chooses what to read. Probe access alone never qualifies as author evidence. The `diagnose` output separates readiness from author activity. If access fails before dispatch, restore service and reuse the unspent commission. A charged failure is never authorization for a second request.

For a new public general title in the one-request pilot use a dedicated home, a new commission ID, the exact public title, revision zero and budget one. Use `prepare`, then `preview-agent`, then `agent` with the same arguments. Omit `--review-original`. No source notes or draft may be supplied. A published result has its own permanent article ID and revision one. Inspect `status` before any retry. The ordinary decision and delivery interfaces remain authoritative. Do not select this pilot for clinical or sensitive topics.

For a commissioned public general article use a fresh dedicated home, a positive revision, the exact current title, article ID and a budget of one. Run `prepare`, then `preview-agent --review-original` with the same arguments. Check that the isolated client, scholarly index and full-text providers are available. Run `agent --review-original` once. The agent can search and read up to ten document IDs within twenty tool calls and one author turn. This count measures OS requests, regardless of provider token use.

Only a live search and successful full-text reads can support this addition. Searches use the public subject and the author ranks results locally. The author supplies the new prose and passage references. The automatic checks cover document identity, licensing, citations, figures, structure and revision. They cannot establish semantic accuracy or completeness. Keep an independent editorial audit pending. Inspect `diagnose` and the delivery receipt. If interrupted after evidence capture and before commissioning, the same action can reuse the saved answer. Inspect any unresolved campaign before retrying. Never repeat a model request to recover delivery.

This local worker creates an article for one authorized French title or enriches a pinned edition. It uses a dedicated instance with application identities for authorship, source verification, assessment, validation and execution. In the ordinary workflow each role uses the same configured [model client](provider.md) in independent sessions. No application role gets a client credential or a shell. Only a trusted local operator with custody of the dedicated instance can commission it. Ordinary site readers and supervisors cannot enable this path through public forms.

From the application directory, use Python 3.12 or later and the normal installation dependencies. Supply the same absolute private directory, identifier, revision, exact title and authorized request count for every action.

For creation, set `--revision 0` and give `--id` a commission identifier. The application assigns the public article ID when the ordinary campaign applies its first approved edition. The worker refuses a title that matches an existing reader title after normalization. The editorial roles assess a standalone lead and article drawn from the verified notes. The `--review-original` option is rejected for creation.

```sh
python3 -IB bin/investigate.py prepare --home "$INSTANCE" --id "$COMMISSION" --revision 0 --title "$TITLE" --budget "$LIMIT"
python3 -IB bin/investigate.py run --home "$INSTANCE" --id "$COMMISSION" --revision 0 --title "$TITLE" --budget "$LIMIT"
```

For enrichment, supply the public article ID and its positive revision. Use the review switch only with permission to process the original article. Without this authority, stop at the study stage.

```sh
python3 -IB bin/investigate.py prepare --home "$INSTANCE" --id "$ARTICLE" --revision "$REVISION" --title "$TITLE" --budget "$LIMIT"
python3 -IB bin/investigate.py run --home "$INSTANCE" --id "$ARTICLE" --revision "$REVISION" --title "$TITLE" --budget "$LIMIT" --review-original
```

Preparation provisions only a new instance and checks the title against the reader. For enrichment it also verifies the pinned edition. It refuses to adopt an unrelated installation. The parent must exist, be private and stay outside deployment directories. The six-hour role grants apply only there. Do not copy credentials from an existing instance. The worker keeps identity management, evidence attestation and publication under separate application controls.

The index action checks public publisher access without generation. The blind action starts with the title alone. The study action continues research and evaluates candidate evidence. The run action includes research and the normal [three-role campaign](campaign.md). Each provider request, including an unsuccessful one, reserves a slot in the private ledger first. Missing final status requires reconciliation. Never edit the ledger to retry a paid turn. The status action reports counts. A03 shows the summary after commissioning. A11 governs access to detailed result findings. The [feedback journal](feedback.md) groups operational observations independently of approval.

The reference profiles in config/research.json give starting points and approved public hosts. Extend them for the discipline and geographical scope. The collector uses the publisher policy, URL validation, robots rules, size and time limits. It ignores arbitrary hosts, extracts passages in memory and records consulted addresses, retrieval times and document digests. The evidence store contains original factual notes with independent use assessments. A public page alone does not establish a right to retain or reprint its text. A rejected edition should prompt a search for a suitable alternative.

Review held and uncertain cases in the private instance before resuming. Never supply hand-written passages to complete an autonomous run. After an approved decision use the handoff action with the same arguments and separate absolute --outbox and --receipts directories and an approved --source. Transfer within the normal five-minute window. Verify Git preservation separately. Deployed instances still require their own configuration and service activation.

While a dispatch holds the lock, status reads the latest atomic checkpoint without changing it. The founder or authorized scheduling supervisor with A02 and A03 can see the same counts before a plan exists. Operational summaries exclude passages, replies and personal data. For creation they include `mode: creation`. The local command includes the article ID, revision and decision ID under `outcome` once publication is confirmed, and reports `handoff: exported` once the transfer file and its receipt are written. Continue to use the commission ID for both actions.

Research checks the document digest and pins the supplied paragraphs again for the independent review. An assessment covers the factual note, rationale, caveats and attribution together. Only retained, authorized projections are eligible for registration. Keep essential unanswered questions in the private record. The current editorial exchange supports up to 24 thematic questions and 32 distinct evidence passages per commission. Oversized selections remain pending.

For a rejected source assessment, the repair action attempts a consolidated search for the missing material. It requires new attributable topical passages and reserves capacity for another assessment and three separate editorial turns. Identical results leave the hold intact. Closing a feedback group never clears this hold. If there is no capacity for a complete pass, stop. A held commission alone gives no authority to publish, transfer, raise its limit or start another one.

## Cost and continuation

For a fresh study, budget eight model requests for the shortest complete path. Two independent surveys feed a checklist. One grouped dossier covers the themes, followed by source assessment and three separate editorial opinions. This is a minimum path, not a production estimate. The worker refuses to start this path with fewer slots. A targeted follow-up requires new evidence and its own assessment. Indexing and the metrics action spend no model requests. For a public subject the optional prospect action asks for a live search on a held assessment. It requires six remaining slots including the repair and editorial reserve. Never count unvisited links as sources. Use the same arguments on every call.

Only the trusted instance owner with a separate recorded mandate may use amend with --authorization and --authorized-total on a held pre-plan commission. Supply the original --budget unchanged. The amendment is an absolute total including the initial attempts. Repeating the same authorization never increments it. Authorizations carry no right to alter editorial findings or the subject. Active and unsettled turns disallow amendments.

The local metrics action reports one numbered row per provider attempt. Durations use milliseconds. Token totals include cached input where the client includes it. Before-call quota windows are shared provider readings. Never subtract them to calculate exact per-task cost. Unobserved context resets and compactions remain null. Feedback from legacy jobs is advisory and never retries a settled provider call.

A fresh publisher check precedes the source verdict. If bytes have changed, OS compares **all** paragraphs presented to the writer, including their locators. A changed or unavailable passage excludes the corresponding note. A changed wrapper with identical supplied paragraphs records both digests. Both situations require the verifier to evaluate the current selection before any drafting. After an interrupted check flagged as changed, use recheck on the same commission to reuse attributable notes and run only the missing assessment. This action never clears an editorial refusal.

If the provider returned a terminal assessment and its local processing was interrupted, settle applies only the latest matching validator receipt to its exact assessed notes. Repeating settle is a no-op. A negative decision remains binding. Missing provider responses and interrupted editorial calls require separate reconciliation. Operating changes never authorize a provider replay.

On a held dossier use references with the original commission arguments to check links from the selected publishers before requesting further model work. This action never generates content. It follows a bounded batch of previously untried links and records discovery counts. A mention of the subject alone does not demonstrate relevance. Repair checks the passages again and requires fresh supporting material. A repeat can advance through further candidates.

The optional PDF path uses pdftotext from Poppler inside the existing media boundary. Research HTML shares a 2 MiB host budget with robots and other pages. Ordinary discovery still limits each page to 512 KiB. Research PDF traffic has its own 8 MiB host budget. The decoder accepts at most 128 pages and less than 512 KiB of extracted text per report. Unavailable decoding, publisher exclusions and unreadable reports leave the remaining HTML path operational. Never install a converter in the web container or expose the decoder socket to providers.

## Resuming a dedicated instance

Use the original commission arguments, including the initial limits. The owner can separately renew the study grants with `renew --authorization REFERENCE`. For a batch, select the prepared index and its original budget. Provide the same reference for each private decision at `HOME/renewals/REFERENCE.json` in the parent and selected child. The renewal directory and file must be owner-only. Each decision contains exactly the absolute `home`, original `commission` object, `previousExpires`, `approvedAt` and `expires` as UTC epoch seconds for the three times. The approval must be within one hour before expiry or later and the new expiry must be in the future, at most six hours from approval. Keep the decision for replay. Replaying a successful renewal never moves its deadline. If the second installation fails, resolve that failure before repeating the same reference. A renewal does not allocate additional calls or change any other installation.

When authorized, use `investigate_batch.py amend` with the original routing and selection arguments, a unique `--authorization` and absolute `--authorized-total`, `--authorized-pilot` and `--allocation`. All ceilings include earlier charges. Routing belongs to the pilot and batch budgets. Check the selected status before continuing. Replay the same values after an interrupted allocation. Never recreate the batch to reset its counters.

## Reading a held draft

Use status, metrics and index first. On a held commission, repair can ask for advisory guidance once if new material is available. The response addresses the existing questions and cannot authorize publication. A study may spend one additional reviewer turn per supported but incomplete draft. Budget for this and an entire fresh sequence of author, reviewer and validator. Earlier approvals never follow a change. A hold after a new document is possible when the reviewer does not retain it or its content does not add support. Do not retry an identical selection to get a different answer.

## Diagnosing stalled work

Run `diagnose` in place of `status` with the original commission arguments. This read-only command also works for a selected batch study. Compare each host's access stages, distinct opened addresses, documents supplied to successful turns and the latest retained sources. Legacy batches lack per-request detail. A missing sitemap, a failed policy check and an unavailable article have different meanings. The counters cover different times and are not additive. An absent historical observation is unknown.

After a request for evidence, use `references` and then `index` before another correction. Both retrieve documents without model calls. Compare `candidateMatches` with the original checklist and private consultation log. Each entry counts new selected passages sharing at least two distinctive terms with a single question or its recorded objections. The address is a digest of the publisher URL. A single passage can match several questions. Counts are lexical hints, not independent evidence. Missing matches can result from translation, paraphrase or technical terminology. Keep checking leads from other languages. Never equate a match to closure.

Use `repairLeads` to distinguish a request without an address from a failed retrieval. Counts for eligible links use distinct addresses. Redirects can change the final address. The assessor can see a bounded list of unvisited citations. These still require normal retrieval and permission checks.

Check `previousEssential` and `scopeChanged` in the private diagnosis. A null value means there was no comparable earlier classification. Review the current reason against the requested subject and actual evidence. Never treat a scope change as an approval.

Check the latest role coverage and unresolved questions against the original review. Changed basis counts compare passage text in settled rounds. A new passage is a candidate for review. A documented uncertainty must have evidence of its own. Preserve substantive omissions, unresolved rights, safety and conflicts. Keep subsidiary questions distinct from required explanations.

Only on public commissions with web authority, `prospect` uses one slot to look for original publications and caches the result for this assessment. It requires six slots including the repair and editorial reserve. For a closed single-study research round with fewer than five slots remaining, the explicit `check-search` action can use one otherwise stranded slot for the same reusable search. A five-slot correction stays protected. Inspect the ledger after any interruption. Neither action resends the same attempted query. Newly discovered addresses remain leads until the ordinary collector, source assessment and editorial process check them.

For an already settled request for further research, `prepare-evidence` stages only the corrected notes and independent source review, using at most two available requests. It does not start a programme. A cleared assessment without three slots left stays held. Once separately authorized capacity is recorded, `settle` restores this exact assessment without generation and `run` still requires all three roles. Repeating the preparation on the waiting clearance cannot dispatch again. Ordinary `repair` continues to require the complete five-request reserve.

## Corrections during acquisition

The evidence verifier distinguishes permission to draft from article completeness. A legacy hold before drafting requires a new scoped assessment with recheck. This keeps the earlier verdict and requires a new observation of the exact evidence. Never convert an old refusal to approval. If any material is excluded, its passages cannot be used for writing. The new reviewer authorizes the retained material for drafting only. The writer receives unresolved findings. Both editorial roles independently review the resulting text.

A research programme reserves the remaining authorized requests up to the actor ceiling. Unused capacity is released on settlement. A request for changes from either editorial role goes to the writer while capacity remains for a fresh draft and both opinions. Only the final revision can be submitted. Its actual expense includes all superseded revisions. An unchanged draft, withdrawal, unresolved execution, rights failure or depleted budget cannot be counted as success. The private ledger preserves each individual call.

## Multiple requested subjects

Use `python3 -IB app/bin/investigate_batch.py route --home PATH --request TEXT --total N --pilot P`. Use a private, fresh instance path under app/var. The application preserves the input, proposes its own scopes and records the routing charge against both limits. Repeat the same arguments with a numbered subject using `prepare --index I --budget B` and then `study`, `run`, `status`, `metrics` or `handoff`. All commands use the same parent path. Only an authorized operator can allocate a study. The parent records conservative reservations. Two pilots share the pilot limit including the routing turn. Changing an active reservation is refused. Each child has its own private application instance and authorization window. Never supply a list of claims or chosen sources.

The health scope adds explicit educational, population, currency, reuse and safety checks to the research and editorial instructions. These instructions are not proof of clinical correctness. Inspect provenance, missing facets, review findings and accepted text before transferring results. Keep externally observed discrepancies separate from commissioned research.

## Terminal failures

Use inspect-failure with the original commission to preview a private study that ended in the executing phase. The reconcile action confirms the exact stopped job through O16 and W04 when the terminal W10 report, dispatch receipts and absence of effects agree. It never issues a replacement request. A missing terminal report, unknown charge or downstream effect requires separate reconciliation. Provider token counts can be missing even when dispatch was acknowledged. A dedicated study shares a bounded window of up to 25 minutes for writing, revisions, review and validation. Every request remains subject to current grants and source-use checks.

## Specialist publications

OS uses the [Europe PMC web service](https://europepmc.org/RestfulWebService) as a discovery index for educational health requests, unresolved routed studies and dedicated public revisions with an authorized original and open editorial objections. It sends a constrained subject query from the routed subject or translated catalogue title, never a case description or the full original request. A search hit supplies only a candidate identifier. Check the original article identity, permitted licence, factual evidence, currency, applicability, underlying study and editorial independence before using any finding. Explicitly restricted works are unavailable even where indexed.

For a new PubMed Central identifier the reader tests version 1 in the [public archive](https://pmc.ncbi.nlm.nih.gov/tools/cloud) at pmc-oa-opendata.s3.amazonaws.com. Version 1 is a candidate only. Unavailable or ineligible versions are excluded. Metadata and article bytes must match. Bibliographic metadata helps identify the original work. It does not establish a claim. Previously read editions keep their address for rechecking. A complementary search for outstanding questions excludes the initial identifier list.

Access uses the usual HTTPS client identity and publisher rules. A shared wait under var/cache/research-pacing enforces supported integer crawl delays up to ten seconds on the same host. Unsupported rates, exhausted budgets, unconfirmed access policy, denied URLs and unavailable hosts remain unavailable. Discovery counts and refusals are distinct from reviewed notes. Use the index action to inspect the number of documents reached without dispatching a provider.

When an actual coverage gap needs additional research, OS keeps the objections and completed round and returns to collection. With at least five remaining requests the run can consolidate, independently assess the new evidence and commission a new version. If no substantive addition is available, the dossier stays open. Use repair on a reconciled case only after confirming the budget. A research round cannot clear an editorial vote, a rights refusal, an applied decision or an unresolved effect.

For a single study after a confirmed pre-submission interruption, use `request-research` only after reconciliation and when previous editorial responses are available. It preserves those responses and the old programme, takes no provider turn and does not change the authorized budget. Repeating the transition cannot create a second round. The `index` field `newTopicalDocuments` counts candidates with new topical passages relative to a previously assessed dossier. A positive count cannot authorize a new call or establish adequacy. Use `status` to check the phase and the remaining budget before `repair` or `run`. A new programme in the same capacity window keeps previous charges. Once a result is published, use the existing handoff receipt.

### Unassigned batch capacity

After a held study identifies further evidence, use the batch command with action `allocate`, its unchanged parent parameters, original `--index` and `--budget`, and `--allocation` specifying the new absolute total for this subject. Inspect `status` with the original budget afterwards. Repeat the same allocation to recover a missing acknowledgement. This reserves unused requests under both existing caps without calling the model. There is no transfer of charged work or another subject’s reservation. A standalone study requires its own separate authority.

## Single-call enrichment

Use the original dedicated study arguments and `--review-original`. Run `preview-composition` to validate the input and response schema without dispatch. Only on the explicit original mandate use `compose` once. The existing public edition, independent assessment and retained notes must match. Only a dedicated, non-routed general revision awaiting editorial work with one remaining call is eligible. The agent performs the acquisition from OS research. Treat a pending audit and unresolved research separately from the result of the automated citation and structural checks. Inspect the receipt before any recovery. Do not retry the model. Use the normal handoff only after a confirmed publication.
