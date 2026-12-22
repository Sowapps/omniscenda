# Private V1 transport contracts

Read `GET /openapi.json` on the running application or run `php bin/console api:describe` from `app/` for the local contract. Each HTTP action identifies the catalogue entry with `x-operation` and the transport contract with `x-contract-version`. The console command list is available through `php bin/console list`.

The application icon at `/omniscenda.svg` accepts GET and HEAD without a session, including in restricted mode. Its media type is `image/svg+xml`.

The OpenAPI description lists nine reader JSON paths in composed page mode. For `OS_READER_MODE=restricted`, GET and HEAD on these paths require the `os_session` cookie with full reader access. A missing session or insufficient access returns 403. With `OS_PAGE_MODE=legacy`, the description lists only `/api/reader`, `/api/reader/export` and `/api/reader/package` for the reader. These three paths follow the same session requirement in restricted mode.

The operation is selected by HTTP method and path, or by console command. Local development uses loopback HTTP. The hosted entry requires HTTPS at the configured origin. Both check Host and any supplied Origin. Protected operations use a bearer credential or personal session cookie. Anonymous reading depends on `OS_READER_MODE`. A console caller supplies its credential through `--key-file`, pointing to an owner-only file. Local maintenance and offline export verification use the console under the application user's OS permissions. Obtain and revoke application credentials through the account operations described in [Accounts](accounts.md).

## Requests and responses

- GET and HEAD use scalar query parameters. For example, `GET /v1/knowledge/selma/diff?from=1&to=2` names two revisions. Repeat-free query strings and distinct path substitutions are checked by the adapter. Path parameters retain their catalogue names.
- POST uses one JSON object. Start a request with `POST /v1/knowledge-requests` and a body such as `{"text":"What is the height of the tower?","locale":"en"}`. Use `Idempotency-Key` for actor POST operations, or supply `requestId` in the body as a fallback. Send a matching Origin header for POSTs authenticated with a personal session.
- Console commands take one JSON object from standard input or `--input FILE`. Set `OS_PRIVATE_HOME` to the private instance. For example, run `php bin/console proposal:show --key-file FILE --input QUERY.json` with `{"id":"proposal-example","revision":1}` as the input file. For actor commands corresponding to POST, use `--request-id ID` or the body fallback. Success prints JSON to standard output and returns exit 0. An operation refusal returns exit 1, and invalid console arguments return exit 2.
- A successful HTTP action returns JSON with status 200. HEAD returns the GET status and headers. Error responses include an `error` string. Status 400 covers invalid requests, 401 covers credentials, 403 covers authorization or origin, 404 covers unavailable routes and objects, 409 covers state conflicts, 413 covers oversized input, and 503 covers service failure. The default request cap is 256 KiB. Offline export verification accepts up to 64 MiB.

Required properties in the catalogue apply to every supported branch. Conditional fields and relationships are checked by the handler. For example, actor POST requests use one idempotency identifier, text search selects text or an identifier, and worker settlement distinguishes an exact receipt from a sweep. Numeric and boolean query schemas describe scalar text decoded by the adapter. Console input preserves JSON types, with decimal strings accepted for particular operations. Role lookup `G01` takes revision as decimal text even on the console. Nested objects, authorization, effective grants, persistence and transaction checks stay with the handlers. Success schemas describe observed top-level fields, with room for record fields and branch-specific data.

## Personal sessions

`POST /v1/session` requires a personal bearer credential and an Origin header that matches the configured HTTPS or loopback origin. It sets the HttpOnly `os_session` cookie. `POST /v1/session/logout` clears the cookie and accepts an active personal session or a valid bearer credential. The matching Origin header is required when the session cookie is sent and optional for bearer-only logout. A supplied Origin must always match.

For both calls use `Content-Type: application/json` even with an empty body, and omit query parameters. The adapter also accepts content types the framework maps to JSON. An empty body is treated as `{}`. A supplied JSON body must be an object with unique member names and fit within 256 KiB. The optional `domain` field takes an identifier and defaults to `general`. Other members are ignored.

## Integrating or extending the catalogue

`config/parameters.json` records the version and the top-level request and response schemas by operation ID. Each entry repeats its command, route and access classification for drift checks. `input` describes the accepted JSON object on the console and the fields supplied to the operation through HTTP. `path` lists the literal variables from the HTTP route. `pathBindings` maps a route variable to the handler's field when they differ. `query` describes the individual HTTP query fields. `response` describes successful output. Add future operations to the registry and the schema together and check command, route and access uniqueness. Keep authentication secrets in the existing transport metadata. The account registration fingerprint is a distinct, explicitly declared input.

Application::describe enriches the existing paths with OperationSchema. The decoder checks top-level types and names and binds path arguments before dispatch. A08 maps the plan path ID to planId. An echoed argument must agree. Nested business checks remain in the handler. Package verification keeps its exact-number parser.

Run `python3 -B tests/v1-contracts.py --work-dir DIRECTORY --enforced` from the application root with an existing private work directory. This checks catalogue drift, OpenAPI projection, authorization and representative transport calls.
