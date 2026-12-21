# Application contracts

The installed application exposes CLI, HTTP and web operations. Use [the transport guide](../../../app/manual/transport.md) for parsing, authentication, idempotency, domain selection, errors and response formats. Inspect [operations](../../../app/config/operations.json), [extensions](../../../app/config/extensions.json), [parameters](../../../app/config/parameters.json) and [views](../../../app/config/views.json) together. The same number may appear in an earlier demonstration. Resolve it against the service and revision being used.

From the repository root run `python3 -IB tools/dev/docs.py find A19`. From the application directory use `php bin/console list` and `php bin/console api:describe`. Compare with the installation's enabled OpenAPI description. Confirm the command, route (or CLI-only restriction), audience, body and response types, failure cases and downstream screen. A route entry alone cannot establish that the call succeeds for a given actor.

The comparison preserves the original 133 operation IDs and 40 registered view definitions. A30 and A31 add editorial trace operations. O03 extends identity registration. The parameter changes are described in [reconciliation](../reconciliation.md). Verify with the contract, HTTP, identity and workflow suites. The optics demonstration has its own schemas and fixtures. Legacy examples do not grant office authority.

The [installed HTTP dispatcher](../../../app/src/PrivateV1/Http.php) still routes the session-gated reader surface in restricted mode. Its generated description omits nine reader paths in that mode. Consult [the session adapter](../../../app/src/PrivateV1/Application.php) for matching Origin and JSON body checks on login and logout. The generated description alone omits these constraints.

## Historical source · e914c31

Preserved for comparison. Follow the active contracts above.

``````text
<!-- baseline:start -->
# V1 application contracts

**Local implementation · 20 December 2026.** This catalogue covers the private service and its visitor surfaces. The optics demonstration has its own service contract. The original workspace under `/api/` continues to use role credentials.

## Find an interface

- In a browser open `/docs` for the searchable local reference or GET `/openapi.json` for the enabled API. Both are anonymous. No remote documentation service is required.
- From the application root use `php bin/console list` for operation IDs and commands. The [core catalogue](../../../app/config/operations.json) and [extensions](../../../app/config/extensions.json) identify the command, method, path, input, result and access class. A null route means console only. [Parameters](../../../app/config/parameters.json) defines top-level JSON types, path bindings, query parameters and response fields.
- [Web views](../../../app/config/views.json) gives paths, labels, required operation families and session mode. The server serves the shell on GET or HEAD. The browser requests data with the active identity. Opening a shell supplies no grant. The wiki is rendered independently.
- [Application manual](../../../app/manual/README.md) covers nested payloads, workflows, review rules, machine reading and local recovery. Find an ID or command with `python3 -B tools/docs.py find A19` from the repository root.

## Access and error handling

| Access | HTTP or web | Console |
| --- | --- | --- |
| public | Anonymous in public mode. Restricted reading requires the matching grant and bearer or personal session. The description remains public. | No key in public mode. Use the reader key file when restricted. |
| actor | Scoped bearer or personal session. The operation also checks ownership, controller independence and authority where applicable. | `--key-file FILE` for the scoped identity. |
| local | No route | OS session and access to the private instance and specified files. |

POST `/v1/session` uses the human bearer key and matching Origin. It returns an actor ID and an HttpOnly, SameSite Strict `uk_session` cookie valid for at most one hour. POST `/v1/session/logout` ends it. No password or passphrase is required. All requests use the configured loopback origin. Include Origin on session writes. Keep secrets out of URLs. The UI assets and `/office/views.json` are anonymous and carry no private records.

Use one JSON object per command on stdin or with `--input FILE`. Write requests carry a stable Idempotency-Key or `--request-id ID` and the expected revision where applicable. On a lost reply repeat the same intent and identifier. Reconcile uncertain external effects before retrying execution. HTTP errors include malformed input (400), missing credential (401), denied scope (403), unavailable item (404), stale revision or decision (409), oversized request (413) and service failure (503). Console success writes JSON to stdout. Failures use stderr and a nonzero exit status.

## Verification

The transport suite compares registrations with the enabled API and exercises actual calls. The workflow, schedule, return, identity and pages suites in `app/tests/` join the handlers on isolated data. A matching catalogue does not guarantee that each workflow passed independent review.
<!-- baseline:end -->
``````
