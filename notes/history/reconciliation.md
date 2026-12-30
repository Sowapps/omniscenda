# Original contracts and current coverage

The reference is e914c310a7b06668fc6170676efe04152b1a8101, specification tree d31400223c27666ec7178d5e22d9f54b7ff52875. The comparison points are bf2861c and the equivalent product tree at 0e5c660. Twelve paths were missing and seven had changed. The [manifest](../../docs/specifications/baseline.sha256) identifies the original text at each path. The current wiki is an additional chapter. An absent path records a documentation gap. To determine a functional loss, compare the affected scenario, inputs and outputs.

| Original section | At comparison | Present interface or successor | Verification and remaining boundary |
|---|---|---|---|
| [Register](../../docs/specifications/README.md) | absent | Current and target indexes | Check the manifest and active links. Historical citations retain their original revision. |
| [Current index](../../docs/specifications/current/README.md) | changed | Guides and application manuals | Check all domains including the separate wiki. |
| [Access](../../docs/specifications/current/access.md) | changed | Roles, accounts and agent reads | v1-accounts, v1-roles, v1-editorial. Require explicit delegated permissions. |
| [Acquisition](../../docs/specifications/current/acquisition.md) | changed | Intake, programmes, origins and result links | v1-intake, v1-origins, v1-reconcile. External providers need host qualification. |
| [Application](../../docs/specifications/current/application.md) | absent | Service registries and runtime OpenAPI | v1-contracts, v1-http. Check client compatibility for the changes below. |
| [Composition](../../docs/specifications/current/composition.md) | absent | Composition, rendering and assets | v1-composition, v1-assets. Distribution of composed articles remains separate. |
| [Contributions](../../docs/specifications/current/contributions.md) | absent | Drafts, evidence and editor | v1-drafts, v1-evidence. Distinguish evidence admission from reuse. |
| [Decisions](../../docs/specifications/current/decisions.md) | absent | Decisions, authority and handoff | v1-decisions, v1-authority, v1-handoff. Preserve the human decision boundary. |
| [Operations](../../docs/specifications/current/operations.md) | absent | Operations, maintenance, provider and runner | v1-operations, v1-maintenance, v1-provider. A local fixture cannot qualify a host. |
| [Publication](../../docs/specifications/current/publication.md) | absent | Pages, revision history, catalogue delivery | v1-pages, v1-project and bundled holds. Check private custody independently. |
| [Reader](../../docs/specifications/current/reader.md) | absent | Reader and [wiki](../../docs/specifications/current/wiki.md) | v1-reader, v1-wiki. Check both locales and hidden revisions. |
| [Web](../../docs/specifications/current/web.md) | absent | Registered views, Office and public pages | checkout browser exercise and v1-http. Session and content permissions remain separate. |
| [Target index](../../docs/specifications/target/README.md) | changed | Outstanding work by domain | Require evidence for each scenario before retirement. |
| [Acquisition target](../../docs/specifications/target/acquisition.md) | changed | Coverage and selection | Distinguish programme execution from useful autonomous acquisition at scale. |
| [Composition target](../../docs/specifications/target/composition.md) | absent | Portable pages and media | Test identity, digest, incomplete packages and revoked media. |
| [Decision target](../../docs/specifications/target/decisions.md) | changed | Challenge and attribution | Reproduce dissent and changed assessments with their own inputs. |
| [Publication target](../../docs/specifications/target/publication.md) | absent | Release, custody and withdrawal | Prove closure for historical links, assets, exports and downstream copies. |
| [Qualification](../../docs/specifications/target/qualification.md) | absent | Cross-service trials | Separate versioned software results, deployment and operational readiness. |
| [Reader target](../../docs/specifications/target/reader.md) | changed | Retrieval and contextual navigation | Compare precision, parent context and multilingual export on one edition. |

The tests in this table are under `app/tests` and `tools/dev/tests`. The current [manual index](../../app/manual/README.md) succeeds the individual application guides. Use [the operation lookup](../../tools/dev/docs.py) and current [schema registry](../../app/config/parameters.json) in place of a frozen historical API description.

## Differences to retain or qualify

All 133 original operation identifiers survive. The registered set adds A30 (acquisition origins) and A31 (link a result). The 40 view records match. Registry counts exclude independent routes. Compare historical consumers against O03 (delegated editorial role), A19 and A22 (timestamp representation), A21 (reviewer scope) and A23 (link action). Preserve schema and command compatibility evidence separately from access tests. The name of the service and its controller changed. Use the current entry points. Old scripts under the application have successors in development checks. Do not copy demonstration launchers or historical operating instructions into an installation.

## Change review

Run `python3 -IB tools/dev/docs.py check` and the [integrity fixtures](../../tools/dev/spec-integrity.md). The staged guard compares the original chapter bytes with the pinned manifest, including changes hidden by unstaged edits. It cannot determine whether a later summary omits a requirement. Review that question for each changed chapter, cite a decision for every replacement, and retain unresolved requirements in the target.

## Service and compatibility map

- The optics demonstration has its own [bootstrap](../../app/bootstrap.php) and [controller](../../app/src/Controller/OsApiController.php). Its historical seven-operation description depends on historical schema files. Resolve it in the source revision. Do not mix those R and P numbers with the installed service.
- The [installed reader](../../app/web/index.php) uses the [HTTP dispatcher](../../app/src/PrivateV1/Http.php) and [visitor adapter](../../app/src/PrivateV1/Visitor.php). Request `application/vnd.os.pages+json` for composed packages. The old `application/vnd.uk.pages+json` is accepted for the same composed response. Confirm the response type and shape before consuming it.
- The current service uses [programme operations](../../app/manual/programmes.md) A03, A05 and A08 for inspection, simulation and commitment. The PHP pilot and the fixture scheduler have separate recovery controls. See [operations](../../docs/specifications/current/operations.md).
- For delegated wiki access, authentication and OpenAPI limits see [access](../../docs/specifications/current/access.md#restricted-composed-reader) and [qualification](../../docs/specifications/target/qualification.md#recovery-regression-cases). For approval provenance distinguish native proposals from the [legacy path](../../app/manual/legacy.md).
