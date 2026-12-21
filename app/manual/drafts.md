# Private contributions and evidence

The online service calls `v1_drafts.handle(ctx, data)` for P01–P14 inside a transaction. The transport supplies the authenticated actor, operation, authorized domain and write idempotency. Inputs below are JSON objects after path and query adaptation. If supplied, `scope` must equal the authorized domain. Expected revisions are positive integers.

Proposal lists and details default to the author's records. A founder with scoped access can inspect the queue and draft history. Mutations of an existing proposal require its owner. Measurement receipts are private to the submitting actor and domain, including when a founder looks up the same receipt identifier.

## Proposal actions

**P01 · Submit a measurement.** Send a scoped `proposal_id` (or `id`), a 40-character base revision, a target with its ID and revision, a `replace_measurement` change in `mm` or `ms`, and one to four sources. Pass decimal tokens as strings or decode raw JSON number tokens with `parse_float=Decimal`. The response contains the private draft's `proposalId` and `revision`, the caller's `proposal_id`, `proposal_schema`, original `disposition`, `qualification`, UTC `recorded_at` and exact `change`. `needs_qualification` means the draft has eligible retained support. `hold` records missing qualifying support. A catalog adapter still has to resolve the target and base against current knowledge. The compatibility source form uses `source_id`, edition as `revision`, `sha256`, `role` (`indispensable` or `supplementary`) and `retention` (`retain` or `reference_only`).

```json
{"proposal_id":"P-00000000000000000000000000000001","base":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","target":{"id":"prism","revision":"r4"},"change":{"kind":"replace_measurement","value":"1.23456789012345678900","unit":"mm"},"sources":["e-1"]}
```

## Measurement and follow-up

For P01, include `change.factId` when more than one documented fact in a native revision uses the selected unit. The reviewed effect preserves the rest of the article. If no single match exists the receipt can still be inspected, but approval is blocked. A claim added by a questionnaire relation also requires an explicit finding.

P05 includes the validator's reason for an applied decision. Treat this reason as feedback to the author. Keep private assessment notes in the review. P08 connects a returned draft to the prior decision for fresh review and D12. P09 returns the controlling decision reference when a decision has already been recorded against the submission.

## Merge and split

Choose exact native article revisions. For a merge, select the identity to keep in `target` and the one to absorb in `base`. Submit a complete replacement with its own supported claims. The decision preview identifies both heads. Application updates both in one transaction. Reconsideration can restore both original approvals if no intervening change has taken control. The historical revision of the withdrawn merge is then unavailable to readers.

For a split, select the parent revision in `target` and write the new, independently cited article. The reader shows the part and its inverse relation while both are visible. The original article remains intact. Submit any corresponding text removal as a correction to that article. Imported legacy items retain their separate correction and withdrawal workflow.

**P02 · Read a receipt.** Returns the original P01 response to its submitting actor. P01 can replay the same receipt for an identical input. Changing an input under the same scoped receipt ID yields a conflict.

```json
{"id":"P-00000000000000000000000000000001"}
```

**P03 · Create a draft.** Takes `statement`, optional `type`, `time`, `base`, `target`, `sources` (evidence IDs) and `claims`. `time` accepts a date or Unix seconds and defaults to the current time. Types are `new`, `correction`, `relation`, `source`, `objection`, `merge`, `split` and `withdrawal`. A correction requires a base. A new item has no previous record. Base and target can be identifiers or `{id, revision}`. With no claims, the statement becomes one claim supported by the supplied sources. The result is the saved proposal with its ID, draft revision, controller and duplicate hints from visible drafts of the author. A13 uses `create_proposal(ctx, data)` with the same shape.

```json
{"type":"correction","statement":"The source records the position in millimetres.","base":{"id":"prism","revision":4},"target":"prism","time":"2026-12-20","claims":[{"id":"unit","text":"The unit is mm.","evidence":["e-1"]}]}
```

**P04 · List drafts.** Optional filters are `owner`, `type`, `stage`, `date` (UTC date), `scope`, `limit` and `cursor`. Returns `items` with metadata, reason and next action, plus `next` for pagination.

```json
{"type":"correction","stage":"draft","date":"2026-12-20","limit":20}
```

**P05 · Show a draft.** Returns the selected `proposal`, field-level `diff` against its previous revision, `currentRevision`, current `nextAction` and `decisionId`. Omit `revision` to see the current draft.

```json
{"id":"p-1","revision":1}
```

**P06 · Revise a draft.** An owned draft or a proposal returned for changes takes the exact current revision, a reason, an optional response, and replacement content. Supply the intended claims and sources in the replacement. The result contains `proposal` and `invalidatedRevision`. To change a P01 measurement, open a fresh receipt. To withdraw an applied claim, create a new withdrawal proposal for review.

```json
{"id":"p-1","revision":1,"reason":"Specify the edition","replacement":{"statement":"Edition 4 records the unit as mm.","sources":["e-1"]}}
```

**P07 · Check a draft.** Returns `checkId`, `proposalId`, draft `revision`, `eligible`, claim-level `blockers`, duplicate hints, known contradictions and the evidence revision map. Known contradictions include explicit attachments and competing numerical values from the same author for the same measurement target, base and unit. Independent factual and lineage judgments belong to review. If the author started L02, complete every required answer first. P07 and P08 both reject incomplete or stale questionnaires with a conflict.

```json
{"id":"p-1","revision":2}
```

**P08 · Submit a checked draft.** Takes the exact draft revision and its `checkId`. Rechecks support eligibility and evidence revisions before creating a pending proposal and opening its review in the same transaction. Returns `proposalId`, `revision`, `status`, `submitted` and `reviewId` on success. A stale evidence check returns `submitted: false`, a reason and the current blockers. The pending proposal records `evidenceRevisions` for the decision layer. At decision time, call `eligible(ctx, row)` and recheck the assessment against its own evidence binding.

```json
{"id":"p-1","revision":2,"checkId":"check-1"}
```

**P09 · Withdraw a pending submission.** Takes its revision and a reason. Returns `proposalId`, the current `revision` and `status`. If a decision already exists, the response includes `decisionId` and leaves the decision effective.

```json
{"id":"p-1","revision":3,"reason":"The contributor withdrew the proposed correction."}
```

## Evidence actions

Each claim needs authenticated supporting evidence in retained custody with current cite and retain rights. External references may supplement that support. Source identity, edition, digest, origin and upstream evidence IDs are kept even when a use is restricted.

The service stores citation metadata and operator attestations. Keep passages and protected source material in approved custody. Supply a citation locator such as a page or table reference. The service treats the locator as data and performs no network or filesystem lookup. P13 and P14 require a scoped grant for a human or a dedicated agent registered with the `verifier` mandate. Founders use their existing authority. A dedicated agent uses its own ID as controller. Verification and renewal require independence from the evidence registrant's identity and controller. A human must restore a restriction imposed by a human, including restrictions recorded before verifier mandates. A founder restriction requires founder authority to restore. A verifier lifting its own restriction cannot undo a prior human refusal or extend the human expiry for that use. For older evidence the current reader reconstructs these limits per use from retained decisions. Historical snapshots remain unchanged.

Among dedicated agents, drafting and changes to a proposal require the `author` mandate. The owner and revision checks apply to these agents. Evidence registration is separate from authentication and begins with all uses disabled.

**P10 · Register evidence.** Requires `source`, `edition`, SHA-256 `digest`, `locator`, `custody` (`retained` or `external`), `origin` and all five boolean `rights`. Optional `upstream` lists already registered evidence IDs in the scope. Returns `evidenceId`, `revision`, `verificationId`, `authenticated: false` and current rights, which begin disabled.

```json
{"source":"Laboratory report","edition":"edition-4","digest":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","locator":"page 8, table 2","custody":"retained","upstream":[],"origin":"lab-observation-4","rights":{"cite":true,"retain":true,"display":false,"translate":false,"redistribute":false}}
```

**P11 · Inspect evidence.** Takes `id` and a `purpose` named by one of the rights (default `cite`). Returns scoped identity and provenance metadata, effective rights, `allowed` and `omissionReason`. The locator is returned only under a current citation right.

```json
{"id":"e-1","purpose":"display"}
```

**P12 · Attach evidence.** Takes draft ID, current revision, `evidenceId`, `role` (`support`, `contradiction` or `context`) and, for support on a multi-claim draft, `claimId`. Returns the successor `proposal`, the `attachment` with recorded origin and upstream lineage, and the `invalidatedRevision`.

```json
{"id":"p-1","revision":1,"claimId":"unit","evidenceId":"e-1","role":"support"}
```

**P13 · Restrict a use.** Takes evidence ID, current revision, `operation` (one right), `reason`, optional `basis` (defaults to the reason) and `reviewDate`. The review date records when to revisit the restriction. Returns the new `revision`, current `rights`, `restrictionId` and `impact`. Impact reports directly and indirectly affected in-scope proposals, whether claims still have retained support, and hold or recheck dispositions for reconciliation. The decision and projection layers apply downstream effects.

```json
{"id":"e-1","revision":2,"operation":"retain","basis":"custody-review-8","reason":"Custody permission was withdrawn","reviewDate":"2027-01-02"}
```

**P14 · Verify or restore a use.** Takes evidence ID, current revision, `restrictionId` (the `verificationId` for a new registration), `rights`, `reason`, `verification` (a custody or permission review reference) and optional `validUntil` (future Unix seconds). Initial verification requires all five rights. Restoration can renew rights covered by the referenced event. Other active restrictions continue to apply. Returns `restorationId`, the new `revision`, effective `rights`, `unresolved` uses and `impact`.

```json
{"id":"e-1","revision":3,"restrictionId":"restriction-1","rights":{"retain":true},"reason":"Custody authority confirmed renewed permission","verification":"custody-review-9"}
```
