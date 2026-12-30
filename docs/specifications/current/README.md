# Current technical specification

This directory covers implemented interfaces. Start with the [access matrix](access.md). Run examples from the repository root unless a guide specifies app/. Observe instance settings before assuming a route is anonymous.

| Domain | Implemented reference |
|---|---|
| Project supervision and recovery | [Operating rules](../../governance/supervision.md), [Handover index](../../../notes/README.md), [operating procedure](../../../notes/operations.md) and [client bindings, transfer and rollback](../../../scripts/dev/agents/README.md#transfer-the-supervisor) |
| Reader, pages, editions, dates, export | [Wiki and reuse](wiki.md) |
| Requests, sources, reviews, authorized workers | [Acquisition and decisions](acquisition.md) |
| Operation types, errors, retries and field bindings | [Transport](../../../app/manual/transport.md) |
| Maintenance and continuity | [Recovery guide](../../guides/recovery.md) |

The supervisor uses the SoHub holder, native caller, checkpoint inventory and transfer receipt protocol. The Claude supervisor requests a 1,000,000-token auto-compaction window on initial launch and resume. Already running clients retain their original settings. The Forge tools identify the project from [its toolkit configuration](../../../toolkit/config.yaml). The launcher is `scripts/dev/adp.sh`, tracked with its modules and tests in `scripts/dev/` and without a private wrapper. It opens the current holder, or the client the operator names, which then becomes the holder with a private record of the work left in place. It hands the client to the common launcher of the forge, which starts or joins one session, after checks made in the operator's terminal. It resumes a saved conversation under the name ADP OS Claude, or starts a reserved Claude conversation that was never used. It opens both clients in the ordinary display, and Claude with Remote Control under its session name. It identifies the active conversation from the client's own records and stops when that is uncertain or when a used conversation has lost its history. A conversation open outside that session, the other client still open or another conversation in the session is named with its terminal, process and start time, and nothing opens. [Heavy works](../../../scripts/dev/agents/README.md#assign-one-task) of the supervisor run one at a time at low priority, end with their launcher and take their nested heavy commands with them within a second, before the next one begins and lower the number of agents from four to two while they run. The first real opening through the common launcher remains to be observed. An interrupted first binding resumes the sole recorded Codex thread. A planned transfer and [operator recovery](../../../scripts/dev/agents/README.md#when-the-outgoing-client-cannot-respond) keep their publication and readiness checks.

The [1.0.0 release notes](../../../notes/history/v1.0.0.md) identify the source baseline, reader changes and boundaries of the qualification. Continue to verify deployment, scale and optional providers separately.

## Find the exact contract

`python3 -IB tools/dev/docs.py find request:create` returns the operation ID, CLI name, HTTP method and path, required access, input and response schemas and related views. Search by ID, path or view title. This local file lookup needs no account. Example for a view: `python3 -IB tools/dev/docs.py find /admin/roles`.

The application registers core and extension operations in app/config/operations.json and extensions.json. The matching parameters.json entries define field contracts. The views.json entries carry paths, labels, session requirements and operation IDs. A null route is console-only. Use the generated OpenAPI document for enabled HTTP routes, including additional session and legacy interfaces. Do not copy its schemas into Markdown.

From app/ run `php bin/console list` for the installed console catalogue and `php bin/console api:describe` for the local JSON description. A hosted instance may have different policy. Compare its GET /openapi.json before integration.

## Domain index

- [Application](application.md) and [access](access.md) for command, transport and audience boundaries.
- [Reader](reader.md), [wiki](wiki.md), [composition](composition.md) and [web](web.md) for search, pages, media, history and screens.
- [Acquisition](acquisition.md), [contributions](contributions.md) and [decisions](decisions.md) for intake through review.
- [Exchange](exchange.md) for the knowledges that instances send and receive without the code.
- [Links](links.md) for the names that open another knowledge.
- [Homonyms](homonyms.md) for the subject that a title means.
- [Questions](questions.md) for a question in plain words, its answer and the writings that it starts.
- [Publication](publication.md) and [operations](operations.md) for custody, distribution and recovery.
- [Long operations](long-operations.md) for where each one starts, what it gives and where to follow it.

Consult the [specification register](../README.md) for the distinction between the active text and the historical editions. A command in a historical appendix may refer to a different application generation.

The [tracking commands](../../../scripts/dev/tracking/README.md) separate active work from private notes and completed receipts. Rules reside exclusively in Git. The writer refuses private rules and the offline checks reject retired instruction paths, lost source references and altered receipts. Interrupted notes use a private pending marker and staging outside evidence. The progress command reads lists and proof paths from one fetched main revision. A working tree preview has no delivery authority. Resuming a pending move validates the other items before writing either list. See the [development deliveries](progress.md).
