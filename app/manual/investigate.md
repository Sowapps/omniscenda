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
