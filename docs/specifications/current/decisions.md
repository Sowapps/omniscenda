# Review, decision and implementation

## Source profiles and impact

The [source profile operations](../../../app/manual/lineage.md) use a source identifier and exact edition within a domain. S01 reads the profile. S02 records an authorized revision of the rules and returns an impact report. S03 traces direct and dependent evidence, subjects and decision history. See [the implementation](../../../app/bin/v1_lineage.py). Changing a profile leaves the editorial decisions in place for reconsideration.

The [wiki](wiki.md#navigation) can link a citation to its publisher. The target covers [recognition and service-wide changes](../target/decisions.md#recognize-and-retire-external-references).

## Consolidated editorial follow-up

Prompt version 4 carries a first-seen list of earlier required changes for the same commission. Whitespace-only duplicates are removed. A corrected draft, review and validation each cover the full list and all parts of the candidate. A validator sees no earlier verdict. An authorized replacement writer receives the latest recorded technical rejection for that candidate even after an intervening interrupted dispatch. When numerical support fails, OS groups missing numbers by part before returning the candidate to its author. Version 5 asks reviewers to state the specific error, unsupported claim or essential missing explanation for each objection. Authors are asked to check the surrounding reasoning as well as the flagged sentence. Older dispatched prompts keep their original format on replay.

For HTML sources only, two different response hashes can establish an identical cited passage. Both recorded reads must bind the same source identity, title, URL, licensing, locator, numerical witness and digest of the complete cited text. Missing or changed text never qualifies. An author choosing a newly read edition uses only passages from that response, without importing an earlier grant. Both readings stay in the private ledger. Archive publications retain exact edition checks.

New ledgers use version 10 and the [numbered rules](../../../app/manual/editorial-rules.md). One reader answers each rule, a second one does so for a clinical subject, and OS draws the decision from the answers. A refusal without its rule is not an opinion. The validator is a program: it checks the text, the sources and the answers, gives the same decision for the same record, names each broken rule and is recomputed before publication. Its result is stored in the ledger and bound to the approval. When it refuses the text for rules P1 to P6, every broken one goes back to the author with its wording, and the corrected text is read again within the same limits of time, tokens and turns. From prompt version 11, under the same method 10, the correcting author receives every rule of the text word for word. From version 12 a correction answers each request of the last readings as done or impossible, with its explanation. The next reader receives these answers. A blank explanation goes back to the author. A reader also challenges the wording it proposes. An opinion that leaves out a part, a source or an earlier request, or answers one that was not given, is not used. A ledger keeps the version of its first step. From version 14 a reader writes a complete request and a short judgment of what is in order, a correction receives only the works of the parts that the requests name, except after a defect found by the program, a failed repair, a request on the sources or for a clinical text. A later reading of a text that is not clinical judges the introduction, the parts that changed since every reader read them, those that a request named, those whose cited passage changed on its page and those that a reader left without a judgment, with their works. A reading recorded with another scope is asked again. The program draws this scope from the texts, keeps it in the step and draws it again at the validation. Each other part keeps the judgment of its own reading, and each cited passage must have reached the reader in one of its readings, in this one for a judged part. The [target](../target/cost.md) gives the measures. A ledger opened earlier goes on with its two recorded opinions. Tests in app/tests/v1-rules.py and v1-agent-research.py.

Version 7 requests both opinions side by side on the same candidate. Each receives the full cited passages opened by OS and the earlier requests, never the other opinion of the round. The first round must report every necessary correction. Later rounds classify each blocking problem as an error, an unsupported statement, an unresolved request or an introduced defect. A new omission goes to the follow-up list. Version 8 keeps these rules and lets the correcting author return its changes only. Two approvals of the same candidate remain mandatory. An interruption can leave two unsettled opinions, and each is reconciled separately. A reasoned refusal stands even when it left a heading blank. Only an incomplete approval is asked again. Earlier recorded rounds replay with their original request and order.

## Title-only decisions

A [dedicated general creation](acquisition.md#title-only-live-creation) with one author request uses a distinct campaign scope, no enrichment and a single verified receipt. This pilot uses the live research checks below. OS now requires two separate favorable opinions on the same candidate. Each opinion addresses the lead, each section, the sources and coverage, and requires matching live reads of every cited passage and edition. Unrelated or partial reads cannot establish inspection. OS records dispatch intent before the provider call. A proven pre-dispatch failure can be retried on resume. A failed or interrupted dispatch with uncertain cost keeps its slot. Only an explicitly named replacement can use another authorized slot. Status reports attempt outcomes by role, dispatch evidence and retained charge separately. New instructions are versioned so older attempted prompts remain reproducible. An unusable settled correction goes back to its author with its specific reason. Two identical failed answers to the same request suspend automatic spending with a technical notice. Incomplete inspection reports still require reconciliation. A mechanical writing failure bypasses a new reviewer call. Earlier opinions stay bound to the exact candidate. Valid objections always return to the writer. The independent validator follows the reviewer. A request for changes invalidates approval for the earlier candidate. Pilot articles published before this change retain their previous status until reassessed. No clinical or routed brief is commissioned through this option.

## Live research checks

For [live enrichment](acquisition.md#live-research-by-the-author), OS links the author response to the previously opened editions, their passage hashes and reusable licenses. It requires two distinct publication identifiers and at least one title outside its synthesis filter. This heuristic does not establish author independence. OS checks the digits of the addition against its cited excerpts and confirms structure and revision. One author charge covers the acquisition. Live publication requires the same editorial cycle as title-only creations. The separate composition of previously assessed notes below retains its own rules.

## Bounded automatic review

The [one-call enrichment](acquisition.md#author-led-enrichment-in-one-additional-call) records automatic checks on the addition under the distinct reviewer and validator mandates. Both use the current independent evidence assessment. Their reasons identify the checks performed. The scope of these approvals excludes the wider outstanding research and subsequent editorial audit. Other creation budgets and routed commissions retain ordinary independent turns.

## Editorial assessment of revisions

Only evidence authorized for the exact purpose is projected into the private draft. Advisory findings on unresolved coverage remain visible even after a source-use decision. An adverse judgment on the text calls for another author revision under the same authorization when sufficient capacity remains. Earlier votes do not authorize a new revision. Both independent decisions must support the resulting article.

## Local research feedback

The [private feedback store](../../../app/manual/feedback.md) groups repeated role conclusions by outcome, category and severity. It preserves evidence decisions separately. Local maintenance closes a group and removes resolved occurrences in bounded calls. Commissioned study summaries expose phase, counts and categories through the plan API and the bilingual office.

Use [the decision manual](../../../app/manual/decisions.md) for D01–D19, exact input shapes, preconditions, failures and receipts. Check the actor, grant, role independence, current assignment and subject revision. Claim findings require their own support. Preview and recording precede application. Inspect the resulting effects and retry only eligible failures with the appropriate receipt. An accepted draft may still lack an applied publication.

The operator permits an autonomous AI chain subject to the same authority and independence checks. A human may intervene. Retain the special protection of explicit human decisions. Objection, reopening and supersession preserve the earlier record. Source or rights changes can make an otherwise valid conclusion unreadable. Recheck the permitted scope before exposing the trace. Verify decisions, editorial roles, lineage, origins and withdrawal. The earlier workflow in the appendix has its own operation vocabulary.

In this service D11 freezes configuration references for a specific decision and revision. D16 and D17 freeze the sampled population and expose completed reviews, coverage and unresolved cases. A weighted rate requires every stratum to be represented among completed reviews and no unclassifiable case. Preserve the distinction between the sample and all decisions.

The [historical editorial path](../../../app/manual/legacy.md) checks current PHP protection and the controlling service decision when a validator acts on a correction or withdrawal. A delegated effect requires independent review and current mandates. A later protection can suppress an overlay even after its decision receipt. Recheck the authorized reader and reconcile any discrepancy. The base publication remains unchanged.

An existing historical binding must match both current canonical paths, including on retry. A stale binding blocks a new decision or fails the deferred effect. The previous revision remains recorded. The reader keeps the correction’s lead citations distinct from section evidence, validates their membership, and retains the bibliography fallback only for projections without the lead reference field.

## Historical source · e914c31

Preserved for comparison. Follow the active contracts above.

``````text
<!-- baseline:start -->
# Evidence, decisions and reversal

**Current** · Implemented locally

Use the private mutation envelope with proposal `id` and `reason`. HTTP uses POST with the role bearer key. The CLI uses the matching operation and a private role key file. A successful receipt returns the proposal ID, version and status. Re-read `list` to see the source decision, assessor and effects on published records.

| HTTP and CLI | Permitted actor | Effect |
| --- | --- | --- |
| `/api/allow` · `allow` | Validator or founder | Admit evidence for review |
| `/api/exclude` · `exclude` | Validator or founder | Restrict the source edition and re-evaluate affected visibility |
| `/api/assess` · `assess` | Reviewer or founder | Require `verdict` and a reason after source admission. Store the assessor and bind the finding to the proposal, subject revision, author, record and evidence. |
| `/api/approve` · `approve` | Validator or founder | Apply an eligible revision or confirm a current approval under the human control rules |
| `/api/changes` · `changes` | Validator or founder | Request a correction |
| `/api/reject` · `reject` | Validator or founder | Reject the pending proposal |
| `/api/withdraw` · `withdraw` | Validator or founder | Withdraw a current approval |
| `/api/reconsider` · `reconsider` | Founder | Use article ID, reason and a boolean published flag. With sourceId, hold or release every use of its URL. For media use asset ID and integer assetRevision, omitting sourceId. |

Role eligibility is only the first check. The service rejects superseded decisions, self-approval and delegated overrides of protected human decisions. A paused or finished mission blocks approval. The founder can still withdraw approval or exclude evidence. A business refusal returns HTTP 409. [Workflow implementation](../../../app/src/PrivateV1/Workflow.php) · [Rehearsal and limits](../../reports/sup-004-private-acquisition.md)

**Verdict.** Only `supported` allows delegated approval or a new delegated release. A finding of `contradicted`, `ambiguous` or `insufficient` remains in history and stops automated handoff. An authorized human retains discretion under the independence rules. A reviewer can separately return `decline` to the dispatcher without assessing the proposal. A free-text opinion alone cannot substitute for a verdict. The service checks the explicit decision and its binding. It cannot verify the truth of the reason.

**What can be reconstructed.** The private `list` history includes the successful action, actor, role, time, reason, version and result. Proposal decisions include an evidence digest. The legacy workflow does not capture model settings or guide versions. A pending proposal with an admitted source and only a legacy opinion can receive a new assessment. Resuming a mission changes its status. It does not reassess a closed decision with today's settings. An identical request replay can return the existing receipt.
<!-- baseline:end -->
``````
