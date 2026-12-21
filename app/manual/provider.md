# Optional acquisition provider

The application can serve the wiki, process requests and run offline tests with no model client. Only the worker handling a live job needs the settings below. Keep its credentials outside the web server, Git and development workspaces.

## Prepare a worker

Use Linux with Bubblewrap user namespaces, util-linux (prlimit), DNS and a trusted CA store. Install the native Codex CLI on PATH. The adapter checks the 0.179.0 protocol and fails closed on a different version. Qualify changes to the protocol against the worker before updating the version guard. Development clients have separate requirements.

| Worker environment | Value |
|---|---|
| OS_MODEL_AUTH_FILE | Absolute canonical path to a private auth.json owned by the worker with no group or other access. Use an account authorized for the workload. |
| OS_MODEL_NAME | Approved model to probe and to use whenever a role selects provider-default. Explicit role choices stay fixed. |
| OS_MODEL_STOP_PERCENT | Optional integer from 1 to 100. Stop when any reported window reaches it. Default 100. |

The operator must verify that paid overage and extra credits are disabled. The adapter neither buys credits nor requests a quota reset. A service key and a job authorization are separate from provider sign-in. Never mount a developer home or grant the web service privileged container access.

## Check and run

From app/ use `python3 -B bin/model_adapter.py` for availability. It checks the configured client, isolated thread, account and reported quota without sending a model prompt. Exit 0 means the checks passed. Exit 2 reports a blocker. An unconfigured worker performs no client call.

The [runner](runner.md) and research worker share this adapter. Only approved passages may enter the prompt. The application validates the mandate and evidence rights. Each invocation checks quota again, uses an ephemeral read-only thread without tools and validates JSON against the requested schema. An answer is a proposal subject to review. Inspect job receipts before repeating interrupted work. An unknown charge or missing result needs reconciliation.

The offline provider test supplies synthetic protocol events. It does not qualify a subscription, a deployment or the quality of research.
