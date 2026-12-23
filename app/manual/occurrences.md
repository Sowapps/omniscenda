# Programme occurrences

An acquisition plan can include a schedule in its reviewed revision. A01
accepts the object at the top level and A04 accepts it under `changes`. A04
can remove a schedule by sending `"schedule": null`. A plan with no schedule
can still use explicit run windows through A08 and W01.

```json
{
  "startLocal": "2026-12-21T09:30",
  "windowSeconds": 3600,
  "amount": 20,
  "priority": 5,
  "exceptions": ["2026-12-25"]
}
```

- `startLocal` is a Gregorian local date and minute in the plan's IANA
  `timeZone`. For `once`, this is the only start. For `daily`, subsequent
  starts retain the wall time. For `weekly`, they also retain the weekday.
- `windowSeconds` is an elapsed duration between 1 and 86,400 seconds.
  The deadline shortens the final window to end at the deadline. The start
  is inclusive and the end is exclusive.
- `amount` is a positive integer in the approved provider's capacity unit, at least three for a Codex plan with commissioned author, reviewer and validator,
  bounded by the plan's per-run limit. The current programme budget, grants
  and observed capacity apply at submission.
- `priority` is an integer from −1,000 to 1,000 and defaults to zero. A larger
  number sorts first among due rows in the selected set.
- `exceptions` defaults to an empty list. Up to 100 distinct local dates
  may be excluded. Each must fall on a scheduled date of a recurring plan.

An impossible local time is skipped. When the clock repeats a local time,
the first occurrence of that time supplies the start, and the normal
daily or weekly slot key permits one run. A one-time schedule requires a
valid start before its deadline. The preview considers the latest nominal
start reached per plan. After sleep, that occurrence can be submitted while
its window is open. An exception, a clock gap or a closed latest window
does not revive an earlier occurrence. Resume after an operational pause
uses the same rules.

## W11 · Preview occurrences

Use `GET /v1/occurrences?planIds=plan-a,plan-b` with 1 to 30 distinct plan IDs
from the same authorized domain. The normal controller needs W11 and W01. A scoped personal operator also needs A03 for other creators' windows. A [named supervisor](campaign.md#supervision) with W11 may preview across creators in its domain. Opening
a due window also requires A08 authority and both run ceilings. The
simulator leaves jobs, reservations, and receipts unchanged. Each due row
is evaluated independently against current commitments. The result is
advisory. For example, attached target eligibility is checked on submission
through A08.

The result contains `asOf` (Unix seconds) and `items`. Each item carries
`planId`, `planRevision`, `timeZone`, and `state`. Scheduled items include
`priority` and `nextWindow` (the next configured window or null). A window has
`localStart`, `windowStart`, and `windowEnd`. A current real slot also has
`occurrence`. The available states are:

| State | Meaning |
| --- | --- |
| `unscheduled` | Explicit-window workflow. |
| `future` | The first nominal start has yet to occur. |
| `skipped` | A date exception or impossible wall time suppressed the current start. Includes `localStart` and `reason`. |
| `expired` | The deadline rules out the latest nominal start. |
| `missed` | The selected window has ended without a recorded job. |
| `blocked` | Current authority, plan state, capacity, or an incompatible binding prevents submission. Includes `reason` and any known `expectedShortfall`. |
| `recorded` | A compatible job already exists. Includes `jobId`. |
| `due` | The current window can be submitted. Includes `amount`, `provider`, `expiresAt`, and `expectedShortfall` of zero. |

Due rows precede the other rows. Within each group, order is descending
priority, then ascending current window start and plan ID. A missing
current window sorts after a dated one at the same priority.

## W12 · Submit one occurrence

Use the plan ID, revision and exact start from a due row. Send a transport
idempotency key and reuse it for the identical request after a lost reply.

```json
{"planId":"plan-a","revision":2,"windowStart":1797841800}
```

A named supervisor uses scoped W12 and A08 authority without W01. For a normal controller, W12 verifies W01 and A08 grants and their ceilings, as well as the W12
ceiling. W01 and A08 perform the same plan, capacity, and reservation checks
used for explicit windows. A successful response contains the A08
`job` and `reservation`, optional `allocation`, and `replayed` for direct
occurrence replays. Submission only queues work.

The domain and programme share the normal A08 slot key across plan
revisions. A compatible A17 reservation retains its ID, amount and expiry.
A new reservation expires by the earlier of the run window end and all
current capacity-window ends. A conflicting, expired, or unresolved binding
requires the existing operator controls. A refusal creates no new
commitment. If authority or capacity is restored in time, retry the same
occurrence. After the window, an identical compatible job can still supply
its receipt. W04 and O17 govern usage reconciliation and attempt recovery.

A08 remains the manual entry point. An authorized operator can explicitly
supply an approved run window and obtain an A08 receipt, even on a date
excluded from the automatic schedule. Its existing plan and period limits
apply. A manual and a calculated submission for the same period share
one binding. A differing binding is refused.
