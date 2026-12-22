# Specification register

Start with the [implemented contracts](current/README.md) to use or check an interface. Read the corresponding [target contracts](target/README.md) before proposing a change. The [decision register](../decisions/README.md) distinguishes authority, alternatives and remaining choices.

## How to read the recovered contracts

The active portion of each chapter describes this branch. Its final fenced block preserves the complete historical text, including examples, limits, negative cases and original paths. Historical references resolve in the source revision. Some tools moved, some identifiers changed and some endpoints serve a separate demonstration. Do not execute legacy instructions as current procedures. Consult the current entry points first. Historical proposals retain their original status.

[Baseline checksums](baseline.sha256) bind the nineteen original chapter bodies independently of later edits. Read the [reconciliation](reconciliation.md) for path changes, unresolved findings, and acceptance boundaries. The additional [wiki chapter](current/wiki.md) remains active. Before retiring a requirement, identify its original source, scope, decision, delivered behaviour and positive and negative checks. Give a reason and a successor for every displaced contract.

## Historical source · e914c31

Preserved for comparison. Follow the active contracts above.

``````text
<!-- baseline:start -->
# Technical specifications

- [Current specification](current/README.md) covers implemented routes, commands, authentication and formats. Start here to build a client or verify behaviour.
- [Target specification](target/README.md) covers outstanding work and proposed changes. Start here when designing a change.

The two indexes use the same domain names for comparison. From the repository root, `python3 -B tools/docs.py find R02` looks up a contract ID and returns file paths and line numbers. It needs no application credentials.

The [repository OpenAPI file](../api/openapi.yaml) describes the optics API and keeps its relative schema references. For the private workspace's enabled JSON operations, use the current specification's private workspace section.
<!-- baseline:end -->
``````
