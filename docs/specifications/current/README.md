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

The [1.0.0 release notes](../../project/v1.0.0.md) identify the source baseline, reader changes and boundaries of the qualification. Continue to verify deployment, scale and optional providers separately.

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

## Historical source · e914c31

Preserved for comparison. Follow the active contracts above.

``````text
<!-- baseline:start -->
# Current technical specification

**Implemented local interfaces** · 20 December 2026 · [Access register](access.md) · [Reader guide](../../guides/user/README.md) · [Installation](../../guides/sysadmin/README.md) · [Separate target specification](../target/README.md). The optics application and private workspace have different protocols and data. Access to one grants nothing in the other.

## Implemented contracts by domain

- [V1 application](application.md) lists the active HTTP, web, console and local agent contracts with authentication.

- [Reading and reuse](reader.md) covers optics R01–R05, catalogue JSON and private records.
- [Visitor routes and publication](publication.md) covers the server-rendered wiki, release and exports.
- [Page composition](composition.md) covers documents, linked content and media.
- [Contributions and evidence](contributions.md) covers optics P01–P02 and private submission.
- [Acquisition](acquisition.md) covers mission transitions and dispatch.
- [Decisions](decisions.md) covers evidence admission, assessment and reversal.
- [Web views](web.md) maps screens to their inputs and outputs.
- [Access](access.md) lists authentication and grants for both applications and the shell.
- [Operations](operations.md) covers startup, recovery and local tools.

## Optics HTTP API

Use the [OpenAPI 3.1 file](../../api/openapi.yaml) with its repository-relative schema references. It describes only the seven operations listed under reading and contributions. The extension `x-planned-operations` is non-routable metadata. There is no live Swagger UI or JSON specification endpoint. Use GET query and path parameters or POST with an `application/json` envelope carrying `contract`, `operation` and operation fields. Responses are UTF-8 JSON. Preserve number tokens. Check business abstention even on HTTP 200. Error schemas and examples are in OpenAPI.

Base URL `http://127.0.0.1:18089` for development or port 8080 for the default configuration. **None** means no account, password, passphrase, key or cookie supplied by the caller. The host applies a fixed synthetic context. Opt-in requires the extensions setting and the relevant host state. [Controller](../../../app/src/Controller/UkApiController.php) · [Startup](../../../app/README.md#run-locally)

## Private workspace

Base URL `http://127.0.0.1:18090`. [Full path, CLI and grant table](access.md#private-workspace) · [Operation fields and outcomes](../../../app/private.md#trusted-operator-and-delegated-clients). Use anonymous GET or HEAD `/openapi.json` at this origin for the configured JSON paths, role requirements and inputs. The searchable local reference is available at `/docs`.

- The original role-key workspace advertises 31 POST operations, including 13 founder-only research operations. They accept a JSON object up to 256 KiB with bearer authentication. The CLI equivalent `php bin/private.php call OP KEY_FILE` accepts the same object on stdin. The CLI emits JSON on stdout and error details on stderr with nonzero exit. Require the exact loopback origin. HTTP failures include 400 for malformed data, 401 for a missing or invalid key, 403 for origin restrictions, 404 for an unmatched route, 409 for a domain refusal and 503 for service failure.
- Mutations take `version` and `requestId` plus operation inputs. A successful response contains `id`, `version` and `status`. Use the same ID and intent on retry. [Service](../../../app/src/PrivateV1/Service.php) · [Shell commands and authentication](access.md#shell-entry-points) · [Recovery inputs and outputs](../../../app/recovery.md) · [Offline export verification](../../../app/reuse.md)
<!-- baseline:end -->
``````
