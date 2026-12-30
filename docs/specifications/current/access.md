# Access and transport

## Supervisor identity and limits

H02 retains a measured subscription window even when its ceiling prevents dispatch. The admission decision and the observation remain separate.

The client distinguishes valid authentication from a verified binding and denies control without both. Each client request identifies the expected installation. A supervisor's authenticated API write on a bound installation must carry the correct instance header. For a bound installation the server also verifies the designated supervisor reference and domain for supervisor reads and controls, including programme commands. These checks precede replay. H02 distinguishes the title scheduler's last observed poll from a writer heartbeat. A missing or stale scheduler observation is unknown.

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

The 21 December editorial revision extends O03 with an optional `editorialRole` for named agents. Choose exactly one of author, verifier, reviewer or validator and omit the controller. Each has a distinct identity and controls its own actions. Use O07 for explicit operations, expiry, ceiling and domain. Roles carry no implicit grants. A programme service may use the author as controller for execution. Suspension or expiry of that author stops the service. Human and legacy accounts retain their controller model. The [account guide](../../../app/manual/accounts.md) gives the operation matrix, registration fields and errors. The [historical editorial path](../../../app/manual/legacy.md) now supports separately authorized agent validation of eligible corrections and withdrawals.

The Office registration form offers the same optional role. Use the actor console or HTTP interface for agent actions. Personal sessions remain human-only. The separate [inspection session](../../../app/manual/campaign.md#supervision) accepts a named supervisor, expires within 15 minutes and restricts requests to granted operational reads, self inspection and logout. The bearer API grants programme actions separately. The supervisor cannot acquire editorial or founder authority through this role. Tests cover forbidden delegation, expiry, suspension, identity separation, restored authority and credential recovery.

In the 21 December catalogue revision, private request links require A23 and D09 in the request domain. Reading a trace with A21 also requires A21. The founder retains administrative access.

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

## Historical source · e914c31

Preserved for comparison. Follow the active contracts above.

``````text
<!-- baseline:start -->
# Access and authentication

**Current** · Implemented locally

Addresses identify loopback services after startup. They imply neither a running process nor authorization to publish. **None** means no application account, password, passphrase, key or cookie. Local shell use always requires an OS session and appropriate filesystem permissions.

## Research and evidence

Local `python3 -B bin/research.py` subcommands preview, sample and simulate require OS access to the private instance and its current founder key. They have no HTTP route. Keep their output private.

The local equivalent for the three evidence JSON routes is `php bin/private.php reader PATH` with OS read access to the instance. Use the same API path including query string. No role key or running web server is required. Restricted reader mode still blocks access.

- Anonymous loopback GET and HEAD use `/{fr|en}/history/{id}`, `/{fr|en}/sources/{key}`, `/api/reader/history/{id}`, `/api/reader/sources/{key}` and `/api/reader/notices/{id}`. No credentials. Reader restrictions cover these routes. The two local package utilities require only OS access to selected files.
- The private Enquêtes tab at `/` requires a founder bearer key. Its script and stylesheet at `/research.js` and `/research.css` require no credentials and contain no records. Founder-only POST and console calls use the individual research operations listed under acquisition. The list operation includes research only for this role.
- The separate worker has no web login. Local PHP CLI calls use the worker key for setup, claim, failure and discovery results. The author, reviewer and validator keys sign their own report submissions. Local Python orchestration needs access to those four files. Online assessment additionally requires an explicitly selected signed-in ChatGPT credential, current capacity and approved publisher policies. The local drain signal requires only OS access to the private research directory.

## Optics demonstration

Use the platform startup commands from the platform root. Authentication for both `php -S` invocations is **none**. Default port 8080 enables two read operations. The development profile on port 18089 enables five more. The synthetic host fixes the audience and proposal identity. A withheld record can still return 403.

| Entry | Authentication | Scope |
| --- | --- | --- |
| GET or HEAD [development reader](http://127.0.0.1:18089/reader/), `/reader`, `/reader/index.html`, `/reader/reader.js`, `/reader/reader.css` | None | Optics data and static assets |
| Seven HTTP operations, R01–R05 and P01–P02 in the current specification | None | Synthetic host policy, including the demo-only proposal identity. A receipt ID selects a result. It is not a credential. |
| GET `/explore/` and `/proposals/` | None | Temporary router only. Both are absent on main. |

## Private workspace

The office and the wiki use the [application access classes](application.md). Public reading requires no account. In restricted mode the composed wiki requires a session with all reader operations. Anonymous localized wiki links redirect to the sign-in flow at `/reader/versions`. Other unauthenticated visitor endpoints return 403. Scoped software clients can use an individual authorized R operation instead. GET /media/composition/{locale}/{digest} follows the wiki gate and serves only permitted bytes.

Use the [private startup guide](../../../app/private.md) or the restored demo. Use 127.0.0.1 by default or ::1 when explicitly configured. Client address and Host must match the configured loopback and port. Origin must match if present. See [visitor routes](publication.md) for all composed page methods, parameters and errors.

| Entry | Authentication | Scope |
| --- | --- | --- |
| GET or HEAD [workspace](http://127.0.0.1:18090/), `/workspace.js`, `/workspace.css`, `/reader.js`, `/reader.css`, `/admin.js`, `/admin.css`, `/admission.js` | None | Login page and static files only |
| GET or HEAD `/openapi.json` | None on the configured loopback origin | Enabled JSON methods and security requirements, no grants or instance data |
| Reader, Acquisitions, Publication, History at `/` | Role key supplied to the form, held in memory | Same grants as the API. No username, password, passphrase or session cookie. Sign out to clear the session. |
| GET or HEAD `/reader/`, `/reader`, `/reader/index.html`, `/reader/visitor.css`, `/reader/{entry,article,messages,find,timeline,discography}.js`, `/reader/wiki.css`, `/reader/wiki.js` | None | Compatibility redirects and static assets. In restricted mode use the full reader session described above. |
| GET or HEAD `/{locale}/wiki/` and child paths, `/{locale}/help/reading`, `/api/reader/search`, `/api/reader/pages/{pageId}` with optional `/export`, `/media/{assetId}/{revision}/{rendition}` | None | Visible pages, software reuse and media. In restricted mode use the full reader session described above. |
| GET or HEAD `/api/reader`, `/api/reader/export`, `/api/reader/package` | None | Local public projection, one export by ID or full exportable selection. In restricted mode use the full reader session described above. |

For the restored copy on Hyperion, run `python3 -B local/operations/p03/open.py` from the repository root. Read the indicated file `local/operations/p03/reader-demo/keys/founder.key` privately. A different instance uses its own keys under `UK_PRIVATE_HOME/keys/`. Only the local operator can issue and revoke grants. Keep the key value out of documentation, arguments, URLs, logs and screenshots. A revoked key must be replaced through the operator.

Each row below covers both **POST** with a JSON object and **PHP CLI** with JSON on stdin. **Bearer** means `Authorization: Bearer <role-key>` on every request. **File** means `php bin/private.php call OP KEY_FILE` with that role's private key file. No other login factor is used. Missing or invalid HTTP credentials with a valid JSON request return 401. Business rules can reject an authenticated action. [Role checks](../../../app/src/PrivateV1/Workflow.php)

| HTTP path | CLI operation | HTTP auth | CLI auth | Allowed roles before business checks |
| --- | --- | --- | --- | --- |
| `/api/list` | `list` | Bearer | File | All four, including private queue and history |
| `/api/export` | `export` | Bearer | File | All four, applied record only |
| `/api/project` | `project` | Bearer | File | Founder |
| `/api/protect` | `protect` | Bearer | File | Founder, irreversible private evidence restriction |
| `/api/preview` | `preview` | Bearer | File | All four, authors limited to their own proposal. Confirmable preview only for founder or eligible validator |
| `/api/publish` | `publish` | Bearer | File | Founder or delegated validator on an eligible first release |
| `/api/pause` | `pause` | Bearer | File | Founder |
| `/api/resume` | `resume` | Bearer | File | Founder, including reopening |
| `/api/finish` | `finish` | Bearer | File | Founder |
| `/api/submit` | `submit` | Bearer | File | Author |
| `/api/assess` | `assess` | Bearer | File | Reviewer or founder |
| `/api/allow` | `allow` | Bearer | File | Validator or founder |
| `/api/exclude` | `exclude` | Bearer | File | Validator or founder |
| `/api/approve` | `approve` | Bearer | File | Validator or founder |
| `/api/changes` | `changes` | Bearer | File | Validator or founder |
| `/api/reject` | `reject` | Bearer | File | Validator or founder |
| `/api/withdraw` | `withdraw` | Bearer | File | Validator or founder |
| `/api/reconsider` | `reconsider` | Bearer | File | Founder only, withdraw or restore an article, hold or release a source URL or a media asset across all placements |

## Shell entry points

Start in `app/` for the first table. A command that creates credentials can itself require only OS access. Never infer that remote clients have this authority.

| Command | Authentication and prerequisites |
| --- | --- |
| `php bin/private.php help`, `init` | None. Init needs a fresh writable private location and creates a founder key. |
| `php bin/private.php issue ROLE`, `revoke ROLE` | None at application level. Trusted instance owner controls private key files. |
| `php bin/private.php serve`, `python3 -B bin/runtime.py HOME` | None for the operator. Existing private instance. The visitor routes above are anonymous. Set `UK_READER_MODE=restricted` to disable them. Direct serve accepts `UK_PRIVATE_PORT` on loopback. |
| `php bin/reader-import.php ARTICLES ASSESSMENT DECISIONS SOURCES OPERATOR_PLAN` | Local operator with filesystem access only. Requires an explicit UK_PRIVATE_HOME and authenticated review files from separate roles. No HTTP endpoint. |
| Same command with `--correct KEY_FILE` | Local operator plus the current founder key file. One independently reviewed correction to an existing article. No HTTP endpoint. |
| Same command with `--append` | Local operator and review files as for the original load. One extension of an unchanged initial sample. No HTTP endpoint. |
| `python3 -B local/operations/p05/reader.py` from the repository root | Local OS access on Hyperion. No application credentials. Starts or reuses the 33-subject demonstration on port 18092. The former p04 helper targets a different home. |
| `python3 -B local/operations/p09/preview.py` from the repository root | Local trial owner, no application credentials for startup or wiki. Port 18093, private pilot on loopback. Administration needs the matching role key. Use --check to exit after probing. |
| `python3 -B bin/install.py` | Local operator only. No application password, shell credential or extra key for startup. |
| `python3 -B bin/rehearse.py` | No application credentials required from the operator. Isolated disposable instances and keys under the platform's local directory. |
| `python3 -B bin/measure.py` | Anonymous HTTP reads on a disposable local instance. |
| `python3 -B bin/package.py create`, `verify`, `restore` | Anonymous HTTP for creation. Local package access for verification or offline reading. No key. |
| `php bin/page-validate.php --input FILE [--fixture FILE]` | Local document and optional fixture read access only. No server, login or publication grant. |
| `python3 -B bin/page-package.py FILE [--render] [--extract-media NEW_DIR]` | Local package access and optional new directory. No application credentials. |
| `python3 -B bin/page-migrate.py --before-port OLD --port NEW` | Anonymous requests on two disposable loopback instances. No keys. |
| `php bin/private.php backup FILE`, `restore FILE` | None. Private data and archive permissions. No archive password or passphrase. Store the archive privately. |
| `python3 -B bin/recovery.py backup FILE` or `restore FILE` | No supplied key or passphrase. Restore creates and uses a fresh founder key locally to pause open work. |
| `python3 -B bin/start.py` | None for server-only startup. Displays the founder file path. |
| `python3 -B bin/start.py --manifest NUMBER --collection DIR` | Authorized manifest, signed-in GitHub CLI and Codex accounts, three role key files, issued on first initialization. |
| `php bin/acquire.php KEY_FILE` for discovery or submission | Author key file, sent as bearer to 127.0.0.1 on UK_PRIVATE_PORT or 18090 by default. Verify the listener first. |
| `python3 -B bin/isolated.py ROLE …` | Operator supplies one delegated role by name. Its private key is mounted as `/role.key`. |
| `python3 -B bin/dispatch.py …` | Three delegated key files read by the coordinator. No provider login for this command. |
| `python3 -B bin/role.py receive` or `reply`, `python3 -B bin/exchange.py receive` or `reply` | None at application level. Dedicated mailbox access via filesystem isolation. |
| `python3 -B bin/reuse.py RECORD.json` | None. Offline read permission for the export and optional authorized source directory. |

From the repository root, the following operational helpers are separate from product routes. Files in `local/` are workstation-specific.

| Entry | Authentication |
| --- | --- |
| `python3 -B local/operations/p03/open.py` | None for startup. OS access to the restored copy or pilot backup inputs. The web session needs its own founder key. |
| `bash local/adp.sh` | Existing Codex login and access to the saved supervisor thread. No UK application credential. |
| `python3 -B tools/wave/launch-wave.py plan` | None for a local manifest. GitHub CLI login for issue retrieval. |
| `python3 -B tools/wave/launch-wave.py status` or `stop` | Local registry and OS access. No application credential. Stop requires separate authority. |
| `python3 -B tools/wave/launch-agent.py`, `launch-role.py`, `launch-wave.py launch` or `resume` in the same directory | Approved issue and [launcher prerequisites](../../../tools/wave/README.md). GitHub CLI session and authenticated selected provider, with local registry access. Role launcher uses Codex. |
| Local proposal demo and lifecycle checks, `python3 -B local/operations/trace.py` | None. Local fixture, repository or current transcript access as applicable. |
| `python3 -B local/operations/check-access.py` | None. Reads local specs and source. Optional `--live` checks the restored private demo without credentials. |
| `bash tools/mesurer-reprise.sh`, Git pre-push event via `tools/git/pre-push.sh` | None for the local checks. A remote Git transfer has its own authorization and transport credentials. |
| `bash docs/reports/w02-audit/scripts/replay.sh`, `bash docs/research/w02-experiments/scripts/preparer.sh`, `bash docs/research/w03-comparison/scripts/prepare.sh` | None. Historical research helpers require local files and, for downloads, anonymous public network access. |

## Mission grants and local operations

Set UK_PRIVATE_HOME to the canonical absolute instance path. The local operator runs `php bin/private.php grants list`, `issue ID ROLE CONTROLLER MISSION EXPIRES OP [OP ...]` or `revoke ID` with the current founder key on standard input. Help is anonymous. Output is JSON metadata. The key stays in keys/delegate.ID/key. ID is single-use. Expiry is Unix seconds up to 24 hours ahead. Sodium signs the scope locally. Use the same controller for actors under common control. Never transfer the signing seed or grants to a new installation.

Delegated calls use the usual bearer header or CLI key file. Each signed grant names one ordinary mission and a subset of operations. Reserve the identifiers founder, author, reviewer, validator and worker for built-in roles. Include list explicitly for a read-only browser session. Without it, use the permitted API or console operations directly. The author can submit, the reviewer can assess, the validator can allow, approve, request changes, reject or withdraw within the ordinary decision rules. Controller separation and human protection still apply. The private service rejects out-of-scope actions and records bounded denial metadata. Grant administration, research and founder reconsideration remain outside the scope.

Local diagnostics (`bin/readiness.py` via Python and `bin/private.php runtime` via PHP) use filesystem access alone. The fixture scheduler requires the private OS owner and an active local founder file for dispatch and reconciliation. No web routes. See Operations for the command contracts.
<!-- baseline:end -->
``````
