"""Exercise continuity in disposable private copies without Git, a client or a host profile."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tracking_fixture import fixture
INDEX = 'work/follow-up.md'
HISTORY = 'notes/receipts.md'
PLAN = 'notes/2026-12-22-continuity.md'
SCRIPT = '../scripts/dev/tracking/continuity.py'
GUIDE = 'work/work-example.md'


class Handoff(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = fixture(Path(tmp.name))
        self.original = (self.root / INDEX).read_bytes()
        self.index = self.root / INDEX
        self.row = next(line for line in (self.root / HISTORY).read_text().splitlines() if line.startswith('| CONT-01 '))
        self.manifest = self.root / 'MANIFEST.json'

    def invoke(self, *args, failure=None):
        proc = subprocess.run([sys.executable, '-IB', SCRIPT, *args], cwd=self.root, env={},
                              text=True, capture_output=True, timeout=10)
        if failure is None:
            self.assertEqual(proc.returncode, 0, proc.stderr)
        else:
            self.assertNotEqual(proc.returncode, 0, args)
            self.assertIn(failure, proc.stderr)
        return proc.stdout

    def replace(self, name, old, new):
        path = self.root / name
        text = path.read_text()
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1))

    def test_clean_handoff(self):
        before = {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        output = self.invoke('handoff')
        self.assertEqual(output, self.invoke('handoff'))
        self.assertEqual(output.splitlines()[1:], self.invoke('topic').splitlines()[1:])
        self.assertIn('active plans:', output)
        for line in self.index.read_text().splitlines():
            if line.startswith('| ') and line.split('|')[2].strip() in ('open', 'proposed', 'active', 'paused'):
                self.assertIn(line.split('|')[1].strip(), output)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()})

    def test_duplicate_launch_prompt(self):
        path = self.root / 'launch/initial.md'
        path.parent.mkdir()
        path.write_text('Stale copy')
        self.invoke('handoff', failure='Duplicate private launch prompt')

    def test_explicit_guide_update_and_replay(self):
        guide = self.root / GUIDE
        changed = guide.read_bytes() + b'\nReviewed fixture.\n'
        guide.write_bytes(changed)
        before = json.loads(self.manifest.read_bytes())
        self.invoke('handoff', failure='Unrecorded changes')
        self.invoke('record', failure='name every changed path')
        self.assertEqual(before, json.loads(self.manifest.read_bytes()))
        self.invoke('record', GUIDE)
        registered = self.manifest.read_bytes()
        before[GUIDE] = dict(bytes=len(changed), sha256=sha256(changed).hexdigest())
        self.assertEqual(before, json.loads(registered))
        self.invoke('record', GUIDE)
        self.assertEqual(registered, self.manifest.read_bytes())
        self.invoke('handoff')
        self.invoke('topic')

    def test_guide_does_not_authorize_fixed_files(self):
        original = self.manifest.read_bytes()
        with (self.root / GUIDE).open('ab') as out:
            out.write(b'\nReviewed fixture.\n')
        for name in ('notes/origins.json',):
            with self.subTest(name=name):
                self.invoke('record', GUIDE, name, failure='Only explicit tracking paths')
        with (self.root / 'notes/origins.json').open('ab') as out:
            out.write(b'\n')
        self.invoke('record', GUIDE, failure='name every changed path')
        self.assertEqual(original, self.manifest.read_bytes())

    def test_missing_work_link(self):
        self.replace(INDEX, "(work-example.md)", "(work-missing.md)")
        self.invoke("record", INDEX, failure="missing work file")

    def test_workstream_without_old_guides(self):
        for name in ("AGENTS.md", "docs/agents.md", "docs/decisions.md"):
            self.assertFalse((self.root / name).exists())
        self.assertIn("work-example.md", self.invoke("handoff"))

    def test_guide_cannot_replace_evidence(self):
        self.replace(PLAN, 'SUP-004', 'Damaged')
        self.invoke('record', GUIDE, PLAN, failure='Preserve earlier evidence')

    def test_guide_symlink(self):
        guide = self.root / GUIDE
        guide.unlink()
        guide.symlink_to(self.index)
        self.invoke('record', GUIDE, failure='Unsafe or missing')

    def test_missing_proposal(self):
        self.replace(PLAN, 'Astra, full proposal', 'Missing prompt')
        self.invoke('topic', failure='missing full proposal')

    def test_missing_answer(self):
        self.replace(PLAN, '> GO', '')
        self.invoke('handoff', failure='incomplete proposal')

    def test_unrelated_approval(self):
        self.replace(HISTORY, self.row, self.row.replace('CONT-01', 'OTHER-99'))
        self.invoke('handoff', failure='plan reference mismatch')

    def test_private_rule(self):
        self.replace(INDEX, '| WORK-02 | open |', '| WORK-02 | standing |')
        self.invoke('record', INDEX, failure='Invalid state')

    def test_origin_reuse(self):
        self.replace(INDEX, 'WORK-02', 'BASE-02')
        self.invoke('record', INDEX, failure='Reserved origin')

    def test_closed_receipts_are_append_only(self):
        self.replace(HISTORY, self.row, '')
        self.invoke('record', HISTORY, failure='Preserve earlier evidence')

    def test_retired_paths(self):
        for name in ('docs', 'AGENTS.md', 'CLAUDE.md'):
            path = self.root / name
            path.mkdir()
            self.invoke('handoff', failure='Retired private')
            path.rmdir()

    def test_close_moves_to_history(self):
        history = self.root / HISTORY
        self.index.write_text(self.index.read_text() + self.row + '\n')
        self.invoke('record', INDEX, failure='Duplicate active and historical ID')
        history.write_text(history.read_text().replace(self.row + '\n', ''))
        self.invoke('record', INDEX, HISTORY, failure='Move closed')
        # Begin a new fixture with a paused plan and no closure yet.
        self.replace(INDEX, self.row, self.row.replace('| verified |', '| paused |').split(' | [receipt]')[0] + ' | - |')
        self.reset_inventory()
        self.invoke('record')
        self.index.write_bytes(self.original)
        history.write_text(history.read_text() + self.row + '\n')
        self.invoke('record', INDEX, HISTORY)
        self.invoke('handoff')

    def reset_inventory(self):
        manifest = json.loads(self.manifest.read_bytes())
        for key in (INDEX, HISTORY):
            raw = (self.root / key).read_bytes()
            manifest[key] = dict(bytes=len(raw), sha256=sha256(raw).hexdigest())
        self.manifest.write_text(json.dumps(manifest))

    def test_unrelated_receipt(self):
        receipt = self.root / 'notes/2026-12-22-fixture.md'
        receipt.write_text('## Test\n\nPlan OTHER-99\nScope Test\nChecks Test\nResult Test\nLimits Test\n')
        self.replace(HISTORY, self.row, '| CONT-01 | verified | Test | [plan](../notes/2026-12-22-continuity.md#approval) | [receipt](../notes/2026-12-22-fixture.md#test) |')
        self.invoke('close', failure='receipt reference mismatch')

    def test_missing_receipt(self):
        self.replace(HISTORY, self.row, '| CONT-01 | verified | Test | [plan](../notes/2026-12-22-continuity.md#approval) | - |')
        self.invoke('close', failure='Invalid evidence')

    def test_live_and_paused_closure(self):
        for state in ('active', 'paused'):
            original = (self.root / HISTORY).read_text()
            self.replace(HISTORY, self.row, '')
            self.index.write_text(self.index.read_text() + self.row.replace('| verified |', f'| {state} |').split(' | [receipt]')[0] + ' | - |\n')
            self.reset_inventory()
            self.invoke('close', failure='work remains')
            self.index.write_bytes(self.original)
            (self.root / HISTORY).write_text(original)

    def test_duplicate(self):
        self.replace(HISTORY, self.row, self.row + '\n' + self.row)
        self.invoke('handoff', failure='duplicate ID')

    def test_lost_row(self):
        self.invoke('record')
        self.index.write_text(self.original.decode().split('| WORK-02')[0])
        self.invoke('record', INDEX, failure='Lost register row')

    def test_damaged_source(self):
        self.replace(PLAN, 'SUP-004', 'Damaged')
        self.invoke('topic', failure='Unrecorded changes')
        self.invoke('record', PLAN, failure='Preserve earlier evidence')

    def test_unsafe_path(self):
        self.replace(HISTORY, '../notes/2026-12-22-continuity.md#approval', '../AGENTS.md#approval')
        self.invoke('close', failure='Invalid evidence')

    def test_duplicate_heading(self):
        self.replace(PLAN, '## Approval', '## Approval\n\nDuplicate\n\n## Approval')
        self.invoke('handoff', failure='duplicate or empty section')

    def test_symlink(self):
        path = self.root / PLAN
        path.unlink()
        path.symlink_to(self.index)
        self.invoke('handoff', failure='Unsafe or missing')

    def test_new_entry_recovery_and_concurrency(self):
        self.invoke('record')
        line = '| TEST-99 | open | Test only · énoncé | [note](../notes/2026-12-22-fixture.md#test) | - |'
        self.index.write_text(self.index.read_text() + line + '\n')
        self.invoke('handoff', failure='fixture')
        note = 'notes/2026-12-22-fixture.md'
        (self.root / note).write_text('## Test\n\nUnanswered test question.\n')
        self.invoke('record', INDEX, failure='name every changed path')
        self.invoke('handoff', failure='Unrecorded changes')
        with ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(lambda _: self.invoke('record', INDEX, note), range(2)))
        self.assertEqual(outcomes[0], outcomes[1])
        previous = self.manifest.read_bytes()
        self.invoke('record', INDEX, note)
        self.assertEqual(previous, self.manifest.read_bytes())
        self.assertIn('TEST-99 open', self.invoke('topic'))
        self.assertEqual(len(list((self.root / 'state/continuity').glob('*.md'))), 2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
