# Research-led enrichment

This local worker operates on a single authorized French title and pinned edition. It uses a dedicated instance with application identities for authorship, source verification, assessment, validation and execution. Every role uses the same configured [model client](provider.md) in independent sessions. No application role gets a client credential or a shell. Only a trusted local operator with custody of the dedicated instance can commission it. Ordinary site readers and supervisors cannot enable this path through public forms.

From the application directory, use Python 3.12 or later and the normal installation dependencies. Supply the same absolute private directory, public article ID, positive revision, exact title and authorized request count for every action.

```sh
python3 -IB bin/investigate.py prepare --home "$INSTANCE" --id "$ARTICLE" --revision "$REVISION" --title "$TITLE" --budget "$LIMIT"
python3 -IB bin/investigate.py run --home "$INSTANCE" --id "$ARTICLE" --revision "$REVISION" --title "$TITLE" --budget "$LIMIT" --review-original
```

Preparation provisions only a new instance and verifies the original title and revision. It refuses to adopt an unrelated installation. The parent must exist, be private and stay outside deployment directories. The six-hour role grants apply only there. Do not copy credentials from an existing instance. The worker keeps identity management, evidence attestation and publication under separate application controls. Use the review switch only with permission to process the original article. Without this authority, stop at the study stage.

The index action checks public publisher access without generation. The blind action starts with the title alone. The study action continues research and evaluates candidate evidence. The run action includes research and the normal [three-role campaign](campaign.md). Each provider request, including an unsuccessful one, reserves a slot in the private ledger first. Missing final status requires reconciliation. Never edit the ledger to retry a paid turn. The status action reports counts. A03 shows the summary after commissioning. A11 governs access to detailed result findings. The [feedback journal](feedback.md) groups operational observations independently of approval.

The reference profiles in config/research.json give starting points and approved public hosts. Extend them for the discipline and geographical scope. The collector uses the publisher policy, URL validation, robots rules, size and time limits. It ignores arbitrary hosts, extracts passages in memory and records consulted addresses, retrieval times and document digests. The evidence store contains original factual notes with independent use assessments. A public page alone does not establish a right to retain or reprint its text. A rejected edition should prompt a search for a suitable alternative.

Review held and uncertain cases in the private instance before resuming. Never supply hand-written passages to complete an autonomous run. After an approved decision use the handoff action with the same arguments and separate absolute --outbox and --receipts directories and an approved --source. Transfer within the normal five-minute window. Verify Git preservation separately. Deployed instances still require their own configuration and service activation.

While a dispatch holds the lock, status reads the latest atomic checkpoint without changing it. The founder or authorized scheduling supervisor with A02 and A03 can see the same counts before a plan exists. Operational summaries exclude passages, replies and personal data.

Research checks the document digest and pins the supplied paragraphs again for the independent review. An assessment covers the factual note, rationale, caveats and attribution together. Only retained, authorized projections are eligible for registration. Keep essential unanswered questions in the private record. The current editorial exchange supports up to 12 thematic questions and 16 distinct evidence passages per commission. Oversized selections remain pending.

For a rejected source assessment, the repair action attempts a consolidated search for the missing material. It requires different documents and reserves capacity for another assessment and three separate editorial turns. Identical results leave the hold intact. Closing a feedback group never clears this hold. If there is no capacity for a complete pass, stop. A held commission alone gives no authority to publish, transfer, raise its limit or start another one.

## Cost and continuation

For a fresh study, budget eight model requests for the shortest complete path. Two independent surveys feed a checklist. One grouped dossier covers the themes, followed by source assessment and three separate editorial opinions. This is a minimum path, not a production estimate. The worker refuses to start this path with fewer slots. A targeted follow-up requires new evidence and its own assessment. Indexing and the metrics action spend no model requests. The prospect action, when useful on a held assessment, asks once for additional links across all gaps. It requires six remaining slots including the repair and editorial reserve. Never count unvisited links as sources. Use the same arguments on every call.

Only the trusted instance owner with a separate recorded mandate may use amend with --authorization and --authorized-total on a held pre-plan commission. Supply the original --budget unchanged. The amendment is an absolute total including the initial attempts. Repeating the same authorization never increments it. Authorizations carry no right to alter editorial findings or the subject. Active and unsettled turns disallow amendments.

The local metrics action reports one numbered row per provider attempt. Durations use milliseconds. Token totals include cached input where the client includes it. Before-call quota windows are shared provider readings. Never subtract them to calculate exact per-task cost. Unobserved context resets and compactions remain null. Feedback from legacy jobs is advisory and never retries a settled provider call.

A fresh publisher check precedes the source verdict. If bytes have changed, OS compares **all** paragraphs presented to the writer, including their locators. A changed or unavailable passage excludes the corresponding note. A changed wrapper with identical supplied paragraphs records both digests. Both situations require the verifier to evaluate the current selection before any drafting. After an interrupted check flagged as changed, use recheck on the same commission to reuse attributable notes and run only the missing assessment. This action never clears an editorial refusal.

If the provider returned a terminal assessment and its local processing was interrupted, settle applies only the latest matching validator receipt to its exact assessed notes. Repeating settle is a no-op. A negative decision remains binding. Missing provider responses and interrupted editorial calls require separate reconciliation. Operating changes never authorize a provider replay.
