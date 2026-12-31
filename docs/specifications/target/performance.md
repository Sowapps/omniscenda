# Light in every operation

[Reader](reader.md), [exchange](exchange.md) and [qualification](qualification.md) hold what each operation does. This chapter holds what it may cost.

## Acceptance criteria by request

| ID | Check |
| --- | --- |
| M1 | A page needs the same memory with 2,000 knowledges as with 600 |
| M2 | Routine delivery is independent of load testing. An explicitly requested measurement reports missing results and exceeded limits. |
| M3 | From its name, an operation leads to what starts it, what it gives and where it is followed |

## Reading, browsing and searching

- A visit opens the page it shows and a light index. It never reads the text of the other pages. 64 MiB at most with 2,000 knowledges, under the 128 MiB of the production.
- The pages of a language are prepared once for reading and for export, in groups, and shown in one operation. A visit that began on the former pages ends on them: its texts, copies and marks come from one edition.
- When the installed knowledges only gained some, a visit is served at once with the former pages while the next ones are prepared beside it. A knowledge that was withdrawn, corrected or restricted waits for its own pages, and is never shown as it was. A change of a right, a decision, a private record or the code waits too. A right that ends closes its pages at that moment, even when they were taken again from a former preparation.
- A search reads the different words of each page, then opens the pages that can answer, in the order of the results, and stops when the asked part is complete. The results and their order stay the same.
- The history of a knowledge reads its own record and its direct neighbours.
- What a catalogue of a release holds is proved whole at each visit, as before. An edition received beside the instance is named by its content and proved before it is shown. A visit then proves its inventories.

- The files of prepared pages have a bounded number, however many knowledges are written in a day.

## Receiving and writing

- A new knowledge writes its own files and the lists that name it. The other files of the edition are shared with the former one, on the disk too.
- 128 MiB at most. A cut, a full disk or a knowledge that cannot be read leaves the former edition in place.

## Export and management

- The export of a whole edition is written page by page and holds one page at a time, from the site and from the program. It is complete before its first byte leaves. Its bytes and its seal stay the same.
- The queue, the requests, the links, the comparison with the plan and the subjects have a limit each, measured like the rest.

## Qualification

The sender, receiver and disposable remote must share the same history immediately before the single change to exchange. Include prior test withdrawals in their baseline. Fail if the measured send does not report exactly one knowledge.

Measure the receipt of one knowledge from a shared baseline. When the fixture generates additional knowledges, prepare their Markdown in the private copy before cloning the second instance. Report this initial backlog separately and verify that the preparation changes only browsing pages. Keep the limits and measurement of subsequent sends and receipts unchanged, including all page changes caused by the measured operations.

The [manual workflow](../current/long-operations.md#manual-performance-measurements) implements the control path. Resource savings on full samples remain unmeasured. Follow the [manual performance decision](../../decisions/README.md#manual-performance-qualification). Ordinary checks must succeed without a performance receipt or a load test. This includes changes to application code, settings and the measurement tool. Verify this with no receipts present and a probe that fails on any automatic benchmark launch.

A supervisor running an exceptional measurement must verify that acquisitions are paused before preparing any fixture. Prevent new workers from starting during the run. Refuse an unknown state, an active worker or a production target. Preserve pending work and the prior pause on every exit. A test failure or cancellation must never restart acquisitions.

Measure only the operations and dataset needed to answer the stated question. Bound temporary storage and repeated work, watch resource pressure during the run and stop safely on overload. Check the selected operations against their limits and report incomplete results separately. The optional 2,000-knowledge sample uses varied words, links and lengths on a disposable copy. It requires no additional real acquisitions.

What an operation writes for its caller counts in its disk. What it is writing at the same moment, temporary files included, has a limit of its own. The time of a page is the middle one of three visits, and none may take twice the limit. An operation is measured through the entry that people use.

## Finding an operation again

Every operation is documented and referenced, the long ones first: what starts it, what it gives and where it is followed. A numbered operation stands in the register of the application. [One page](../current/long-operations.md) holds the others. A new or changed operation is delivered with its reference.

## Acceptance

Compare every page of the present edition in both languages, for reading and export, part by part. A withdrawn knowledge still readable, a changed word or a lost knowledge counts as a failure. The optional scale check must keep a page within the production memory limit on the isolated sample.

[Investigation evidence](../../../notes/history/evidence.md#target-performance).
