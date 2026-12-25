# Local mission usage

The read-only CLI summarizes engineering mission receipts on the development
host. Use it from the checkout that owns the wave state.

```sh
python3 -IB scripts/dev/agents/usage.py
python3 -IB scripts/dev/agents/usage.py --issue 123
python3 -IB scripts/dev/agents/usage.py --issue 123 --item item_7
```

The CLI reads `local/state/waves/NUM/history.jsonl` relative to its checkout.
`--issue` selects one positive decimal issue number in canonical form. Without
it, the CLI visits numeric issue directories in numeric order. A missing wave
directory, issue directory or history contributes no records. Directory paths
and histories are opened without following symbolic links. The CLI reads no
mandate, report, client file, status file or separate quota log. Share the JSON
only with readers authorized to see the issue, mission and item identifiers.

## Receipts and attempts

A receipt identifies its issue, mission and state. A `running` row starts an
attempt. The immediately following `exited`, `failed` or `interrupted` row
closes it if the mission and fingerprint match. If both rows omit the
fingerprint, the mission is sufficient. An unmatched terminal row contributes
only to `orphan_terminal_records`. A start without a matching terminal keeps
the last recorded `running` state and unknown measurements. That state does
not establish that a process is active. Attempt numbering starts at one for
each issue and mission. Any later observed start is counted as a retry, even
when a filter hides the first start.

Set `items` in the mission **before** reviewing its approval fingerprint.
Reuse the same opaque ID through rejection, correction and verification.
Record every attempt, including one that produces no publishable article.
Use distinct links for shared work. Omit links for general engineering.
A start retains links even if the supervisor never records a result.
Reconcile an unfinished assignment before deciding whether further work is safe.

Terminal receipts can add the following fields.

- `items` lists up to 32 opaque identifiers, each 1–64 ASCII letters, digits,
  underscores or hyphens. Repeated identifiers collapse to one link.
- `elapsed_ms`, `brief_bytes` and `report_bytes` are nonnegative integers or null.
- `account` gives shared quota windows before and after the attempt and counts of checkpoint calls and available responses. Never assign account deltas to an article. The supervisor retains individual samples in the private quota log.
- `usage` carries token `coverage` (`complete`, `partial` or `unavailable`).
  Its nonnegative integer or null fields are `input_tokens`,
  `cached_input_tokens`, `output_tokens`, `reasoning_output_tokens`,
  `total_tokens`, `compaction_events`, `context_reset_events` and
  `context_window_tokens`. The separate `observed_compactions` counts distinct
  completed compaction items when seen. It is a lower bound. Missing measurements remain null. Older receipts
  without usage retain null usage. Legacy timestamps are insufficient for a
  recorded elapsed measurement.

The JSON includes an allowlisted record per attempt, totals across selected
attempts, and totals by mission, attribution class and exclusively linked item.
Unrecognized fields from the journal are discarded. A single item link receives
the exclusive total. Multiple distinct links classify the whole attempt as
shared. A missing or empty link list is unattributed. `--item` selects attempts
explicitly linked to that item, including shared attempts. Shared measurements
appear once in the selection and only in the shared attribution bucket. Item
totals receive no portion of shared work. The orphan count describes all
scanned histories for the issue selection because orphan rows establish no
attempt attribution.

## Measurements and failures

Coverage counts separate complete, partial and unavailable attempts.
`unmeasured_attempts` counts attempts with unavailable coverage or no known
token field. `attempts_without_complete_total` also includes partial
measurements and complete coverage with a missing total. Token sums use known
values from complete-coverage receipts only. The CLI preserves partial
observations on the attempt. Each aggregate field has a sample count, and a
sum with no samples is null. An observed zero contributes a sample. Event
counts, elapsed time and payload sizes are summed independently of token
coverage. Context window capacity is retained per attempt and has no sum.
Cached input and reasoning output can already be included in broader counters.
The CLI neither derives a total from component counters nor estimates quota
percentages, price, context occupancy or unobserved work.

The CLI reads up to each file's size at open. Concurrent appends can appear on
a later invocation. Across issues the report is not an atomic snapshot. A
history line is limited to 64 KiB, including its newline if present. Invalid
JSON, malformed receipt metadata or an unsafe or unreadable path ends the
command with exit 1 and a diagnostic on stderr. No partial JSON or raw
history content is emitted. Invalid arguments exit 2.

## Collection

Supervised Codex batches reduce one ephemeral JSONL turn in memory. Only
numeric observations and coverage reach the usage receipt. A complete sample
requires one start and completion, successful client exit and consistent
input, cached input, output and reasoning counters. Total equals input plus
output. An explicit total must agree. Lines over 256 KiB, malformed events
and interruptions can reduce coverage. Ambiguous turns have no token total.
The report size is measured in bytes. Elapsed time spans the attempt after
checkout through client monitoring and report checks. Preflight and final
quota checks are outside that interval. Quotas belong to the shared account.

Token completeness says nothing about context visibility. A fresh client,
a retry, a compaction and a reset are different. Record zero only for an
explicit zero. Do not infer occupancy from accumulated input or from the
context window size. Neither the supervising conversation nor other provider
clients are measured by this stream.

Run the offline checks with `python3 -IB scripts/dev/tests/usage.py`. They copy
the CLI into a temporary checkout with synthetic histories. Also run
`python3 -IB scripts/dev/tests/telemetry.py` for stream and coordinator checks.
See the [acquisition target](../../../docs/specifications/target/acquisition.md)
for remaining qualification work.

## Terminal recovery

Use `python3 -B scripts/dev/agents/launch-wave.py reconcile NUMBER` for a stopped
Codex supervisor with sealed worker evidence. A complete terminal `pending`
file is eligible when it is an owned regular file and agrees with the current
mandate and verified client result. The history append may still be missing.
The command records `reconciled.json` privately alongside `terminal.json` and
retains the original pending file, status, history and report. Partial, unsafe
or mismatched pending evidence leaves the attempt unresolved.

`python3 -B scripts/dev/agents/launch-wave.py status` can show
`reconciled_client_state` (`exited`, `failed` or `interrupted`) on an interrupted
supervisor row once it verifies the saved reconciliation for the current
attempt. Usage totals continue to follow `history.jsonl`. See the
[qualification target](../../../docs/specifications/target/qualification.md).
