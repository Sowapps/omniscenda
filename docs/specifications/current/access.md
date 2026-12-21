# Access and transport

## Delegated editorial accounts

The 21 December editorial revision extends O03 with an optional `editorialRole` for named agents. Choose exactly one of author, verifier, reviewer or validator and omit the controller. Each has a distinct identity and controls its own actions. Use O07 for explicit operations, expiry, ceiling and domain. Roles carry no implicit grants. A programme service may use the author as controller for execution. Suspension or expiry of that author stops the service. Human and legacy accounts retain their controller model. The [account guide](../../../app/manual/accounts.md) gives the operation matrix, registration fields and errors.

The Office registration form offers the same optional role. Use the actor console or HTTP interface for agent actions. Browser sessions remain personal. Tests cover forbidden delegation, expiry, suspension, identity separation, restored authority and credential recovery.

In the 21 December catalogue revision, private request links require A23 and D09 in the request domain. Reading a trace with A21 also requires A21. The founder retains administrative access. Restricted catalogue coverage additionally checks current R02 in the general domain, including for assessments made elsewhere. Replays enforce the same authority. See the [request guide](../../../app/manual/requests.md).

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
