# Reviews, decisions and appeals

Call `v1_decisions.handle(ctx, data)` with a transport-authenticated actor, the
operation ID in `ctx.op` and a validated domain. The caller starts
`BEGIN IMMEDIATE`, commits successful operations and rolls back errors. The
transport supplies the path value as `id`, checks idempotency and records the
operation receipt. The module records revisions of subjects, reviews, decisions,
jobs and effects through the shared context.

Use Unix seconds for times and durations. Revisions are positive integers
except the configuration revision, where zero denotes the built-in settings.
Replace illustrative IDs and revisions below with values from the previous
response. Supply identifiers and JSON values as shown.

| ID | Example body with path parameters | Result |
| --- | --- | --- |
| D01 | `{"kind":"proposal","conflict":false,"limit":20}` | Page of review summaries and conflict codes. Optional filters are `kind`, `risk`, `priority`, `actor` (current assignee) and boolean `conflict`. Use the returned `next` as `cursor`. |
| D02 | `{"id":"review-song","revision":1,"duration":600}` | Review with an assignment ID, authenticated assignee, expiry and evidence digest. The lease accepts 1–86,400 seconds. |
| D03 | `{"id":"review-song"}` | Exact subject revision, changed fields against the current subject, evidence and assessment currency, controlling and applied IDs, and current settings. An optional `dependency` with `kind` and `value` previews affected decisions and returns `dependencyDigest`. |
| D04 | `{"id":"review-song","revision":2,"assignmentId":"assignment-1","evidenceInspected":["edition-page"],"findings":[{"claimId":"date","verdict":"supported","evidence":["edition-page"],"reason":"Dated primary record."}],"recommendation":"approve","reason":"The event and date match.","uncertainty":"None identified."}` | Updated review with the assessment and frozen evidence revisions. Findings use `supported`, `contradicted`, `insufficient` or `ambiguous`. Optional `dissent` and `uncertainty` retain the reviewer's qualifications. Use `abstain` when the reviewer cannot provide the requested assessment. |
| D05 | `{"id":"review-song","revision":2,"assignmentId":"assignment-1","reason":"I contributed to the source edition.","disposition":"recusal"}` | Queued review with release details. Use `release` for an ordinary release, or omit `disposition`. |
| D06 | `{"kind":"proposal","subjectId":"song","revision":3,"reviewId":"review-song","reviewRevision":3,"outcome":"approve"}` | Persisted preview bound to the exact subject, review, authority, predecessor, expiry and effects, or a blocked result with a reason. |
| D07 | `{"previewId":"preview-first","reason":"The retained edition supports the claim.","effectiveAt":1800000000}` | Recorded first decision. Omitting `effectiveAt` uses the session time. |
| D08 | `{"kind":"proposal","status":"applied","actorKind":"human","from":1799999000}` | Page of decisions. Also accepts `subjectId`, `outcome`, `model`, `grantId`, exclusive `to`, `limit` and `cursor`. A `status` of `recorded` can include a superseded decision, identified by `successorId`. |
| D09 | `{"id":"decision-first"}` | Requested decision, controlling and effective IDs, applied revision, effects, and current and predecessor assessments where available. The article pointer follows the current revision. Only a true `producedCurrentArticle` connects it to the requested decision and its applied proposal revision. |
| D10 | `{"id":"decision-first","reason":"The edition uses a different date convention.","evidence":["edition-page"],"requestedReview":"Compare the original chronology."}` | Challenge receipt in the adjudication queue. |
| D11 | `{"id":"decision-first","revision":4,"configurationRevision":0,"requestId":"chronology-2","scope":"comparison","reason":"Compare the chronology.","challengeId":"challenge-1"}` | Linked review and queued reassessment job. The current effect stays in force. Use `scope:"replacement"` when a fresh assessment may support a successor. Supply `sampleId` when the decision is part of a frozen audit sample. Selective reassessment also takes the exact `dependency` and `dependencyDigest` from D03. |
| D12 | `{"id":"decision-first","previewId":"preview-second","reason":"The independent review supports the correction."}` | Linked successor with a fresh replacement assessment for the exact predecessor. D06 supplies the preview and outcome. |
| D13 | `{"id":"decision-second","decisionId":"decision-second","revision":4}` | Applied decision, updated subject and its effect receipts. Both decision ID and subject revision are required. |
| D14 | `{"id":"decision-second","target":"wiki"}` | Effect receipts. Omit `target` for all targets. |
| D15 | `{"id":"decision-second","receiptId":"effect-wiki","revision":2,"reason":"The projection store is available."}` | The failed current wiki receipt requeued for retry. |
| D16 | `{"kind":"proposal","from":1799999000,"to":1800001000,"size":20,"seed":"december-review"}` | Frozen sample with ordered strata, classified population and selected IDs. Optional `decisionIds` restricts the population to explicit IDs. The interval includes `from` and excludes `to`. |
| D17 | `{"id":"sample-december"}` | Coverage, completed review denominator, disagreements, corrections, unresolved decisions and elapsed time. The population estimate uses stratum weights and is available when every populated stratum has completed reviews and the population is fully classified. |
| D18 | `{"rule":"independent-items-v1","limit":5,"items":[{"kind":"proposal","subjectId":"song","revision":3,"reviewId":"review-song","reviewRevision":3,"outcome":"approve"}]}` | Persisted batch preview with digest, eligible items and excluded conflicts. The upper bound is 50 explicit subject revisions. |
| D19 | `{"batchId":"batch-preview","digest":"returned-digest","items":[{"kind":"proposal","subjectId":"song","reason":"Independent assessment verifies chronology."}]}` | Completed recording job with per-item decision IDs or refusal reasons. Apply recorded decisions separately with D13. |

## Authority and state changes

The outcomes are `approve`, `decline`, `request-changes`, `hold` and
`exclude`. Only humans can permanently exclude a subject. The corresponding
subject states are `approved`, `declined`, `changes`, `hold` and `excluded`.
For agent reviewers, including those registered without an editorial role, the D04 grant and current controller are checked again at preview, recording and application. Resolve a suspension or obtain a fresh eligible review before retrying.

The transport supplies trusted actor IDs, controller IDs, actor kind, founder
status and actions. Dedicated agents also carry their registered editorial
mandate and use their own actor ID as controller. These agents need the
`reviewer` mandate for D02, D04 and D05 and the `validator` mandate for D06,
D07, D12, D13, D15, D18 and D19. The named actions still require live,
domain-scoped grants. Any available grant identity and revision can be carried as
`grantId` and `grantRevision`. The current validator must retain the recording
and application actions. Batch validators also retain the batch action.

Applications require the recorded validator, a current independent assessment,
unchanged evidence, satisfied rights checks and an effective date that has
arrived. A supported claim must cite inspected evidence attached to that claim,
including an authenticated, permitted retained reference. The same check
traverses upstream evidence. Proposal approvals also require
`v1_drafts.eligible(ctx, row)` and the lineage assessment for each claim.
Authors see the recorded decision reason in tracking and their inbox.

The assignment expires at its stated deadline. The submitted assessment and any
preview based on it expire with that lease. A stale assessment can be replaced
through a fresh assignment. Founders' decisions require founder authority for
replacement. Human decisions require a human validator for replacement.
An applied decision stays on the subject until a controlling successor is
explicitly applied. A pending predecessor stops controlling the subject as soon
as its successor is recorded. Failed or queued wiki effects of a replaced
decision are marked superseded.

A human with D11 may reopen a decision for comparison or replacement. A
dedicated reviewer or validator with D11 may reopen an automated decision
when independent of the author and when the decision and subject are eligible
for automation. A dedicated validator may retry a failed effect of an
automated decision with D15 subject to the same decision protections.
For a reassessment opened or performed by a dedicated agent, the new reviewer
must be independent of both the preceding decision's reviewer and its
validator. Replacement still requires a fresh replacement assessment for
the exact predecessor and a validator independent of the author and current
reviewer. A comparison preserves the controlling decision.

Scores for sampled disagreements are measured against each selected decision's
first completed sample assessment. A correction requires a differing outcome
from an applied successor linked to a completed sample assessment. Decisions
with only incomplete assessments remain in the unresolved count.

## Integration

Use `open_review(ctx, kind, row)` from the drafts or programmes handler after
saving the exact pending revision of a proposal, plan or result. The function
returns the existing case if that revision already has one. Preserve the
subject's `authorController` and provide claims as
`{"id":"date","text":"The event took place on this date.","evidence":["edition-page"]}`.
Include any subject-level evidence IDs under `evidence`. Outcome restrictions
and content guards still apply to assessments of a reopened subject.

The private configuration adapter can store a scoped
`adjudication_settings` record with ID `current` and permitted references
`roleSettingsId`, `guideId`, `policyId`, `model` and `provider`. D03 exposes
the current revision and D11 freezes it in the new comparison job. The
reassessment job records the linked review's completed assessment. Dispatch and
role execution belong to the supervisor integration. Dependency previews
resolve known IDs within the domain for `evidence`, `edition`, `assertion`,
`guide`, `policy` or `model`. They preserve missing evidence and cycles from
the frozen assessment. Assertion IDs are scanned in the selected domain. A
D11 request still binds a single explicit decision and revision.

D13 records the subject outcome and a wiki receipt. When the adapter evaluates a native article, `readerVisibleAtApply` records whether it produced a readable projection at that moment. A completed wiki effect can still be private when display rights are absent or the subject belongs to another domain. D03 and D09 also conceal historical citation details once current permission expires. An omitted flag gives no visibility guarantee. Check R01 and R02 for current access. The local adapter checks live authority and resolves the new article inside a savepoint. Look up failures with D14. D15 retries only the selected failed effect. Source restrictions apply on each read. A supplementary citation can disappear without hiding claims whose reviewed support is still valid.

Run the standalone suite from an integrated checkout with
`python3.12 -B app/tests/v1-decisions.py -v`. It uses a fresh SQLite database in
a temporary subdirectory of the working directory. Set `V1_DECISIONS_TEST_ROOT`
to select a different authorized directory. The suite exercises draft
eligibility and the shared revision store with simulated actor contexts.

## Following reassessment

Open the job status to see its state, attempts and any requested stop. After abstention, another eligible reviewer can claim the queued case. Existing completed jobs remain historical. Use an authorized D11 for a fresh comparison if needed. A stop request prevents a new claim or assessment. For a running job, wait for confirmation before considering it stopped. A frozen sample keeps its original decisions. Follow the decision link to check which actions are available.
