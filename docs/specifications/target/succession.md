# Supervisor succession

Qualify the [SoHub handover protocol adapted to this host](../../../scripts/dev/agents/README.md#transfer-the-supervisor) in the actual operator environment. The isolated first-launch recovery test does not qualify a live client.

Verify the [public handover](../../../notes/README.md) with a fresh checkout. Its decisions, campaigns, assignment rules and article versions must be sufficient to identify the next safe action without private evidence. Never replay a transcript.

The launcher and its modules must be tracked in `scripts/dev/` at the project root, with no private copy or wrapper elsewhere.

One launcher command, with or without a client name, must open the bound conversation in every state: already open, stopped, saved or never saved. Use the shared FORGE launcher `forge agent start ADP` without managing a separate terminal session. A conversation open outside that session cannot be moved, so the launcher names its terminal, the process and its start time, and opens nothing. A named client must eventually handle an already open window without requiring the operator to close the former client. The present refusal is an implementation gap. Resolve the session without losing work. If the common session holds an unrelated conversation, refuse and identify it without opening anything. A client that is not installed is refused before any change of holder. It must not duplicate a live conversation, type into any terminal, replace a lost history with an empty conversation or keep an outdated session name on resume. It must open in the ordinary display, never full screen, and with Remote Control on, so that the operator and the sessions of other projects can reach it. Sessions are named ADP OS with the client as suffix. Naming a client is the operator's decision to make it the holder. Without a name the holder stays. An agent cannot name a holder, and a client that cannot be opened changes nothing. A failed count of running work never blocks the change. When a running client's conversation cannot be established, it must stop and name the process. Offline tests cover these states. Confirm the first real opening through the common launcher, then record the result for SIW. Contact requires renewed operator direction.

The supervisor must never saturate the shared host. Its heavy works run one at a time, at low priority, once the host is calm. Four agents may run at the same time, and two during a heavy work. One command sets both numbers. An agent whose admission is under way counts. A heavy work ends with its launcher, with the heavy commands that it started, whatever thread asked for them, and nothing that it leaves behind keeps its place. The next one leaves it a second to end. It waits for a bounded time, says why it gives up and never stops an agent.

The client status line must name the project from its declared configuration when the supervisor works at the project root.

The [client controls](../../../scripts/dev/agents/README.md#transfer-the-supervisor) and offline tests cover selection, concurrency, failure and reversal. They do not prove an actual takeover. Require an effective authorized model, high effort and verification of the one-million-token auto-compaction window on the new process, an independent explanation of the checkpoint from the live incoming supervisor, notification routing verification and acknowledgement from the new holder. Confirm the original binding remains available for reversal. Verify these on each host and record the results privately.

## Supervision recovery

Verify that either client finds the same instructions and workstream method through a Git checkout alone. Discarding a private copy before classifying its differences or allowing a historical decision to restart work fails acceptance. The primary host must preserve the evidence behind decisions separately. A verified operator route on SoHub is required for every incoming holder. The first live transition and recovery still require their own evidence.

## Supervisor tools

During each live handover verify that neither client recreates a private instruction tree. Use the [offline checks](../current/README.md) to verify evidence and receipts, and demonstrate that normal work can resume without consulting historical guidance.

Qualify the [tracked commands](../../../scripts/dev/tracking/README.md) together with the private register on each host. Preserve private source references, corrections and historical receipts. Report drift or a missing register without fabricating a mandate. When qualifying a host, check the last fetched delivery against the remote revision. Preserve a stopped or incomplete workstream across recovery. Check interrupted progress moves with an unrelated invalid proof before accepting a new host. A production action or acquisition cannot serve as a tooling test.

## Resume without an investigation

An incoming supervisor must be able to check the active public path without any historical snapshot or dated evidence. Validate links from the active private index to tracked work files. A missing work file must fail handoff. Historical evidence remains available for separate integrity checks and investigation.
