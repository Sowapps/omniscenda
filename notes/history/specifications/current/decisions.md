# Evidence, decisions and reversal

**Current** · Implemented locally

Use the private mutation envelope with proposal `id` and `reason`. HTTP uses POST with the role bearer key. The CLI uses the matching operation and a private role key file. A successful receipt returns the proposal ID, version and status. Re-read `list` to see the source decision, assessor and effects on published records.

| HTTP and CLI | Permitted actor | Effect |
| --- | --- | --- |
| `/api/allow` · `allow` | Validator or founder | Admit evidence for review |
| `/api/exclude` · `exclude` | Validator or founder | Restrict the source edition and re-evaluate affected visibility |
| `/api/assess` · `assess` | Reviewer or founder | Require `verdict` and a reason after source admission. Store the assessor and bind the finding to the proposal, subject revision, author, record and evidence. |
| `/api/approve` · `approve` | Validator or founder | Apply an eligible revision or confirm a current approval under the human control rules |
| `/api/changes` · `changes` | Validator or founder | Request a correction |
| `/api/reject` · `reject` | Validator or founder | Reject the pending proposal |
| `/api/withdraw` · `withdraw` | Validator or founder | Withdraw a current approval |
| `/api/reconsider` · `reconsider` | Founder | Use article ID, reason and a boolean published flag. With sourceId, hold or release every use of its URL. For media use asset ID and integer assetRevision, omitting sourceId. |

Role eligibility is only the first check. The service rejects superseded decisions, self-approval and delegated overrides of protected human decisions. A paused or finished mission blocks approval. The founder can still withdraw approval or exclude evidence. A business refusal returns HTTP 409. [Workflow implementation](../../../app/src/PrivateV1/Workflow.php) · [Rehearsal and limits](../../reports/sup-004-private-acquisition.md)

**Verdict.** Only `supported` allows delegated approval or a new delegated release. A finding of `contradicted`, `ambiguous` or `insufficient` remains in history and stops automated handoff. An authorized human retains discretion under the independence rules. A reviewer can separately return `decline` to the dispatcher without assessing the proposal. A free-text opinion alone cannot substitute for a verdict. The service checks the explicit decision and its binding. It cannot verify the truth of the reason.

**What can be reconstructed.** The private `list` history includes the successful action, actor, role, time, reason, version and result. Proposal decisions include an evidence digest. The legacy workflow does not capture model settings or guide versions. A pending proposal with an admitted source and only a legacy opinion can receive a new assessment. Resuming a mission changes its status. It does not reassess a closed decision with today's settings. An identical request replay can return the existing receipt.
