# Operate a scheduled acquisition

To ask for a knowledge by its title alone, open `/admin/knowledges`, write one title a line, choose a time or leave it empty, then launch. The [exchange chapter](../../docs/specifications/current/exchange.md#acquiring-by-title) gives its rules. The rest of this page covers programmes with prepared sources and claims.

## Coverage and additions

Start with the exact title and scope. Decide which missing explanations matter to the reader. Include context and interpretation of measurements where useful. A short article can be adequate. Avoid unsupported detail and repetition. Supply up to 24 distinct essential questions in A01 `questions`. A new article without explicit questions gets a general adequacy check. The author, reviewer and validator answer independently using the commissioned sources. A required question must be supported. Any role can flag another essential gap. An optional or uncertain extension stays visible for later review. A source gap in the submitted assertions still blocks publication.

For an addition, set `enrich` to an object with the current article `id` and integer `revision`, use `recurrence=once` and supply explicit questions. Describe the approved context and scope of the addition. Review the existing article first. Public reading rights do not allow sending the incumbent article to a model. Only the approved brief, target reference and authorized evidence are used. Existing content is preserved by the application. Reviewers assess the added material. Never infer permission to correct an article from a matching title.

The supported path adds cited French prose to an existing native or first installed edition without a custom composition. A new approved plan is needed for another target. A prior local overlay, restricted evidence or a conflicting publication needs reconciliation. Check the programme result and D09, the visible article and its previous revision, then the separate delivery receipt. Do not retry an uncertain paid call. See [the office](programmes-web.md) and [the contract](programmes.md).

## Supervision

A founder registers a dedicated O03 agent with `supervisor=true`, its own controller and no editorial role. Grant only the approved domain, actions, ceiling and expiry with O07. Use A02 and A03 for the shared agenda and detail, W11 for windows, A09 for runs and A16 for capacity. O01 and O06 describe the caller and its grants. No personal request inbox or editorial source content is needed.

Use a separate read-only identity for the browser. At `/office/inspection`, sign in over HTTPS. The inspection cookie lasts at most 15 minutes. Open `/admin/acquisitions`, filter by creator or deadline and inspect a programme. Logout ends the session. A suspended identity or revoked grant loses access. The inspection cookie cannot exercise a write, even if a bearer key is also supplied.

For separately authorized API control use another supervisor key and the [normal transport](transport.md). Grant A05 for simulations, A06 for pause and A07 for eligible resume. A04 proposes a reviewed successor changing schedule, deadline, recurrence, time zone or limits. It preserves the originating creator. W12 and A08 allow queueing within the granted ceiling. A08 also permits explicit windows, so withhold both actions for monitoring. No supervisor grant overrides protected human pauses, approval, capacity or independent review.

## Launch and follow

1. Commission the author, worker, reviewer and validator in the general domain. Use the [provider](provider.md) service account, approved [role settings](roles.md), an acquisition policy and current authorized passages. Configure current request capacity and protected margins using A25. Refresh observations before their expiration. Never assume that a missing reading means unlimited capacity.
2. The author creates an A01 Codex plan with the exact French article title, scope, sources, claims, policy, approved role revisions and a [schedule](occurrences.md). Reserve at least three requests per occurrence. Obtain the independent plan decision. Revisions require a new decision. An existing article needs a separate correction process.
3. In the office a personal operator with the required authority opens **Research programmes**, selects the approved plan, checks the due window and chooses **Launch this occurrence**. A non-founder operator needs A02, A03, W11, W01, W12 and A08 with sufficient ceilings for this journey. The receipt confirms queueing. With the commissioned worker running, due windows can also be queued automatically. No open browser is needed. A missed window is never backfilled. Use pause to block further work.
4. Check the programme progress, attempt, applied decision, reader visibility and Git receipt independently. Investigate held results and unresolved charges before resuming. Never repeat a provider call on the assumption that an interrupted request was free.

## Worker setup

Use the release runtime with private instance access. Keep four owner-only service files named `author.key`, `worker.key`, `reviewer.key` and `validator.key` outside the instance, public paths and repository. Use distinct named editorial actors with their matching roles. Only the worker is a service controlled by the author. Never supply founder credentials. Scope actions to the minimum needed. The execution preflight uses the required grants in [the worker](../bin/v1_campaign.py). On restricted instances grant R02 to the author and validator before dispatch. The ordinary single-turn runner cannot claim a three-role plan. Grant A02 for following, A01 for plan creation and appropriate evidence and reader grants for preparation. The worker needs current assignments, quota and grants for the full execution window.

Run from the application root. The following preview checks configuration and approved revisions without scheduling or model calls. Check the provider separately with `python3 -IB bin/model_adapter.py` in the worker environment. Set `OS_MODEL_NAME` and select the [worker login](provider.md#prepare-a-worker). An availability check cannot prove successful generation.

```sh
python3 -IB bin/v1_campaign.py --home /private/instance --keys /private/actors --follow PROGRAMME_ID --source iw1 --outbox /private/outgoing --receipts /private/proofs
```

Choose up to 30 explicit programme families with repeated `--follow`, or pin exact plan revisions with repeated `--programme PLAN_ID@REVISION`. Following selects the current approved revision of the same family and author. Preserve the three handoff options together for Git delivery. Omitting all three leaves publication local.

Only after commissioning, append `--run` for one pass, or `--run --watch 3600` for a bounded service. A host timer can start a single pass every minute with overlapping starts suppressed. The instance lock excludes concurrent campaigns. Watch mode admits one job per pass and waits 30 seconds between passes. Its admission horizon is at most one day. Let in-flight calls settle. Keep redacted JSON records in private logs. Inspect each programme in the report, including unavailable families. Other eligible programmes can proceed while one is blocked. On nonzero exit stop automatic retries and reconcile the recorded attempt, charge, decision and export state. A blocked or missed occurrence in the idle report needs inspection.

## Interrupted work

On each pass inspect the owner-only records in the instance. Files named `campaign-pending-JOB.json` identify unfinished operations. The latest phase, attempt, subject and request digest help match A09, the worker and usage reports, review receipts, D09 and the export paths. The file appears before the first claim. A pending record blocks redispatch for that family across restarts. Completed and held records become `campaign-JOB.json`. These files may include private findings. Include them in private backups and never copy them to the inbox.

After interruption, pause that family, stop its service and verify the actual charge and effects. Compare provider receipts and A18 settlement, then resolve the existing review or decision within OS. For a transfer gap, match the exact decision, visible revision and digest to the Git receipt. Obtain a fresh authorized handoff only if the previous send is resolved. Preserve the journal with reconciliation evidence in private archival storage outside the pending path before resuming the programme. Never edit a charge or delete evidence to clear a block.

## Publication boundary

The commissioned author produces supported claims from the supplied passages. Separate reviewer and validator turns assess the exact claims and article under current rights without seeing each other's verdict. Both run for complete evidence even if one refuses. The campaign retains the reasons and holds on any disagreement. Only an eligible result with a lead and supported sections proceeds through the normal application reviews, source bindings and decisions. Raw prompts, keys and private evidence stay off the public repository. Usage fields depend on the provider. Missing observations, including reset counts, are unknown.

After local publication the worker writes a short-lived single-article packet and a separate digest receipt into different owner-only directories. Deliver them through independent authenticated channels to the Git writer within five minutes. A digest alone does not authenticate the sender. A partial export or expired packet requires reconciling the published identity before a new authorized export. Monitor later withdrawal signals. The Git writer confirms the remote branch separately. Approval of a publication does not promote code or content to main.
