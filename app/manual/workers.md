# Acquisition worker controls

These commands address an authenticated, scoped V1 instance. The examples use
illustrative identifiers, revisions and Unix timestamps. Substitute values from
the approved plan and current job. Send a unique transport idempotency key with
each POST and reuse that key when replaying the identical request.

The operator supplies explicit windows for an approved plan revision. A plan's
time zone and cadence identify its occurrence. Priority and capacity allocation
across request targets are supplied by the existing planning workflow.

## W01 · worker:due

Simulate due work with `POST /v1/worker-windows` and this body.

```json
{"mode":"simulate","windows":[{"planId":"plan-1","revision":2,"windowStart":1800000000,"windowEnd":1800000360,"expiresAt":1800000240,"amount":20}]}
```

A simulation is read-only and evaluates each candidate against current
commitments. It reports due, blocked, future, missed, recorded or occurrence
already bound. Simulated windows are independent and do not reserve capacity.
Set `mode` to `execute` with exactly one open window to call A08 and persist the
job and its reservation. An identical bound occurrence returns its existing
receipt. Execution requires W01 and A08 authority and observes both ceilings.

## W02 · worker:heartbeat

A restricted reader installation requires R02 for a worker checking
automatically assessed targets. Grant it explicitly in the intended
domain. Replaying a lost A27 response does not renew the lease. The
original receipt is returned only while the same worker, host, authority
and attempt still cover the entire original deadline. On a refusal,
inspect W05 and the current grants before any further work.

After A27 issues the worker's lease, send `POST /v1/jobs/job-1/heartbeats`.

```json
{"revision":3,"attemptId":"attempt-1","hostId":"worker-host-boot-1"}
```

Use the same worker identity, controller and host identifier as the claim.
Use a host identifier unique to the worker runtime and retain it with its
receipt. Each successful heartbeat returns the current job revision and the
lease expiry. A lease is bounded by the run, reservation, quota refresh,
current grants and account expiry, with at most five minutes per heartbeat.

## W03 · worker:release

To transfer an unstarted attempt, send `POST /v1/jobs/job-1/handoffs`.

```json
{"revision":2,"attemptId":"attempt-1","action":"transfer","workerId":"worker-2","hostId":"worker-host-boot-2","reason":"Move queued work to the replacement service"}
```

A manager must authorize the destination. It needs A27 and A08 authority and
sufficient capacity within the same controller. The addressed worker still
claims the attempt through A27. Use `action: "release"` with the current
revision, attempt and reason and omit the destination to stop a job. Release of
a never-started job returns unused capacity. Release after a claim retains the
reservation as uncertain until the usage receipt arrives. A dispatched attempt
must be released and reconciled before an explicit O17 retry.

## W04 · worker:recover

Send `POST /v1/worker-recovery` to advance a bounded recovery sweep.

```json
{"limit":30,"reason":"Inspect expired attempts and pending usage"}
```

Pass the returned numeric `next` as `cursor` while it is present. For a known
restart, include `restartHost` with the previous runtime identifier to stop
its running attempts. After a sweep, reconcile a stopped or completed job with
another POST.

```json
{"id":"job-1","revision":5,"attemptId":"attempt-1","reservationRevision":2,"actual":17,"reason":"Confirm late meter receipt"}
```

Use `actual: null` for unknown usage. The scoped human or meter service needs
A18 authority. A human manager can additionally record `effect: "none"`,
`"applied"` or `"unknown"` after checking the relevant records. To confirm
effects after settling usage, repeat the confirmed `actual` with the current
job and reservation revisions. A shared target stays locked while effects are
unknown. A late meter receipt never applies content. A confirmed overrun is retained at its full
amount and requires operator review. O17 may queue a fresh attempt only with
settled in-bound usage, confirmed absence of effects, an open window and
current authority. Recovery never dispatches, replays a missed window or
restarts a job. Use A18 for an unattached A17 reservation.

## W05 · worker:queue

Use `GET /v1/worker-queue?status=queued&limit=20`. Omit the status to see
reconciliation and overrun entries first, then eligible queued jobs, running
jobs and other entries by window start and stable job ID. Use `id=job-1` on
its own to see one job. Each entry shows the latest attempt, checkpoint,
window age, active or unresolved commitment, confirmed usage and recovery
options. Usage includes both the current attempt and totals across attempts.
`reconcile-effects` identifies a stopped or failed attempt whose effects
remain unknown, including after usage settlement.
An opaque `next` can be passed as `cursor`. Refresh the list from
the start when job states change.
