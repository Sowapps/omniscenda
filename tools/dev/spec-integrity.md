# Specification baseline integrity

Run the worktree check with `python3 -IB tools/dev/spec-integrity.py`. It reads the
nineteen recovered specifications and `docs/specifications/baseline.sha256`
from this checkout and works without Git.

Each checksum covers the entire corresponding file in
`notes/history/specifications/`, including the final newline. The same
relative path under `docs/specifications/` must contain an active contract
without appended history, with LF endings and closed code blocks and
comments. The additional `current/wiki.md` is outside the inventory.

Call `python3 -IB tools/dev/spec-integrity.py --staged` from the staged Git check.
The staged mode reads the manifest and chapter blobs from the index. It compares
the staged manifest entry with HEAD, including its file mode, once HEAD has a
manifest. A first manifest can be staged together with the recovered chapters.
Both modes return 0 on success and 1 on an integrity or read failure.

Run `python3 -IB tools/dev/tests/spec-integrity.py -v` for the disposable
worktree and Git fixtures. Before first integration, compare all manifest
digests with the original sources independently. The check establishes byte
integrity against the manifest and basic block structure. Review active chapters
and their decisions separately.
