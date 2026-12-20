# Programme target allocation

Use a scoped actor on the private instance. Acquisition targets represent shared gaps. They preserve the resolved identity, predicate, qualifiers, language, period, intended use and access scope. Different requesters may contribute to the same target. The queue keeps their wording, receipts and identities private.

## Review a programme's queue

Send `GET /v1/targets/queue?programmeId=PROGRAMME`. Set `planId` to inspect a particular plan revision lineage when a programme has multiple possible heads. The response identifies the selected plan and its current revision. Use the same query with the returned `next` cursor to continue. Start again if the queue changes between pages.

Eligible targets come first, followed by blocked attachments and other candidates in the domain. Within a group the order is due rights review, recheck and new work, then the eligible class with the largest capacity-share deficit, the current A24 priority, the oldest due date, creation date and stable target ID. Unknown priority follows known priorities, including zero. The order explanation includes the selected class, the current assessment and the observation window used for share accounting. An authorized temporary override stops contributing when it expires. The queue lists blockers such as pending approval, missing attachment, inactive need, a reservation awaiting reconciliation, or insufficient capacity or budget. Current automatic coverage is checked again when a worker claims an attempt.

Provisional subjects require identification before reservation (`subject_qualification_required`). Confirming an automatic target without changing it preserves the coverage check at claim time. During a transition from historical question identifiers to named predicates, `legacy_target_pending` holds potentially overlapping work for the same subject, language, period, use and domain until the competing allocation is resolved. This may also delay a different property while the older format cannot distinguish the two. Reconcile both usage and effect before retrying.

## Prepare target attachments

Send `POST /v1/plans/PLAN/targets` with the exact pending plan revision and the full proposed list. Each item takes the target ID, the target revision displayed in the queue, and the proposed run amount in the provider's capacity unit.

```json
{
  "revision": 1,
  "reason": "Add the two reviewed coverage gaps",
  "targets": [
    {"id": "target-a", "revision": 2, "amount": 12},
    {"id": "target-b", "revision": 1, "amount": 18}
  ]
}
```

The operation creates a new revision of the same plan and opens an independent review for it. Inspect the new revision and approve it through the ordinary decision flow before starting work. Send an empty list to remove all attachments from an undecided plan. Prepare a separately reviewed successor through the plan workflow to change an already approved plan.

## Start and reconcile work

For an approved plan with attachments, request a run with the amount reviewed for the intended group of targets. The queue's ranking determines which eligible attachment with that amount receives the run. The job, its capacity reservation and its target reservation share the same attempt. An active reservation blocks another assignment of the same target across programmes. The receipt credits matching approved programmes in the domain while recording one charge. A plan with an empty attachment list uses the ordinary acquisition workflow.

At claim, the worker rechecks the approved revision, capacity, current priority restrictions, exact target identity and whether the need is still current. For an automatically qualified target, the worker also needs access to the authorized reading projection. If the projection no longer confirms that gap, use request qualification to record the new coverage. Explicitly qualified or imported needs use their current shared bindings. A claim refusal leaves the attempt queued for an authorized stop and settlement.

Settle stopped or finished work through the capacity receipt. A target stays locked while usage or effects are unknown, even when the reservation has expired or usage has already been settled. W04 can confirm effects separately by repeating the settled amount. Confirmed absence of effects releases the target when usage is known. A completed attempt or a confirmed applied effect blocks repeat work on the same target revision. An explicit retry still requires the current need and authority. Reporting a completed investigation does not satisfy a request or admit knowledge. Continue through request qualification and the relevant knowledge review.
