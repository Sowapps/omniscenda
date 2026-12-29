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
INDEX = 'docs/follow-up.md'
PLAN = 'docs/evidence/2026-12-22-continuity.md'
SCRIPT = '../scripts/dev/tracking/continuity.py'
GUIDE = 'docs/agents.md'


class Handoff(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = fixture(Path(tmp.name))
        self.original = (self.root / INDEX).read_bytes()
        self.index = self.root / INDEX
        self.row = next(line for line in self.index.read_text().splitlines() if line.startswith('| CONT-01 '))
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
        for name in ('README.md', 'docs/specifications.md',
                     'docs/hosting.md', 'docs/product.md'):
            with self.subTest(name=name):
                self.invoke('record', GUIDE, name, failure='Only explicit tracking paths')
        with (self.root / 'docs/specifications.md').open('ab') as out:
            out.write(b'\nUnrelated fixture.\n')
        self.invoke('record', GUIDE, failure='name every changed path')
        self.assertEqual(original, self.manifest.read_bytes())

    def test_guide_handoff_anchor(self):
        self.replace(GUIDE, '## Article acquisition guide', '## Missing section')
        self.invoke('record', GUIDE, failure='acquisition guide heading')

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
        self.replace(INDEX, self.row, self.row.replace('CONT-01', 'OTHER-99'))
        self.invoke('handoff', failure='plan reference mismatch')

    def test_rule_demotion(self):
        self.invoke('record')
        self.replace(INDEX, '| PLAN-01 | standing |', '| PLAN-01 | proposed |')
        self.invoke('record', INDEX, failure='Preserve rule')

    def test_unrelated_receipt(self):
        receipt = self.root / 'docs/evidence/2026-12-22-fixture.md'
        receipt.write_text('## Test\n\nPlan OTHER-99\nScope Test\nChecks Test\nResult Test\nLimits Test\n')
        self.replace(INDEX, self.row, '| CONT-01 | verified | Test | [plan](evidence/2026-12-22-continuity.md#approval) | [receipt](evidence/2026-12-22-fixture.md#test) |')
        self.invoke('close', failure='receipt reference mismatch')

    def test_missing_receipt(self):
        self.replace(INDEX, self.row, '| CONT-01 | verified | Test | [plan](evidence/2026-12-22-continuity.md#approval) | - |')
        self.invoke('close', failure='Invalid evidence')

    def test_live_and_paused_closure(self):
        for state in ('active', 'paused'):
            self.replace(INDEX, self.row, f'| CONT-01 | {state} | Test | [plan](evidence/2026-12-22-continuity.md#approval) | - |')
            # Isolated fixture only. Never change the live plan.
            manifest = json.loads(self.manifest.read_bytes())
            raw = self.index.read_bytes()
            manifest[INDEX] = dict(bytes=len(raw), sha256=sha256(raw).hexdigest())
            self.manifest.write_text(json.dumps(manifest))
            self.invoke('close', failure='work remains')
            self.index.write_bytes(self.original)

    def test_duplicate(self):
        self.replace(INDEX, self.row, self.row + '\n' + self.row)
        self.invoke('handoff', failure='duplicate ID')

    def test_lost_row(self):
        self.invoke('record')
        self.replace(INDEX, self.row, '')
        self.invoke('record', INDEX, failure='Lost register row')

    def test_damaged_source(self):
        self.replace(PLAN, 'SUP-004', 'Damaged')
        self.invoke('topic', failure='Unrecorded changes')
        self.invoke('record', PLAN, failure='Preserve earlier evidence')

    def test_unsafe_path(self):
        self.replace(INDEX, 'evidence/2026-12-22-continuity.md#approval', '../AGENTS.md#approval')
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
        line = '| TEST-99 | open | Test only · énoncé | [note](evidence/2026-12-22-fixture.md#test) | - |'
        self.replace(INDEX, self.row, self.row + '\n' + line)
        self.invoke('handoff', failure='fixture')
        note = 'docs/evidence/2026-12-22-fixture.md'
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
