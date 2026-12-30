"""Small synthetic register for private tracking tests. Uses no installed private data."""
from hashlib import sha256
import json
from pathlib import Path
import shutil


def fixture(folder):
    tools = folder / 'scripts/dev/tracking'
    tools.mkdir(parents=True)
    for name in ('continuity.py', 'note.py'):
        shutil.copyfile(Path(__file__).resolve().parents[1] / 'tracking' / name, tools / name)
    root = folder / 'local'
    source = '../notes/2026-12-22-continuity.md'
    files = {
        'notes/origins.json': json.dumps({'BASE-02': source[3:] + '#rule'}),
        'work/checkpoint.md': '# Checkpoint\n[Work](follow-up.md)',
        'work/work-example.md': 'Test work',
        'work/follow-up.md': f"""# Test
| Priority | Outstanding outcome | First step or dependency |
| --- | --- | --- |

| ID | State | Scope and next step | Record | Receipt |
| --- | --- | --- | --- | --- |
| WORK-02 | open | [example](work-example.md) | [rule]({source}#rule) | - |
""",
        'notes/receipts.md': f"""# Closed
| ID | State | Scope and next step | Record | Receipt |
| --- | --- | --- | --- | --- |
| CONT-01 | verified | Test | [plan]({source}#approval) | [receipt]({source}#receipt) |
""",
        source[3:]: """## Rule
Synthetic rule
## Approval
Plan CONT-01
SUP-004
Astra, full proposal
> Test
Operator, immediately following that plan
> GO
Astra's interpretation. Fixture
## Receipt
Plan CONT-01
Scope Fixture
Checks Test
Result Verified
Limits Synthetic
""",
    }
    manifest = {}
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        raw = path.read_bytes()
        manifest[name] = dict(bytes=len(raw), sha256=sha256(raw).hexdigest())
    (root / 'MANIFEST.json').write_text(json.dumps(manifest))
    return root
