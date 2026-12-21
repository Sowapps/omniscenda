# Current technical specification

This directory covers implemented interfaces. Start with the [access matrix](access.md). Run examples from the repository root unless a guide specifies app/. Observe instance settings before assuming a route is anonymous.

| Domain | Implemented reference |
|---|---|
| Reader, pages, editions, dates, export | [Wiki and reuse](wiki.md) |
| Requests, sources, reviews, authorized workers | [Acquisition and decisions](acquisition.md) |
| Operation types, errors, retries and field bindings | [Transport](../../../app/manual/transport.md) |
| Maintenance and continuity | [Recovery guide](../../guides/recovery.md) |

## Find the exact contract

`python3 -IB tools/dev/docs.py find request:create` returns the operation ID, CLI name, HTTP method and path, required access, input and response schemas and related views. Search by ID, path or view title. This local file lookup needs no account. Example for a view: `python3 -IB tools/dev/docs.py find /admin/roles`.

The application registers core and extension operations in app/config/operations.json and extensions.json. The matching parameters.json entries define field contracts. The views.json entries carry paths, labels, session requirements and operation IDs. A null route is console-only. Use the generated OpenAPI document for enabled HTTP routes, including additional session and legacy interfaces. Do not copy its schemas into Markdown.

From app/ run `php bin/console list` for the installed console catalogue and `php bin/console api:describe` for the local JSON description. A hosted instance may have different policy. Compare its GET /openapi.json before integration.
