# Omniscenda

**Omniscenda (OS)** combines **Omni + scenda** to evoke knowledge in all its forms. Read an article, trace an assertion back to its evidence and reuse the supported parts. The local workspace also handles requests, draft revisions and decisions.

## Start a workspace

Use a 64-bit Linux system with Python 3.12+, PyYAML, Composer 2 and PHP CLI 8.4+ with ctype, curl, intl, mbstring, pcntl and posix. Some media checks use Pillow and Poppler. Install locked dependencies and check an empty workspace from the repository root.

```sh
cd app
composer install --no-plugins --no-scripts --no-interaction
python3 -B bin/install.py --home "$HOME/omniscenda" --check
python3 -B bin/install.py --home "$HOME/omniscenda"
```

Open [the wiki](http://127.0.0.1:18090/fr/wiki/) or [its English version](http://127.0.0.1:18090/en/wiki/). New installations include an [article about Omniscenda](http://127.0.0.1:18090/en/wiki/omniscenda) with its sources. It is anonymous by default on loopback. Use the reported local key file to sign in to [the workspace](http://127.0.0.1:18090/). Protect that file. Reuse the same home to return. The [installation guide](app/install.md) explains the port and access mode.

## Explore

- Readers can follow article links, compare revisions and export supported facts. The [application manual](app/manual/README.md) lists the available views and access rules.
- Contributors can start with the [request catalogue](app/catalogue/README.md). Previewing questions is offline. No research is dispatched automatically.
- Developers can inspect [the running API](http://127.0.0.1:18090/docs) or use `php bin/console api:describe` from `app/`.

## Verify

After installing dependencies, return to the repository root. Run `python3 -B tools/verify-v1.py --list` for the offline suites or `python3 -B tools/verify-v1.py wiki requests resolve` for a first check. The verifier uses the committed application and temporary data. The separate optics example uses synthetic material.

The distribution contains the application, manual, request catalogue and tests. The optional live provider requires a separately supplied adapter. No accounts, credentials, personal settings or production database are included.
