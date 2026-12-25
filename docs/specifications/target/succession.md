# Supervisor succession

Qualify the [SoHub handover protocol adapted to this host](../../../scripts/dev/agents/README.md#transfer-the-supervisor) in the actual operator environment. The isolated first-launch recovery test does not qualify a live client.

Verify the [public handover](../../../notes/README.md) with a fresh checkout. Its decisions, campaigns, assignment rules and article versions must be sufficient to identify the next safe action without private evidence. Never replay a transcript.

The launcher and its modules must be tracked in `scripts/dev/` at the project root, with no private copy or wrapper elsewhere.

One launcher command, with or without a client name, must open the bound conversation in every state: already open, suspended in its terminal, saved or never saved. It must never answer that the session is open and leave the operator to find it. The operator accepted one exception on 25 December 2026: a session open in a terminal outside tmux cannot be moved, so the launcher names that terminal, the process and its start time. It must not duplicate a live conversation, bring a suspended client back beside one in use, send keys unless a shell is editing its command line, replace a lost history with an empty conversation or keep an outdated session name on resume. It must open in the ordinary display, never full screen. Sessions are named ADP OS with the client as suffix. Naming a client is the operator's decision to make it the holder. Without a name the holder stays. An agent cannot name a holder, and a client that cannot be opened changes nothing. A failed count of running work never blocks the change. When a running client's conversation cannot be established, it must stop and name the process. Offline tests cover these states. Confirm the rejoin from an operator terminal.

The client status line must name the project from its declared configuration when the supervisor works at the project root.

The [client controls](../../../scripts/dev/agents/README.md#transfer-the-supervisor) and offline tests cover selection, concurrency, failure and reversal. They do not prove an actual takeover. Require an effective authorized model, high effort and verification of the one-million-token auto-compaction window on the new process, an independent explanation of the checkpoint from the live incoming supervisor, notification routing verification and acknowledgement from the new holder. Confirm the original binding remains available for reversal. Verify these on each host and record the results privately.
