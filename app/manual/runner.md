# Local acquisition runner

Run one identified acquisition job from a private V1 instance. The application supplies the mandate, queued attempt, approved worker and mode, source references, and active capacity reservation. The console uses an existing scoped service key. It sends its requests through the local V1 adapter and keeps content and credentials out of its diagnostics.

```sh
python3 -B app/bin/v1_runner.py --home /path/to/private-instance \
  --key-file /path/to/worker.key --domain general --job JOB_ID
```

Use the same `OS_READER_MODE` as the service. In the default public mode the worker rechecks public coverage during the claim. In restricted mode the service account needs R02 to recheck automatic targets. The runner always authenticates the worker for acquisition operations.

The default `dry-run` reads and validates the mandate without claiming an attempt. The application may audit that read. A `ready` response describes the observed mandate and can become stale before a later execution.

- `--mode synthetic` submits a deterministic gap from an explicitly commissioned synthetic job.
- `--mode fixture --fixture /absolute/path/to/fixture.json` uses a local synthetic answer. The fixture contains `claims` and `gaps` arrays. Each claim has an `id`, `text`, `kind` (`fact` or `attribution`), and the list `evidence` of evidence IDs from the commissioned synthetic sources.
- `--mode codex` uses the optional [application provider](provider.md). When configured, it runs one isolated turn with the model, effort, instructions, and time limit frozen by the application. It needs a valid live mandate, a known capacity reservation, and A18 authority. The reservation and time limit bound dispatch eligibility. The adapter reports actual usage after the turn and exposes no hard token-cap input.

Use the CLI-only W06 mandate, W07 passage read, W08 one-use check, W09 pulse and W10 report. The service needs these grants and A08, A10 and A27 in its domain. Commission Codex only with A18, G04, an explicit author revision, a per-use source policy and a request-denominated reservation. A token ceiling precludes this mode. The service needs a current model grant on each source edition. Before every restricted retrieval the application checks the current lease and source-use policy and returns a bounded projection. The runner rechecks the exact source grants before execution and before A10. A10 creates an acquisition result and review case. When authorized, A18 reconciles actual usage by the same attempt ID. The runner records W09 phase and periodic provider heartbeats and a W10 report when those operations are granted.

| Status | Exit | Meaning |
| --- | ---: | --- |
| `ready` | 0 | Mandate checked in dry-run mode. |
| `completed` | 0 | A10 result and A18 settlement receipts confirmed. Check the reported overrun if any. |
| `reported` | 0 | A10 result confirmed. Settlement was outside this run's grants. |
| `blocked` | 1 | Configuration or mandate check failed before the claim request. |
| `reconcile` | 2 | Review the recorded phase, attempt, reservation, usage, and result references in the application. |

After an interruption or an uncertain receipt, reconcile the same attempt in the job and capacity views. Preserve late receipts and seek explicit retry authority after reconciliation. Each console call has one execution path and issues no retry of a claim, provider call, or write.

Keep each authorized UTF-8 passage under the private instance directory in `passages/<lowercase SHA-256>`. The directory and regular files must belong to the operator and deny group and other access. A file has a single link and contains 1–65536 bytes. One job reads at most 640 KiB of passages in all. Preserve custody separately from application backups. G05 shows each attempt's recorded phase, outcome, effect state and settlement. For a service assigned as author with G04, G05 can also present its W10 receipt as a structured `submit` report linked to the saved A10 result and settled capacity. When a stop leaves no W10 receipt, the attempt status and settlement remain visible and any missing author report stays pending.

Run the developer suite against synthetic doubles from the application checkout.

```sh
python3 -B app/tests/v1-runner.py
```
