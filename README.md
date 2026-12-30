# Omniscenda

[Version 1.0.1 release notes](notes/history/v1.0.1.md) · [Docker](docker/README.md) · [Browse the knowledge catalogue](knowledges/README.md) · [Build and verify the installed articles](tools/dev/knowledge.md)

**Omniscenda (OS)** is a knowledge base for people and software. Read about a subject in the wiki, look up individual facts in its technical record, or query the same information through the API. Each view helps you follow a claim back to its sources and see what remains uncertain.

When a question has only a partial answer, you can request the missing detail. Contributors can build on existing evidence, propose corrections and review changes. The history preserves earlier revisions and the reasons behind decisions.

## Read the wiki

Open the [English wiki](http://127.0.0.1:18090/en/wiki/) or [Wiki en français](http://127.0.0.1:18090/fr/wiki/). These links use the default address of a running local instance. If you have a different instance address, append `/en/wiki/` or `/fr/wiki/`. To start your own, see [Run locally](#run-locally).

**Reading is anonymous by default.** Try this on a fresh installation.

1. Search for **Omniscenda** and open the [project article](http://127.0.0.1:18090/en/wiki/omniscenda).
2. Select **Technical record**. Find the abbreviation **OS** and follow its reference to the source.
3. Open the language menu or use the theme switch in the header without leaving the article.

On articles with multiple revisions, use **History** to compare changes. Where reuse is permitted, **Export** packages the selected content with attribution and a receipt. The bundled project article is available for reading and reference only.

## Sign in and contribute

Open **Member area** in the wiki header and choose **Knowledge requests**. Enter your **Personal key** and select **Sign in**. This opens a one-hour browser session. If the wiki itself requires sign-in, use the same personal key when prompted. Ask the instance administrator for access if you have no key.

- **Ask a question.** Describe a subject or a missing fact. Your private request shows available answers, supporting references and gaps that still need research.
- **Contribute or review.** With the appropriate permissions, propose a revision, examine its evidence or request reconsideration of a decision.
- **Build an integration.** Browse the [API documentation](http://127.0.0.1:18090/docs) and [OpenAPI specification](http://127.0.0.1:18090/openapi.json) without signing in. Protected calls require a bearer key or a personal session.

The [application manual](app/manual/README.md) covers browser, API and command-line workflows. The [request catalogue](app/catalogue/README.md) lets you preview research questions offline. Previewing a question never starts a research task.

The [documentation index](docs/README.md) separates audience guides, current contracts, proposed changes, development tools and project decisions.

## About the name

**Omni + scenda** expresses the project's aim to bring together knowledge across disciplines. The initials of the two parts give **OS**.

## Run locally

Use 64-bit Linux, Python 3.12+ with SQLite, Composer 2 and PHP CLI 8.4.1+ with the extensions in `app/composer.json` and `pcntl`. From the repository root, choose a new workspace directory outside the web root.

```sh
cd app
composer install --no-plugins --no-scripts --no-interaction
python3 -B bin/install.py --home "$HOME/omniscenda" --check
python3 -B bin/install.py --home "$HOME/omniscenda"
```

The installer starts a loopback-only service. Open the wiki to read. For first-time administration, open the [private workspace](http://127.0.0.1:18090/) and enter the key from the file identified by the installer. Keep the founder key private. Give other users their own accounts and permissions.

Repeat the last command with the same directory to return to your instance. See the [installation guide](app/install.md) for ports, restricted reading and existing workspaces.

## Hosting

The [hosting guide](app/hosting.md) covers the Apache entry point, HTTPS, storage and checks. On a hosted instance, open the site root for the wiki or `/workspace/` for the private workspace. The built-in PHP server is for local development only.

## Verify

From the repository root, run `python3 -B tools/verify-v1.py --list` for the offline suites or `python3 -B tools/verify-v1.py wiki requests resolve` for a first check. The verifier uses the committed application and temporary data. The separate optics example uses synthetic material.

The [optional acquisition provider](app/manual/provider.md) requires a separately configured worker account. No accounts, credentials, personal settings or production database are included.

Use the [specification register](docs/specifications/README.md) to trace a current interface, its original contract and outstanding work.
