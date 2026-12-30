# Application contracts

The installed application exposes CLI, HTTP and web operations. Use [the transport guide](../../../app/manual/transport.md) for parsing, authentication, idempotency, domain selection, errors and response formats. Inspect [operations](../../../app/config/operations.json), [extensions](../../../app/config/extensions.json), [parameters](../../../app/config/parameters.json) and [views](../../../app/config/views.json) together. The same number may appear in an earlier demonstration. Resolve it against the service and revision being used.

From the repository root run `python3 -IB tools/dev/docs.py find A19`. From the application directory use `php bin/console list` and `php bin/console api:describe`. Compare with the installation's enabled OpenAPI description. Confirm the command, route (or CLI-only restriction), audience, body and response types, failure cases and downstream screen. A route entry alone cannot establish that the call succeeds for a given actor.

The comparison preserves the original 133 operation IDs and 40 registered view definitions. A30 and A31 add editorial trace operations. O03 extends identity registration. The parameter changes are described in [reconciliation](../../../notes/history/reconciliation.md). Verify with the contract, HTTP, identity and workflow suites. The optics demonstration has its own schemas and fixtures. Legacy examples do not grant office authority.

The [installed HTTP dispatcher](../../../app/src/PrivateV1/Http.php) describes all nine reader paths under restricted composed mode. The legacy mode describes its three paths. The [session adapter](../../../app/src/PrivateV1/Application.php) specifies matching Origin, JSON framing and error responses for login and logout. Confirm route and role at runtime.
