# Access and transport

## Supervisor identity and limits

H02 retains a measured subscription window even when its ceiling prevents dispatch. The admission decision and the observation remain separate.

The client distinguishes valid authentication from a verified binding and denies control without both. Each client request identifies the expected installation. A supervisor's HTTP write requires the local binding and correct instance header, even after restart. For a bound installation the server also verifies the designated supervisor reference and domain for supervisor reads and controls, including programme commands. These checks precede replay. H02 distinguishes the title scheduler's last observed poll from a writer heartbeat. A missing or stale scheduler observation is unknown.

Granted H02 reads a bounded, domain-filtered application error report and component observations. It excludes identities, payloads and server logs. The operational client reuses existing programme controls and their pause protections. Missing or stale measurements remain unknown. See the [diagnostic guide](../../guides/administration.md#remote-operations).

The [administration client](../../../app/bin/admin.py) checks O01 and all pages of O06 against H01 (`GET /v1/administration/identity`). An independently granted observer can check the configured reference on the same instance and domain, even after the supervisor credential stops working. A refused or unavailable observation does not establish absence. The [setup procedure](../../guides/administration.md#bind-the-instance) and [two-origin trial](../../../app/tests/v1-administration.py) cover separation, expiry, revoked access and client handover.

The [account service](../../../app/bin/v1_accounts.py) stores named actors, credential fingerprints and grants in the instance's private [application store](../../../app/bin/v1_core.py), under `OS_PRIVATE_HOME`. A named key stays with its client. The founder credential has separate custody. A local command that acts as founder does not establish a named supervisor's identity on this or another instance.

| Authenticated request | What it establishes |
|---|---|
| `GET /v1/me` (O01) | Current actor, kind, controller, supervisor flag when applicable, account expiry, selected domain and effective actions and ceilings. |
| `GET /v1/grants` (O06) | A named actor can list its own grants in the selected domain. Check expiry and revocation as well as action membership. |
| `GET /v1/actors` (O02) | Founder-only, paginated account inventory. Check the expected identity reference, registration domain, projected status and whether a key is required. |

O03 registers an agent with a unique verified reference. The [supervisor role](../../../app/bin/v1_supervision.py) controls itself and cannot carry an editorial role. The founder delegates a subset of eligible actions by domain, ceiling and expiry. O04 and O05 suspend and restore access. O08 revokes a grant. A global suspension prevents authentication. A domain suspension can deny just that scope. A named agent cannot renew its own key through the personal O27 route. Account recovery and key replacement have [separate requirements](../../../app/manual/accounts.md).

Use the [operations guide](../../guides/administration.md) to interpret missing evidence. The [target remote account check](../target/administration.md#identify-the-supervisor-remotely) covers the case where ordinary authentication fails.

## Delegated editorial accounts

O03 accepts an optional `editorialRole` for named agents. Choose exactly one of author, verifier, reviewer or validator and omit the controller. Each has a distinct identity and controls its own actions. Use O07 for explicit operations, expiry, ceiling and domain. Roles carry no implicit grants. A programme service may use the author as controller for execution. Suspension or expiry of that author stops the service. Human and legacy accounts retain their controller model. The [account guide](../../../app/manual/accounts.md) gives the operation matrix, registration fields and errors. The [historical editorial path](../../../app/manual/legacy.md) now supports separately authorized agent validation of eligible corrections and withdrawals.

The Office registration form offers the same optional role. Use the actor console or HTTP interface for agent actions. Personal sessions remain human-only. The separate [inspection session](../../../app/manual/campaign.md#supervision) accepts a named supervisor, expires within 15 minutes and restricts requests to granted operational reads, self inspection and logout. The bearer API grants programme actions separately. The supervisor cannot acquire editorial or founder authority through this role. Tests cover forbidden delegation, expiry, suspension, identity separation, restored authority and credential recovery.

Private request links require A23 and D09 in the request domain. Reading a trace with A21 also requires A21. The founder retains administrative access.

A person starts with a link that works once. `scripts/dev/knowledges.py invite NAME --site https://SITE` opens the account with a key of ten minutes and leaves a page with the link in `share/`, behind the sign-in of the forge. Its session can only read its own account and register the real key. The key stands after the `#`, so no server receives it in an address, and the page removes it from the history at once. On `/welcome/` the browser makes the real key and sends its digest with O27. Every former key of the account ends in the same transaction, with its sessions. A person renews their own key the same way at any time. An agent and the founder do not. A key past its end opens nothing, and only then can a new link be made for the same account. The sign-in form lets a password manager fill the personal key. Restricted catalogue coverage additionally checks current R02 in the general domain, including for assessments made elsewhere. Replays enforce the same authority. See the [request guide](../../../app/manual/requests.md).

| Entry | Authentication | Request and result |
|---|---|---|
| GET /fr/wiki/ and /en/wiki/ | Anonymous by default. Restricted mode requires reader access. | Optional q, localized HTML. A subject slug opens a page. |
| GET /docs and /openapi.json | No application credential | Browser documentation or OpenAPI 3.1 JSON. |
| POST /v1/session | Personal bearer key and matching Origin | Creates the HttpOnly os_session cookie. One hour maximum. |
| POST /v1/session/logout | Session cookie and matching Origin | Closes the session and expires the cookie. |
| Registered /v1 operations | Check public, actor or local in the registry. Actor HTTP calls use a bearer key or a personal session. | GET path and query fields or one POST JSON object. Successful result is JSON. |
| POST /api/{operation} | Legacy bearer grant with role and mission restrictions | One JSON request, role-specific response. Inspect OpenAPI for the enabled operation. |
| Office HTML and /office/views.json | Serving the shell does not grant data access. Check session on each view. | View definition lists the permitted navigation. Each referenced operation authorizes its own data. |
| php app/bin/console | OS access for local operations. Use --key-file FILE for actor calls and restricted reading. | JSON on stdin or --input FILE. Success on stdout, errors on stderr. |
| python3 -B app/bin/v1_mcp.py | Local stdio with --home. Restricted reading also needs --key-file. | Search, show and citation tools. The same reader policy applies. |
| GET /readyz | Internal host probe with the expected Host | Plain OK if ready. Never use as an application login test. |

For hosted installations serve only app/web. Run the [hosting checks](../../../app/hosting.md) in both reader modes on separate disposable instances or by restarting a test instance between modes. Anonymous requests for a restricted wiki article redirect to the sign-in view for that language. Requests for the development launcher or private files must return 404. The optional acquisition adapter belongs to an authorized worker. Agent supervision runs outside the web runtime.

A private gateway can require its own login on every route. Hosted application traffic uses HTTPS and the configured public origin. Local development uses loopback. Keep keys outside URLs, logs and documents. Browser writes require the intended Origin. Check the [account guide](../../../app/manual/accounts.md) for registration, grants and revocation.

For a mutation requiring idempotency, persist the request ID before sending it. Replay the same intent and identifier after a lost response. Re-read state on a version conflict. Reconcile any uncertain external effect before running it again.

HTTP errors include 400 for malformed input, 401 for a missing credential, 403 for denied access or origin, 404 for unavailable objects, 409 for conflicting state, 413 for excess input and 503 for service failure. CLI exits 0 on success, 1 on refusal and 2 on invalid arguments. Check the per-operation schema for body limits and special formats.

## Compatibility boundaries

Use the [application contract](application.md) to distinguish the optics service, the installed reader and the authenticated office. For private operations the actual domain and current grant govern each call. Check O01 for the active identity and O06 for grants within authority. Worker access, an editorial assignment and a public reading policy have distinct scopes. Project or instance membership alone confers no authority over another domain. Recheck restricted and public behaviour on the intended installation. The local installer and the hosted web entry have separate configuration. See [hosting](../../../app/hosting.md) and [accounts](../../../app/manual/accounts.md).

## Restricted composed reader

With restricted reading enabled, the visitor adapter requires a live personal session with every general public R operation. O21 describes the API and is outside this grant set. Incomplete and suspended accounts are refused. Anonymous wiki visitors are directed to sign in. Individual operations still check their own access.
