# Comparing subject naming rules

This is an isolated study of [cross-instance naming](../../../docs/specifications/target/homonyms.md#independent-naming-across-instances). It never writes to the OS catalogue or changes live routes. Run from the repository root on the FORGE. Offline checks use `python3 -IB tools/dev/tests/naming.py`. With a private study directory already present, `python3 -IB tools/dev/naming/study.py local/state/EXPERIMENT` prints a JSON report. No model is used in either command.

## Design

The frozen TSV contains 60 French inputs in five successive stages of 5, 10, 15, 15 and 15. Four editorial levels cover the general field through a specific property or phenomenon. The last stage contains three unseen families plus three other cases. Do not send annotations to a client. Do not adjust rules or prompts from holdout outputs.

- Direct asks the model for its own final path. Guided chooses a role from a common list and OS joins the name, noun and distinguishing detail. Both report the same diagnostic role.
- Facts asks independent factual questions. The first positive predicate in the fixed order determines the role, with ambiguity first. OS extracts a short noun phrase from the beginning of a factual definition, then assembles the address with the supplied name and identity clue. No model-selected type or address is requested. The alternative open wording extracts a role from a short free description using a fixed vocabulary. Compare open vs closed only on the first 15. Neither is an ontology or a guarantee of correct facts.
- Each normal method is repeated independently on the first 15. A group of five titles shares one context. A fresh client turn receives exactly the same group in each comparison. Responses correspond by position. Compare identical prompts separately from different names of one subject.
- The control uses the actual PHP route generator on titles alone and on two invented records with the same title, in both arrival orders. It does not simulate the rest of the production pipeline.

## Reading the evidence

Each row declares accepted broad roles, a pattern for its specific noun and space-separated required lexical clues (alternatives use a vertical bar). Score clues in the normalized name, noun and detail, not in the supplied title. For the two ambiguous prompts require no invented address. Syntax checks lowercase ASCII, hyphen separators and 64 characters as study criteria only. The address must also carry the required identity clues itself. The composite score requires all five tests. The title-only control reports the same alias and collision pairs. Inspect disputed answers before drawing conclusions. A lexical miss need not be a factual error. Exact repetition is a different measure. A correct-looking string alone cannot establish identity.

The two Titanic film prompts share one identity. Different subjects sharing an address and repeated names producing incompatible addresses are reported separately from the score. Dates, place variants and identity clues must survive normalization. Only a paired comparison on identical items is meaningful. These small, related examples cannot establish population accuracy.

## Live boundary

A live stage requires a separate current operator mandate covering its cost. Invoke `python3 -IB tools/dev/naming/study.py local/state/EXPERIMENT --stage N --weekly-limit P --budget B --review ISSUE` only within it. P is the approved maximum percentage used. B is the cumulative uncached input plus output budget including declared reviewer assignments. Supply each new review issue with another --review. Include the same earlier reviews automatically on restart. Set --reserve for remaining reviews and closing work. It is fixed from the first dispatch. The native OS adapter uses Codex, a ChatGPT account, low effort, no search and a 100-second timeout. Costs are checked between batches. A forecast cannot hard-limit an in-flight turn. Keep a separate allowance for unmetered supervision.

Keep the private directory intact. The protocol, input and budget are pinned. A started request without a complete receipt, a failure or unknown spend requires reconciliation before further dispatch. Never delete uncertain evidence or restart with a new directory to evade the limit. Resume the same command after a clean stop. Store no private inputs in Git.
