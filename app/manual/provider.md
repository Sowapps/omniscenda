# Optional acquisition provider

A worker uses either Codex or [Claude](#use-claude). The Codex requirements come first.

The application can serve the wiki, process requests and run offline tests with no model client. Only the worker handling a live job needs the settings below. Keep its credentials outside the web server, Git and development workspaces.

## Prepare a worker

Use Linux with procfs, util-linux (prlimit), DNS and a trusted CA store. Install the native Codex CLI on PATH. The adapter checks the 0.179.0 protocol and fails closed on a different version. Qualify changes to the protocol against the worker before updating the version guard. Development clients have separate requirements.

| Worker environment | Value |
|---|---|
| OS_MODEL_PROVIDER | `codex` (default) or `claude`. Applies to every live role of this worker. |
| OS_MODEL_LOGIN | Set to `native` to use the authorized worker's existing file-backed Codex ChatGPT login. Leave unset for an explicitly provisioned service identity. |
| OS_MODEL_AUTH_FILE | For service mode, absolute canonical path to a private auth.json owned by the worker with no group or other access. Unset this variable entirely in native mode. |
| OS_MODEL_NAME | Approved model to probe and to use whenever a role selects provider-default. Explicit role choices stay fixed. |
| OS_MODEL_STOP_PERCENT | Optional integer from 1 to 100. Stop when any reported window reaches it. Default 100. |

The operator must verify that paid overage and extra credits are disabled. The adapter neither buys credits nor requests a quota reset. A service key and a job authorization are separate from provider sign-in. Never mount a developer home or grant the web service privileged container access.

The trusted client runs under the authorized worker account in a private temporary home and working directory. In service mode the adapter exposes the selected identity through a sealed in-memory descriptor. Renew service credentials separately when needed.

In native mode the adapter gives Codex a symbolic link from its temporary home to `$HOME/.codex/auth.json`. Codex owns credential access and any ordinary refresh of that login. The adapter uses the path from the worker environment without opening, inspecting or copying the target. Native mode supports the standard file store at that location. Custom Codex homes and keyring-only logins require separate provisioning. Codex loads its settings and writes its local run state in the disposable tree.

Use a memory-backed private temporary filesystem. Abrupt termination may leave client-generated state there. The execution deadline excludes bounded shutdown and reaping (up to eight seconds each). The thread is ephemeral and read-only with no local shell, plugins, MCP, workspace environment, tool network or approval requests. The client itself needs network access to the provider. The worker account and its filesystem permissions remain a separate administrative boundary.

## Use Claude

Set `OS_MODEL_PROVIDER=claude`, `OS_MODEL_LOGIN=native` and `OS_MODEL_NAME` to a Claude Code alias such as `opus` or a full `claude-` model name. The worker account must already be signed in to Claude Code with a subscription. Service mode with a separate credential file is not available for Claude.

The adapter starts one `claude --print` process per turn in a temporary working directory, with restricted mode, no settings, hooks, skills, plugins of the user or saved session. The author and each opinion therefore run in separate conversations. The client keeps its own login in the worker home and refreshes it there. API keys and other environment variables do not reach it.

A supplied-input turn has no tool. A research turn has `os_search` and `os_read`, served by the application over the client's control channel, and the native `WebSearch` as an optional lead. A writing turn adds `os_check`, which answers a draft with the defects a program finds. Only documents read through `os_read` count as evidence. After twenty application calls the desk answers that the budget is reached, so the charged turn can still finish. The first event of each turn must show the requested model family, the subscription login and exactly these tools. Otherwise the turn stops.

Before each turn the adapter reads the five-hour and weekly windows. It stops when paid extra usage is enabled or cannot be verified, when a window is exhausted or when it reaches `OS_MODEL_STOP_PERCENT`. It also stops if the client reports paid usage during the turn. Turn telemetry adds `client` and the exact `served_model`. Plans, role settings and decisions record the selected provider. Changing it changes the model revision of new plans. Existing records keep theirs.

The adapter does not require one exact client version. It checks the session properties on every turn instead. Recheck a real turn after a client update.

## Check and run

From app/ use `python3 -B bin/model_adapter.py` for availability. It checks the configured client, isolated thread, account and reported quota without sending a model prompt. Exit 0 means the checks passed. Exit 2 reports a blocker. An unconfigured worker performs no client call.

The [runner](runner.md) and research worker share this adapter. Only approved passages may enter the prompt. The application validates the mandate and evidence rights. Each invocation checks quota again and validates JSON against the requested schema. Existing callers use the supplied evidence with search disabled. An answer is a proposal subject to review. Inspect job receipts before repeating interrupted work. An unknown charge or missing result needs reconciliation.

## Explicit live public search

An application caller with public research authority can pass `web=True, searches=events` to `invoke`, where `events` is a list. Only send inputs eligible for public research. The adapter clears the list at the start of the call and returns the structured answer through its ordinary return value. The search uses the Codex native route with live mode requested and checked, within the same isolated thread settings. The adapter accepts at most eight distinct observed Web actions and limits query and URL sizes. The existing deadline and wire limits still apply.

Each event carries `type` (`webSearch`), `action` (`search`, `openPage`, `findInPage`, `other` or null), `status` (`started` or `completed`), `queries` and `urls`. The latter two fields come from bound Codex item observations. URLs are taken from open and find actions and from structured result entries with an eligible top-level `url`, where present. Search actions can provide queries with no URLs. Item IDs, excerpts, page content and find patterns stay out of the list. A completed item reports the Codex lifecycle and does not establish source availability, authority or reuse rights.

The adapter rejects a completed turn without a completed search query, including when the answer contains apparent citations. It preserves observed evidence and usage from a confirmed completed search turn when later answer validation fails. Early protocol failures may leave consumption unknown. URL checks reject obviously private or invalid destinations from event data without resolving hostnames. The provider performs the live requests. The adapter can stop consuming an over-limit stream after observing it. Host qualification must establish actual live search under isolation before use.

## Optional turn telemetry

The adapter exposes turn observations through the optional `telemetry` mapping. The local Codex runner includes them under `providerTelemetry` in its JSON diagnostic, associated with the existing job, attempt and generation. Dry runs, fixture runs and synthetic runs omit the field. The runner can return observations from a confirmed turn even when the answer fails and reconciliation is needed.

| Field | Observation |
|---|---|
| `input_tokens`, `cached_input_tokens`, `output_tokens`, `total_tokens` | Provider totals for the turn where available. Cached inputs may already be included in the input count. |
| `context_window_tokens` | Provider-reported `modelContextWindow` from the latest token usage snapshot observed for the turn. |
| `last_input_tokens` | Provider-reported `last.inputTokens` from that snapshot. |
| `last_total_tokens` | Provider-reported `last.totalTokens` from that snapshot. |
| `compaction_events` | Number of distinct completed `contextCompaction` items observed in item notifications or the successful terminal snapshot. Item IDs are used only in memory to remove duplicates. |

A field is `null` when its measurement is unavailable. The context counters describe the last reported request. The adapter computes no utilization percentage. The compaction count covers observed completions and can be partial. A started item or the legacy `thread/compacted` notification alone leaves the count unavailable. The diagnostic contains no prompt, answer, compaction content or provider IDs.

Quota windows continue to measure account capacity. The existing usage mapping continues to carry aggregate turn token counters and confirmed requests for accounting. W10, G05 and research receipts keep their existing formats. The optional development monitor can store a local copy of selected numeric observations by attempt. The application never relies on that copy for accounting.

The offline provider test supplies synthetic protocol events. Subscription, deployment and research quality require live qualification.

## Research worker transport

The research worker searches public HTTPS publishers through the application collector. The isolated model receives a bounded selection plus paragraph identifiers. It can propose additional links to the collector. No native model web tool is required for this path. Native web events were absent in qualification and that optional route remains unqualified. A client readiness check alone cannot certify retrieval.

From the application directory, `python3 -IB bin/model_adapter.py --web` checks the isolated live search configuration without a prompt. Only a completed search event with a query verifies a live request. The [optional prospect action](investigate.md#diagnosing-stalled-work) sends the public title, any public translation, approved hosts and discovery instructions. Drafts, editorial objections and private findings stay out of the web request. Only observed, eligible addresses can enter collection. A search result is never itself an approved source.
