"""Exercise the mission usage CLI with synthetic histories only."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).absolute().parents[1] / 'agents/usage.py'
PRIVATE = 'PRIVATE_FIXTURE_CONTENT'


class UsageTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.state = self.root / 'local/state/waves'
        self.script = self.root / 'scripts/dev/agents/usage.py'
        self.script.parent.mkdir(parents=True)
        shutil.copyfile(SCRIPT, self.script)

    def cli(self, *args):
        return subprocess.run([sys.executable, '-IB', str(self.script), *args],
                              cwd=self.root, capture_output=True, text=True, timeout=5)

    def history(self, issue=7):
        path = self.state / str(issue) / 'history.jsonl'
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def write(self, records, issue=7):
        rows = [dict(issue=issue, mission='METRICS', fingerprint='a' * 64,
                     time='2026-12-21T11:00:00+00:00', internal=PRIVATE, **row)
                for row in records]
        self.history(issue).write_text(''.join(json.dumps(row) + '\n' for row in rows))

    def result(self, *args):
        process = self.cli(*args)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(process.stderr, '')
        self.assertNotIn(PRIVATE, process.stdout)
        self.assertNotIn('a' * 64, process.stdout)
        return json.loads(process.stdout)

    def assert_safe_failure(self, *args, message, status=1):
        process = self.cli(*args)
        self.assertEqual(process.returncode, status)
        self.assertEqual(process.stdout, '')
        self.assertIn(message, process.stderr)
        self.assertNotIn(PRIVATE, process.stderr)
        self.assertNotIn('Traceback', process.stderr)

    def test_attribution_totals_filters_and_retry(self):
        self.write([
            dict(state='running'),
            dict(state='failed', items=['a', 'a'], elapsed_ms=110, report_bytes=0,
                 usage=dict(coverage='complete', input_tokens=8, cached_input_tokens=0,
                            output_tokens=2, reasoning_output_tokens=1, total_tokens=10,
                            compaction_events=0, context_window_tokens=100)),
            dict(state='running'),
            dict(state='interrupted', items=['b', 'a'], elapsed_ms=90,
                 usage=dict(coverage='partial', total_tokens=999, input_tokens=998,
                            compaction_events=2, context_reset_events=1, context_window_tokens=200)),
            dict(state='running'),
            dict(state='exited', items=[], report_bytes=12,
                 usage=dict(coverage='complete', input_tokens=0, cached_input_tokens=0,
                            output_tokens=0, reasoning_output_tokens=0, total_tokens=0)),
        ])
        self.write([dict(state='running'), dict(state='exited', items=['b'],
                   elapsed_ms=0, usage=dict(coverage='unavailable', total_tokens=None))], 12)
        ignored = self.history('7.worker')
        ignored.write_text(PRIVATE)
        for name in ('mandate.json', 'REPORT.md', 'status.json'):
            self.history().with_name(name).symlink_to('absent')
        before = {issue: self.history(issue).read_bytes() for issue in (7, 12)}
        result = self.result()
        self.assertEqual(result, self.result())
        self.assertEqual(before, {issue: self.history(issue).read_bytes() for issue in (7, 12)})
        self.assertEqual([row['issue'] for row in result['attempts']], [7, 7, 7, 12])
        self.assertEqual([row['attribution'] for row in result['attempts']],
                         ['single', 'shared', 'unattributed', 'single'])
        self.assertEqual([row['attempt'] for row in result['attempts']], [1, 2, 3, 1])
        self.assertEqual(result['attempts'][1]['usage']['total_tokens'], 999)
        self.assertEqual(result['attempts'][1]['usage']['context_window_tokens'], 200)
        totals = result['totals']
        self.assertEqual(totals['retries'], 2)
        self.assertEqual(totals['unmeasured_attempts'], 1)
        self.assertEqual(totals['attempts_without_complete_total'], 2)
        self.assertEqual(totals['coverage'], dict(complete=2, partial=1, unavailable=1))
        self.assertEqual(totals['sums'], dict(input_tokens=8, cached_input_tokens=0,
                         output_tokens=2, reasoning_output_tokens=1, total_tokens=10,
                         compaction_events=2, context_reset_events=1, elapsed_ms=200,
                         report_bytes=12, brief_bytes=None))
        self.assertEqual(totals['samples']['total_tokens'], 2)
        self.assertEqual(totals['samples']['elapsed_ms'], 3)
        self.assertEqual(result['by_mission'][0]['totals']['attempts'], 3)
        self.assertEqual(result['by_item']['a']['sums']['elapsed_ms'], 110)
        self.assertEqual(result['by_item']['b']['attempts'], 1)
        self.assertIsNone(result['by_attribution']['shared']['sums']['total_tokens'])
        self.assertEqual(self.result('--issue', '7', '--item', 'a')['totals']['attempts'], 2)
        shared = self.result('--issue', '7', '--item', 'b')
        self.assertEqual(shared['totals']['retries'], 1)
        self.assertEqual(shared['by_item'], {})
        self.assertEqual(self.result('--issue', '99')['totals']['attempts'], 0)

    def test_legacy_orphan_and_unclosed_starts(self):
        self.write([
            dict(state='exited', elapsed_ms=77, items=['orphan']),
            dict(state='running'),
            dict(state='running'),
            dict(state='failed', exit_code=1),
            dict(state='running'),
        ])
        result = self.result()
        self.assertEqual(result['orphan_terminal_records'], 1)
        self.assertEqual([row['state'] for row in result['attempts']], ['running', 'failed', 'running'])
        self.assertEqual(result['totals']['retries'], 2)
        self.assertEqual(result['totals']['unmeasured_attempts'], 3)
        self.assertTrue(all(value is None for value in result['totals']['sums'].values()))
        self.assertEqual(self.result('--item', 'orphan')['attempts'], [])

    def test_link_during_execution_and_inconsistent_links(self):
        first = dict(state='running', items=['a'])
        self.write([first])
        self.assertEqual(self.result('--item', 'a')['totals']['unmeasured_attempts'], 1)
        self.write([first, dict(state='exited', items=['b'])])
        self.assert_safe_failure(message='inconsistent item attribution')
        self.write([first, dict(state='exited', items=['a'],
                                usage=dict(coverage='unavailable', observed_compactions=2))])
        row = self.result('--item', 'a')['attempts'][0]
        self.assertEqual(row['usage']['observed_compactions'], 2)
        self.assertIsNone(row['usage']['compaction_events'])

    def test_identity_change_cannot_close_start(self):
        rows = [dict(issue=7, mission='METRICS', state='running', fingerprint='a' * 64),
                dict(issue=7, mission='METRICS', state='exited', fingerprint='b' * 64, elapsed_ms=5),
                dict(issue=7, mission='OTHER', state='running', fingerprint='b' * 64),
                dict(issue=7, mission='OTHER', state='exited', fingerprint='b' * 64, elapsed_ms=10)]
        self.history().write_text('\n'.join(map(json.dumps, rows)))
        result = self.result()
        self.assertEqual(result['orphan_terminal_records'], 1)
        self.assertEqual([row['attempt'] for row in result['attempts']], [1, 1])
        self.assertEqual(result['totals']['sums']['elapsed_ms'], 10)

    def test_malformed_rows_fail_without_partial_output(self):
        bad_rows = [
            b'{"unfinished": "' + PRIVATE.encode(), b'\xff\n', b'\n',
            b'{"issue":7,"issue":7}\n', b'x' * (64 * 1024 + 1),
        ]
        for raw in bad_rows:
            with self.subTest(length=len(raw)):
                self.write([dict(state='running'), dict(state='exited')])
                with self.history().open('ab') as stream:
                    stream.write(raw)
                self.assert_safe_failure('--item', 'absent', message='line 3: invalid history record')
        invalid_values = [
            dict(items=[PRIVATE + '!']), dict(items=['a'] * 33), dict(items=['z' * 65]),
            dict(items=None), dict(elapsed_ms=-1), dict(report_bytes=True),
            dict(account=dict(checkpoints=1, available=2)), dict(usage=None), dict(usage=dict(coverage=PRIVATE)),
            dict(usage=dict(coverage='partial', output_tokens=1.5)),
            dict(usage=dict(coverage='complete', output_tokens=float('nan'))),
        ]
        for values in invalid_values:
            with self.subTest(fields=tuple(values)):
                self.write([dict(state='running'), dict(state='exited', **values)])
                self.assert_safe_failure(message='line 2: invalid history record')
        self.history().write_text('{"issue":8,"mission":"METRICS","state":"running"}\n')
        self.assert_safe_failure(message='line 1: invalid history record')

    def test_reject_inconsistent_complete_counts(self):
        full = dict(coverage='complete', input_tokens=8, cached_input_tokens=4,
                    output_tokens=2, reasoning_output_tokens=1, total_tokens=10)
        for override in (dict(total_tokens=999), dict(cached_input_tokens=9),
                         dict(reasoning_output_tokens=3), dict(input_tokens=None)):
            self.write([dict(state='running'), dict(state='exited', usage=full | override)])
            self.assert_safe_failure(message='line 2: invalid history record')

    def test_links_and_nonregular_histories(self):
        target = self.root / PRIVATE
        target.write_text(PRIVATE)
        history = self.history()
        history.symlink_to(target)
        self.assert_safe_failure(message='cannot read mission history safely')
        history.unlink()
        history.mkdir()
        self.assert_safe_failure(message='history is not a regular file')
        history.rmdir()
        os.mkfifo(history)
        self.assert_safe_failure(message='history is not a regular file')
        history.unlink()
        history.parent.rmdir()
        history.parent.symlink_to(self.root, target_is_directory=True)
        self.assert_safe_failure(message='cannot read mission history safely')
        history.parent.unlink()
        self.state.rmdir()
        self.state.symlink_to(self.root, target_is_directory=True)
        self.assert_safe_failure(message='cannot read or summarize mission histories safely')

    def test_empty_state_and_invalid_arguments(self):
        self.assertEqual(self.result()['totals']['attempts'], 0)
        self.assert_safe_failure('--item', PRIVATE + '!', message='opaque item', status=2)
        self.assert_safe_failure('--issue', PRIVATE, message='positive decimal', status=2)


if __name__ == '__main__':
    unittest.main()
