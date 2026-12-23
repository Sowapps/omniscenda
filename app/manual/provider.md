# Optional acquisition provider

The application can serve the wiki, process requests and run offline tests with no model client. Only the worker handling a live job needs the settings below. Keep its credentials outside the web server, Git and development workspaces.

## Prepare a worker

Use Linux with procfs, util-linux (prlimit), DNS and a trusted CA store. Install the native Codex CLI on PATH. The adapter checks the 0.179.0 protocol and fails closed on a different version. Qualify changes to the protocol against the worker before updating the version guard. Development clients have separate requirements.

| Worker environment | Value |
|---|---|
| OS_MODEL_AUTH_FILE | Absolute canonical path to a private auth.json owned by the worker with no group or other access. Use an account authorized for the workload. |
| OS_MODEL_NAME | Approved model to probe and to use whenever a role selects provider-default. Explicit role choices stay fixed. |
| OS_MODEL_STOP_PERCENT | Optional integer from 1 to 100. Stop when any reported window reaches it. Default 100. |

The operator must verify that paid overage and extra credits are disabled. The adapter neither buys credits nor requests a quota reset. A service key and a job authorization are separate from provider sign-in. Never mount a developer home or grant the web service privileged container access.

The trusted client runs under a dedicated worker account. The adapter uses a private temporary home and exposes the selected identity through a sealed in-memory descriptor. No developer profile is copied. Changes to this disposable identity do not update the source. Renew service credentials separately when needed. Use a disposable worker account with a memory-backed private temporary filesystem. Abrupt termination may leave client-generated state there. The execution deadline excludes bounded shutdown and reaping (up to eight seconds each). The native thread must be ephemeral, read-only and tool-free, with no tool network, workspace environment or approval requests. The client itself needs network access to the provider. The worker account and its filesystem permissions remain a separate administrative boundary.

## Check and run

From app/ use `python3 -B bin/model_adapter.py` for availability. It checks the configured client, isolated thread, account and reported quota without sending a model prompt. Exit 0 means the checks passed. Exit 2 reports a blocker. An unconfigured worker performs no client call.

The [runner](runner.md) and research worker share this adapter. Only approved passages may enter the prompt. The application validates the mandate and evidence rights. Each invocation checks quota again, uses an ephemeral read-only thread without tools and validates JSON against the requested schema. An answer is a proposal subject to review. Inspect job receipts before repeating interrupted work. An unknown charge or missing result needs reconciliation.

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

The offline provider test supplies synthetic protocol events. It does not qualify a subscription, a deployment or the quality of research.
