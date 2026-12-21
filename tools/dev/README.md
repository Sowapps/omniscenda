# Development tools

Run from the checkout root on Linux with Python 3.12+, PHP CLI 8.4.1+, Composer 2 and Git. The web application and its command-line workers run from app/ without this directory. Keep tests outside a mounted service checkout.

See [corpus supervision](corpus.md) for cross-channel inspection and local usage observations.

## Choose a check

| Command | Scope and access |
|---|---|
| `python3 -IB tools/dev/docs.py check` | Read registry, views and local document links. No account. |
| `python3 -IB tools/dev/docs.py find A19` | Show related commands, routes, fields and views as JSON. No account. |
| `python3 -IB tools/dev/check-host.py --agents` | Local binaries, client options and checkout. Add --access for GitHub write grant and client login. Use --claude only for that provider. |
| `python3 -IB tools/dev/tests/supervisor.py` | Simulated initial binding and concurrent terminal resume. No provider traffic. |
| `python3 -IB tools/dev/tests/coordinator.py` | Dedicated tmux sockets, concurrent session isolation, deadline, quota stop and model selection. No provider traffic. |
| `python3 -IB tools/dev/tests/mission.py` | Git archive, mock client, launch locks, quota ordering and final receipts. No provider traffic. |
| `node --test tools/dev/tests/requests.cjs` | Synthetic personal and review views in French and English, including unavailable references. |
| `python3 -IB tools/dev/tests/checkout.py --browser` | Disposable app-only Composer install from HEAD, anonymous and protected HTTP probes, optional Node.js and Playwright check. The test owns its listener. |
| `python3 -B tools/verify-v1.py --list` | Offline application suite names. Supply selected names to run them against committed app/. |
| `python3 -IB tools/dev/checks/release-check.py` | Synthetic restore and fallback with installed app/vendor. Optional --previous selects a separate prepared app/ build. |
| `python3 -IB tools/dev/checks/schedule-rehearse.py` | Offline scheduling, interruption and queue recovery with temporary keys. |

Use `python3 -IB tools/dev/checks/rehearse.py` for the store-only subset. The page comparison takes --before-port and --port for disposable local instances. The measure script takes --base-url for a disposable loopback service. Invoke each with python3 -IB. Never benchmark the shared site. Only run checks relevant to the change.

Browser checks require a Node runtime supported by the installed Playwright release, a resolvable playwright module and matching Chromium builds. The check prefers ordinary Node resolution. On the FORGE it can also resolve the global package through its CLI and use the shared browser cache. Codex assignments require tmux on the development host. Neither tmux nor Playwright is a web runtime dependency. Test lookup with `python3 -IB tools/dev/check-host.py --browser`. No system Chromium or application Node service is required.

## Supervision and local installation

Read [the agent procedure](agents/README.md) before commissioning work. Run `python3 -IB tools/dev/inspect-local.py` to check the maintained private inventory. Supply --baseline FILE separately to compare with the original delivery. The default check is read-only and reports paths only. Reconcile changes with their owner before switching.

Preview Git events with `python3 -IB tools/dev/git/install.py`. Preview the interpreter hook with `python3 -IB tools/dev/hooks/install.py`. Each accepts --install for an explicitly authorized local installation. Review existing hooks and linked worktrees first. Git hooks are shared between worktrees. Never install while another active branch lacks the handlers. The client must separately trust its own hook. Neither installer grants permissions.

Run `python3 -IB tools/dev/git/git-check.py staged` before committing. The message and history checks take a message file or commit respectively and compare identities to the current Git configuration. This default assumes a single approved author. Review historical multi-author commits with an explicit identity policy through metadata.py. A scan supplements manual review of authorship, rights and secrets.
