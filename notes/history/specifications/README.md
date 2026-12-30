# Technical specifications

- [Current specification](current/README.md) covers implemented routes, commands, authentication and formats. Start here to build a client or verify behaviour.
- [Target specification](target/README.md) covers outstanding work and proposed changes. Start here when designing a change.

The two indexes use the same domain names for comparison. From the repository root, `python3 -B tools/docs.py find R02` looks up a contract ID and returns file paths and line numbers. It needs no application credentials.

The [repository OpenAPI file](../api/openapi.yaml) describes the optics API and keeps its relative schema references. For the private workspace's enabled JSON operations, use the current specification's private workspace section.
