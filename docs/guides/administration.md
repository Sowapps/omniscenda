# Administer one OmniScenda instance

Start with the exact instance and the action to perform. A FORGE working instance, a hosted FORGE site and production can each have a different database, authority and knowledge edition. A shared code revision does not establish that they share accounts.

## Check access before acting

1. Select the expected site from the protected handover record. Check the HTTPS origin and any outer gateway. Retrieve `GET /openapi.json` to identify advertised interfaces. A public response, a ready probe or the Office login screen proves no account access.
2. With the named agent's credential supplied by the approved client, use [O01 and O06](../specifications/current/access.md#supervisor-identity-and-limits). Match the expected actor and supervisor flag, selected domain, granted actions, ceilings and expiry. Check revocations. Do not copy credentials into prompts, arguments, URLs, logs or Git.
3. Use a separate [inspection identity](../../app/manual/campaign.md#supervision) at `/office/inspection` for browser reads. The session expires within 15 minutes. Use the designated API identity for authorized controls. The founder, an editorial agent and a hosting account cannot substitute for a successful check as the supervisor.
4. Record the observed instance, actor reference, scope, time, expiry, authorization owner, custody reference and last verified result privately. At handover check them again. A receipt from a different host or operator cannot establish current access.

| Observation | Interpretation and next step |
|---|---|
| Correct actor, required action missing | Authentication succeeded. Check the selected domain, role eligibility and grants. An action outside the role requires a design decision before delegation. |
| Missing key or HTTP 401 | Identity unconfirmed. Verify the origin first. The authorized founder can check the paginated O02 directory by verified reference, including suspended, expired and unkeyed identities. No automatic registration. |
| HTTP 403 | Identify whether the gateway, origin check, account suspension, role or domain refused access. Do not assume the account is absent or change clients to evade the denial. |
| Timeout, unknown destination or incomplete directory | Report unknown and retain the prior evidence with its timestamp. Do not reuse the credential on a different destination. |
| Existing account without a usable credential | Follow [account recovery](../../app/manual/accounts.md#credentials-on-a-recovered-instance) when applicable. A suspension and a lost key are different problems. A personal renewal route cannot rotate an agent key. |

## Bind the instance

For an authorized installation the owner selects a unique, stable instance ID and the supervisor's verified reference. They create a separate service actor under founder control (O03), grant only H01 to it in the chosen domain (O07), and bind its actor ID as `observer`. The owner installs an owner-only `administration.json` in the private instance directory. It contains four identifiers, `instance`, `domain`, `identityRef` and `observer`. A clone must have a distinct binding. An instance identifier and remote address name a logical installation. They cannot distinguish a physical copy retaining both. Use `--home` or `OS_PRIVATE_HOME` for the same installation when running the local exchange command. After a lost reply check H03 `service.observedCommit` for presence at that address. Only an acknowledged push advances `sentCommit`. Rotate or revoke lookup access separately from the supervisor and check the binding after a restore.

The supervisor needs its own H01 grant alongside its permitted operational grants. An owner-only JSON client profile outside the checkout contains the same first three identifiers, the trusted HTTPS `origin` without a path and absolute `keyFile` and optional `lookupFile` paths. Each points to a separate private, owner-only credential. HTTP is for numeric loopback trials only. Run `python3 -IB app/bin/admin.py PROFILE identity`. No redirect is followed. Verify identity before and after a client transfer. The observer never executes commands in place of the supervisor.

Only a verified and bound supervisor returns success. Every request carries the expected installation in `X-OS-Instance`, including programme writes. The server checks it before replay or execution. A successful O01 with a missing H01 still reports valid authentication and available actions, with `bound` false. On credential failure the observer can distinguish an absent account, a conflicting identity, suspension, expiry or missing key. Without a trusted answer the result is unknown. A grant or account change always follows the normal [account procedure](../../app/manual/accounts.md). This operation cannot issue credentials or change access.

For knowledge controls set `knowledgeHome` in the same binding to the canonical absolute path of this installation's knowledge directory. Bind the same path in the host policy. The owner checks that no other installation shares that directory. A missing or mismatched path prevents these operations.

## Operations and boundaries

### Remote operations

Use `python3 -IB app/bin/admin.py PROFILE H02` for component observations and up to 50 recent audit errors. The default lookback is one hour. Pass `--input` for a JSON object on standard input, for example `{"seconds":900}`. The limit is one day. Check truncation and time of observation. This is the application's domain audit. Host logs, unauthenticated gateway errors and a missing service heartbeat need separate investigation.

The writer reports provider quota windows from its normal probe when available. They are shared consumption percentages, separate from programme capacity. The exchange owner writes an independent heartbeat. On a host with the private decoder socket, run `python3 -IB app/bin/decoder_observation.py` with the web service environment and private home to record the health probe. Missing or stale signals become unknown after five minutes. Do not treat unknown as success.

Replace H02 by the desired granted operation below. For instance A02 lists programmes, A09 lists runs, A16 takes a provider, W11 inspects a window. Supply POST arguments with `--input` and an operation-specific `--request-id`. Save this ID and the request. Repeat the identical intent with the same ID after a lost response. Check the current plan and revision before another action. Never automatically resume a pause.

The local [knowledge supervisor script](../../scripts/dev/knowledges.py) uses the instance founder for its application operations. Its success cannot establish the named agent's permissions. Do not use it to bypass a refusal.

| Need | Current entry point | Evidence and limits |
|---|---|---|
| Inspect shared programmes | [Campaign](../../app/manual/campaign.md#supervision), A02/A03, W11, A09 and A16 | Inspect the relevant plan revision, upcoming windows, runs, capacity and pending reservations across creators within the granted domain. |
| Change authorized scheduling | [Programmes](../../app/manual/programmes.md#plans-and-runs), A04–A08, W12 | Simulate first when relevant. Recheck approval, limits, occurrence and receipt. Follow the pause rules below. A06 and A07 do not control Git exchange. |
| Inspect or commission titles | [Title queue](../specifications/current/exchange.md#acquiring-by-title), K01–K05 | Use K01 for status. A commission, stop, choice or request for missing writings requires its own authority. Distinguish queued, running, reviewed, published and transferred. A diagnostic must not start a writing. |
| Investigate an incident | [Access matrix](../specifications/current/access.md), O12, O13 and O20 | Audit, metrics and health have their own permissions. The [supervisor allowlist](../../app/bin/v1_supervision.py) excludes these operations. Request bounded, redacted project evidence through a separately authorized route. |
| Inspect backups or restore | [Recovery guide](recovery.md), O24–O26 | Local only. The instance owner verifies an isolated restore against the latest trusted checkpoint before a separately approved switch. Reconcile unsent knowledge, keys, suspended actors and unsettled reservations. |

**Programme pauses.** A06 pauses a programme. Its optional `until` marks when to reconsider the pause. It never authorizes an automatic restart. The ADP may use A07 only for its own unprotected pause with the required grant and explicit authority. A human pause requires the same human or the founder. Only the founder can reverse a founder pause. Verify the current pause revision, plan approval and settlement of outstanding usage. Successful resumption returns `explicit-window-required`. No run starts until a window is selected. Keep the [future scheduling requirements](../specifications/target/acquisition.md) separate.

For a failed task, preserve its identifier, last confirmed step, accounting, failure category and next safe action. Distinguish a source refusal from a DNS, certificate, provider or local worker failure. Check the provider window and its age. An unavailable measurement is unknown. Check worker activity and the outcome of an earlier request before retrying. Report unresolved failures to the supervisor and operator.

## Code and knowledge delivery

| Path | How to inspect it | How to interpret a change |
|---|---|---|
| Application | Compare the hosted release receipt and observed revision with the [version register](../../notes/history/versions.md). With separate hosting authorization, the [deployment status tool](../../scripts/dev/tracking/README.md#operator-decisions) checks the pending request. | The host deploys a stable tag bound to an exact commit after the [operator decision](../governance/supervision.md#production-decision). A submitted or approved request still needs completion and post-deployment checks. |
| Knowledge | On an authorized installation, from `app/` use `python3 -IB bin/knowledge_exchange.py status` with the instance's [exchange settings](../specifications/current/exchange.md#settings). Compare the active edition, receipt and remote revision where available. | The exchange service manages the knowledge branch. A local commit, a confirmed send, receipt by another instance and an active reader edition are distinct. Matching public counts cannot establish a commit. |

The host may reject incompatible image or volume changes. Keep the existing web and network-isolated decoder contract until a replacement is approved. Record the reason for refusal and the required host capability. After deployment verify the actual revision, readiness, representative public and restricted responses, component health and recent project errors within available access. Preserve the last confirmed state when a check is unavailable.

For an authorized local exchange, `receive` and `send` can change stored state. Check for pending sends, conflicting revisions and withdrawals first. The service setting `OS_KNOWLEDGE_EXCHANGE=off` disables transfers. A configuration value alone does not prove the running service applied it. Verify the effective mode and last outcome before reporting a stop. Follow [interruption recovery](../specifications/current/exchange.md#stopping-and-restarting) when a receipt is missing. Never force a branch update to settle an unknown outcome.

### Synchronize and compare

1. Use H03 to read the mode and revision. H04 accepts `{"revision":0,"automatic":false}` at initial revision zero. Use the actual revision for each change. Confirm the requested mode on a fresh worker observation and check `busy` before assuming a transfer finished. A different scheduler outside OS is beyond this control.
2. With the new revision, request H05 with `{"revision":1}` to receive once. The request keeps the chosen mode. Supply its returned `transfer` to H03 and check the receipt. A pending request needs a live exchange worker. A stale grant, disabled transport or conflict requires correction. Reconcile an interrupted receipt against both catalogues before requesting another transfer. A replay returns the original submission receipt.
3. Use `python3 -IB app/bin/admin.py PROFILE inventory` for one JSON row per readable ID or `compare --other SECOND_PROFILE` to list differences. Exit 0 means matching IDs, titles, languages and revisions, 2 means differences, 1 means incomplete evidence. H06 requires the previous edition fingerprint on subsequent pages. Restart on a change. The comparison cannot verify asset bytes.
4. Resume with H04 and `automatic` true only when appropriate. Keep the local changes and resolve conflicts through the ordinary exchange process. A mode change cannot override host configuration.

Restoring an older release does not rewind the knowledge edition. Ordinary exchange retains higher revisions and withdrawals.

### Select one component

The host policy also specifies `probePort`, the numeric loopback port of the web process serving the installation. On the isolated listener only, implement `GET /runtime` in the same process as the application handler. Echo the fresh `X-OS-Probe` header as `nonce` and return the configured `instance`, the full commit compiled into the running handler as `code` and the selected knowledge directory name as `edition`. Use a JSON object with just those four fields. A static marker cannot identify a running handler. The adapter verifies the response without redirects before and after the switch. A stale web process triggers recovery. This rehearsal does not install an endpoint in production.

The [host adapter](../../app/bin/release_host.py) below is for isolated FORGE rehearsals with prebuilt slots. It does not control the production host.

In the rehearsal each sealed build sets `Application::BUILD_REVISION` to its full commit. The test listener forwards the challenge to the authenticated H08 route and returns only its `runtime` field. OS resolves the installed catalogue for that request. An unstamped build supplies no proof. Keep the listener private, re-resolve the serving path or reload workers on switch, and verify every replica before declaring success. Never install the disposable listener or its test identity on a live instance.

An interrupted deployment can leave a `switching` request ID in the exchange status, even immediately before or after a database commit. Use host recovery with that same ID after inspection, including for a prepared or finished receipt. Recovery clears a leftover marker without replaying the switch.

1. Use H08 to inspect the last host observation. Check freshness and the two revisions. A selected directory alone cannot prove what a long-running process serves.
2. Use H07 with a new request ID and a body such as `{"component":"code","kind":"tag","reference":"v1.7.0"}`. For `knowledge`, use the knowledge repository. A `branch` or `tag` takes the short name. A `commit` takes the full 40 hex digits. No repository URL or command is accepted. Keep the receipt ID.
3. The host drains the writers and exchange service. With the installation environment and a private root outside the site, run `python3 -IB app/bin/release_host.py ROOT --request ID`. The host needs a trusted Git mirror at `source.git`, immutable prebuilt trees in `releases/COMMIT`, a relative `current` link to the selected tree and an owner-only `policy.json`. Set `instance`, boolean `tagOnly` (defaults to true), and `releases` mapping each trusted commit to its compatible knowledge `format` and independently approved `digest` from the adapter's `seal` function. Only the host controls this root. These trials use non-sensitive files. Keep runtime configuration, writable data and keys outside all slots.
4. Read H08 with `{"request":"ID"}`. Compare the prepared commit, instance, old pair, scope, expiry and expected changes. Only after a separate approval of this exact selection may the trusted host repeat step 3 with `--approved-commit SHA`. The option carries a verified decision from the host. It cannot grant an operator decision. A changed ref requires a new request. For rollback select the old component with a new intent and the same checks.
5. Inspect H08 again. An interrupted switch stays paused. Inspect the previous pair and recover the same request with `--recover` to restore it. Never replay a switch to diagnose it. A host observation without a switch uses the command without request arguments. Check actual responses and the catalogue before reopening workers. For a pinned knowledge edition enable H04 explicitly, then confirm successful reception before resuming writing. Treat unavailable host evidence as unknown.

## Tools to maintain

| Repeated task | Reuse today | Remaining need |
|---|---|---|
| Find interfaces and check documentation | [Operation lookup](../../tools/dev/README.md), `python3 -IB tools/dev/docs.py check`, [specification checks](../../tools/dev/spec-integrity.md) | Compare active coverage to the accepted journey. Presence, link and integrity checks alone cannot prove it. |
| Compare catalogues | [Offline comparison](../../tools/dev/reconcile-catalogues.md) and [remote comparison](#synchronize-and-compare) | Compare only complete inventories. Record the observed editions separately. |
| Prove administrative capability | [Scoped client](../../app/bin/admin.py), [host preflight](../../tools/dev/check-host.py) and [service status](../specifications/current/exchange.md#settings) | Record what was actually verified per instance. No fallback to founder privileges. |
| Track work and recover it | [Supervisor tools](../../scripts/dev/agents/README.md), [usage](../../scripts/dev/agents/usage.md) and [handover](../../notes/operations.md) | Keep unavailable tokens, resets or compactions unknown. Attribute shared quota windows separately from measured work. |

These are responsibilities for the [maintenance review](../governance/README.md#maintaining-code-and-documentation). Proposals in the last column confer no permission to implement or operate them.
