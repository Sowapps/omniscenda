# Specification baseline integrity

Run the worktree check with `python3 -IB tools/dev/spec-integrity.py`. It reads the
nineteen recovered specifications and `docs/specifications/baseline.sha256`
from this checkout and works without Git.

Each recovered file ends in a top-level fenced code block immediately after
its active chapter text. Place the exact line `<!-- baseline:start -->` directly
after the opening fence and `<!-- baseline:end -->` directly before the closing
fence. Use LF throughout and end the file with a newline. Choose an outer fence
whose closing syntax does not occur inside the original text. The digest covers
the bytes between the marker lines, including the newline before the end marker.
The manifest uses one sha256sum record per recovered path, relative to
`docs/specifications/`. The retained `current/wiki.md` is outside this inventory.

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
