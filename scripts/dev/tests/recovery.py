"""Recover one local synthetic batch after actual supervisor loss."""
from argparse import Namespace
import fcntl
import json
import os
from pathlib import Path
import runpy
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

agents = Path(__file__).resolve().parents[1]/'agents'
sys.path.insert(0, str(agents))
import capacity
import coordinator
from mission import sha
import recovery
import telemetry


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.state = Path(scratch.name)
        self.folder = self.state/'17'
        self.work = self.folder/'work'
        self.folder.mkdir(mode=0o700)
        self.work.mkdir()
        sockets = tempfile.TemporaryDirectory(prefix='os-wave-', dir='/tmp')
        self.addCleanup(sockets.cleanup)
        self.socket = str(Path(sockets.name)/'socket')
        self.job = dict(issue=17, id='RECOVERY', provider='codex', brief='Fixture', items=['case'])
        self.status = self.folder/'status.json'
        self.report = self.folder/'REPORT.md'
        self.running = json.dumps(dict(issue=17, mission='RECOVERY', fingerprint=sha(self.job),
                                       state='running', exit_code=None))
        self.status.write_text(self.running)
        self.history = self.folder/'history.jsonl'
        self.history.write_text(self.running+'\n')
        (self.folder/'mandate.json').write_text(json.dumps(self.job))
        (self.state/'17.mission').touch()

    def reconcile(self):
        return recovery.reconcile(self.state, 17, coordinator.stopped)

    def cli(self, *args):
        with patch.object(capacity, 'STATE', self.state), \
                patch.object(sys, 'argv', [str(agents/'launch-wave.py'), *args]):
            runpy.run_path(str(agents/'launch-wave.py'), run_name='__main__')

    def status_row(self):
        with patch.object(capacity, 'report', return_value={}), patch('builtins.print') as output:
            self.cli('status')
        self.assertEqual(output.call_count, 2)
        return json.loads(output.call_args.args[0])

    def wait_for(self, condition):
        until = time.monotonic()+5
        while not condition():
            if time.monotonic() >= until:
                self.fail('Timed out waiting for synthetic batch')
            time.sleep(.025)

    def fixture_receipt(self, code=0, report='fixture'):
        attempt = recovery.begin(self.folder, 17)
        if report is not None:
            self.report.write_text(report)
        (self.state/'17.worker').touch()
        recovery.seal(attempt, 17, self.socket, code, telemetry.empty())
        return attempt

    def test_gate_requires_matching_idle_reconciled_review(self):
        verify = runpy.run_path(str(agents.parents[2]/'tools/dev/git/acceptance.py'))['verify']
        self.job.update(type='reviewer', base='head')
        (self.folder/'mandate.json').write_text(json.dumps(self.job))
        self.status.write_text(json.dumps(dict(json.loads(self.running), fingerprint=sha(self.job))))
        self.fixture_receipt(report='ACCEPT')
        args = (self.folder, 17, 'head', 'Fixture')
        with self.assertRaises(ValueError):
            verify(*args)
        self.reconcile()
        self.assertEqual(verify(*args), recovery.digest(b'ACCEPT'))
        with recovery.idle(self.state/'17.worker', 'Worker'), self.assertRaises(ValueError):
            verify(*args)
        self.report.write_text('other\nACCEPT')
        with self.assertRaises(ValueError):
            verify(*args)

    def test_worker_seals_after_supervisor_is_killed(self):
        payload = """
import pathlib, sys, time
root = pathlib.Path.cwd().parent
(root/'started').touch()
while not (root/'finish').exists():
    time.sleep(.02)
(root/'REPORT.md').write_text('Synthetic report')
print('{"type":"turn.started"}', flush=True)
print('{"type":"turn.completed","usage":{"input_tokens":3,"cached_input_tokens":0,"output_tokens":2,"reasoning_output_tokens":0}}', flush=True)
"""
        program = """
import fcntl, os, pathlib, sys
sys.path.insert(0, sys.argv[1])
import coordinator
state = pathlib.Path(sys.argv[2])
with (state/'17.mission').open('rb') as guard:
    fcntl.flock(guard, fcntl.LOCK_EX)
    exit(coordinator.supervise([sys.executable, '-IB', '-c', sys.argv[3]],
        state/'17'/'work', 17, 8, lambda: True, dict(PATH=os.environ['PATH']),
        worker_lock=state/'17.worker', usage={}))
"""
        supervisor = subprocess.Popen([sys.executable, '-IB', '-c', program,
                                       str(agents), str(self.state), payload])
        attempt = None
        try:
            self.wait_for(lambda: (self.folder/'started').exists())
            attempt = next(self.folder.glob('codex-attempt-*'))
            with self.assertRaisesRegex(ValueError, 'Supervisor is still active'):
                self.reconcile()
            supervisor.kill()
            supervisor.wait(timeout=3)
            with self.assertRaisesRegex(ValueError, 'No terminal receipt'):
                self.reconcile()
            (self.folder/'finish').touch()
            terminal = attempt/'terminal.json'
            self.wait_for(terminal.is_file)
            socket = Path(json.loads(terminal.read_text())['socket'])
            self.wait_for(lambda: coordinator.stopped(str(socket))
                          and not capacity.locked(self.state/'17.worker'))
            with patch('builtins.print') as output:
                self.cli('reconcile', '17')
            result = json.loads(output.call_args.args[0])
            self.assertEqual(result['client_state'], 'exited')
            self.assertEqual(result['exit_code'], 0)
            self.assertEqual(result['usage']['total_tokens'], 5)
            self.assertEqual(result['report']['bytes'], len('Synthetic report'))
            sealed = (attempt/'reconciled.json').stat()
            self.assertEqual(result, self.reconcile())
            self.assertEqual(sealed.st_ino, (attempt/'reconciled.json').stat().st_ino)
            self.assertEqual(self.status.read_text(), self.running)
            self.assertEqual(self.history.read_text(), self.running+'\n')
            self.assertEqual(self.report.read_text(), 'Synthetic report')
            self.assertTrue(terminal.is_file())
            self.assertEqual(self.status_row()['reconciled_client_state'], 'exited')
        finally:
            (self.folder/'finish').touch(exist_ok=True)
            if supervisor.poll() is None:
                supervisor.kill()
                supervisor.wait(timeout=3)
            if attempt is not None:
                terminal = attempt/'terminal.json'
                self.wait_for(terminal.is_file)
                socket = Path(json.loads(terminal.read_text())['socket'])
                self.wait_for(lambda: coordinator.stopped(str(socket)))
                if (socket.parent/'exit').is_file():
                    (socket.parent/'exit').unlink()
                socket.unlink(missing_ok=True)
                socket.parent.rmdir()

    def test_normal_launcher_preserves_its_supervisor_receipt(self):
        execute = runpy.run_path(str(agents/'launch-agent.py'))['execute']
        job = dict(issue=18, id='NORMAL', provider='codex', seconds=4, brief='Fixture',
                   base='0'*40)
        env = execute.__globals__
        real_run = subprocess.run

        def run(argv, *args, **kwargs):
            if argv == ['codex', 'login', 'status']:
                return subprocess.CompletedProcess(argv, 0)
            return real_run(argv, *args, **kwargs)

        def command(job, work, interactive):
            return [sys.executable, '-IB', '-c',
                    "from pathlib import Path; Path('../REPORT.md').write_text('fixture')"]

        with patch.object(capacity, 'STATE', self.state), patch.object(capacity, 'RESERVE', 0), \
                patch.dict(env, resolve=lambda args: [job], quota=lambda *a, **k: True,
                           checkout=lambda base, work: work.mkdir(mode=0o700, parents=True),
                           command=command), patch.dict(env['role'], check_model=lambda job: None), \
                patch.object(subprocess, 'run', run):
            previous = os.umask(0o077)
            try:
                self.assertEqual(execute(Namespace(issue=18, approved=sha(job),
                                                  retry_failed=False, interactive=False)), 0)
            finally:
                os.umask(previous)
        terminal, = (self.state/'18').glob('codex-attempt-*/terminal.json')
        self.assertEqual(json.loads(terminal.read_text())['exit_code'], 0)
        status = self.state/'18'/'status.json'
        supervisor = status.read_bytes()
        self.assertEqual(json.loads(supervisor)['state'], 'exited')
        with self.assertRaisesRegex(ValueError, 'No unique recovery attempt'):
            recovery.reconcile(self.state, 18, coordinator.stopped)
        self.assertEqual(status.read_bytes(), supervisor)

    def test_rejects_live_worker_and_unclosed_session(self):
        attempt = self.fixture_receipt()
        with (self.state/'17.worker').open('rb') as guard:
            fcntl.flock(guard, fcntl.LOCK_EX)
            with self.assertRaisesRegex(ValueError, 'Worker is still active'):
                self.reconcile()
        with patch.object(coordinator, 'stopped', return_value=False):
            with self.assertRaisesRegex(ValueError, 'session shutdown'):
                self.reconcile()
        self.assertFalse((attempt/'reconciled.json').exists())

    def test_preserves_legacy_state_and_refuses_stale_attempt(self):
        with self.assertRaisesRegex(ValueError, 'No unique recovery attempt'):
            self.reconcile()
        attempt = self.fixture_receipt()
        pending = self.folder/'pending'
        pending.write_text('Incomplete supervisor receipt')
        with self.assertRaisesRegex(ValueError, 'receipt is pending'):
            self.reconcile()
        pending.write_text(self.running)
        pending.replace(self.status)
        with self.assertRaisesRegex(ValueError, 'No unique recovery attempt'):
            self.reconcile()
        self.assertTrue((attempt/'terminal.json').is_file())

    def test_recovers_pending_from_supervisor_stopped_before_status_replace(self):
        attempt = self.fixture_receipt()
        terminal = attempt/'terminal.json'
        pending = self.folder/'pending'
        program = """
import fcntl, json, os, runpy, signal, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
folder = Path(sys.argv[2])
job = json.loads((folder/'mandate.json').read_text())
terminal = json.loads(Path(sys.argv[3]).read_text())
receipt = runpy.run_path(str(Path(sys.argv[1])/'launch-agent.py'))['receipt']
def die(*args, **kwargs):
    os.kill(os.getpid(), signal.SIGKILL)
with (folder.parent/'17.mission').open('rb') as guard:
    fcntl.flock(guard, fcntl.LOCK_EX)
    Path.replace = die
    receipt(folder, job, 'exited', 0, usage=terminal['usage'], report_bytes=7,
            elapsed_ms=3, brief_bytes=7, account=dict(before=[], after=[], checkpoints=0, available=0))
"""
        worker = subprocess.run([sys.executable, '-IB', '-c', program,
                                 str(agents), str(self.folder), str(terminal)], timeout=5)
        self.assertEqual(worker.returncode, -signal.SIGKILL)
        self.assertTrue(self.history.read_bytes().endswith(pending.read_bytes()))
        self.assertEqual(self.status.read_text(), self.running)
        self.assertNotIn('reconciled_client_state', self.status_row())
        self.assertFalse((attempt/'reconciled.json').exists())
        originals = {path: (path.read_bytes(), path.stat().st_ino) for path in
                     (self.status, self.history, pending, terminal, self.report, attempt/'running.json')}
        result = self.reconcile()
        self.assertEqual(result['pending_sha256'], recovery.digest(originals[pending][0]))
        path = attempt/'reconciled.json'
        inode = path.stat().st_ino
        self.assertEqual(self.reconcile(), result)
        self.assertEqual(path.stat().st_ino, inode)
        row = self.status_row()
        self.assertEqual((row['state'], row['reconciled_client_state']), ('interrupted', 'exited'))
        for source, original in originals.items():
            self.assertEqual((source.read_bytes(), source.stat().st_ino), original)
        for changed in (pending, path, self.report):
            with self.subTest(changed=changed.name):
                data = changed.read_bytes()
                changed.write_bytes(data + b' ')
                self.assertNotIn('reconciled_client_state', self.status_row())
                changed.write_bytes(data)
        self.status.unlink()
        self.status.write_text(self.running)
        self.assertNotIn('reconciled_client_state', self.status_row())

    def test_pending_requires_complete_matching_regular_receipt(self):
        attempt = self.fixture_receipt(124, report=None)
        terminal = json.loads((attempt/'terminal.json').read_bytes())
        pending = self.folder/'pending'
        write_receipt = runpy.run_path(str(agents/'launch-agent.py'))['receipt']
        open_path = Path.open

        def stop_before_history(path, *args, **kwargs):
            if path == self.history:
                raise InterruptedError
            return open_path(path, *args, **kwargs)

        with patch.object(Path, 'open', stop_before_history):
            with self.assertRaises(InterruptedError):
                write_receipt(self.folder, self.job, 'interrupted', 124, usage=terminal['usage'],
                              report_bytes=None, elapsed_ms=0, brief_bytes=7,
                              account=dict(before=[], after=[], checkpoints=0, available=0))
        raw = pending.read_bytes()
        row = json.loads(raw)
        changes = dict(issue=18, mission='OTHER', fingerprint='wrong', items=[], state='running',
                       exit_code=124.0, report_bytes=0, usage={}, time='2020-01-01T00:00:00+00:00')
        malformed = [raw[:30], raw.rstrip(b'\n'), b'[]\n', b'{"issue": 18,' + raw[1:],
                     recovery.record_bytes({key: value for key, value in row.items() if key != 'account'})]
        malformed.extend(recovery.record_bytes(row | {key: value}) for key, value in changes.items())
        for window in (None, {}, dict(minutes=300, used_percent=101), dict(minutes=False, used_percent=10)):
            malformed.append(recovery.record_bytes(row | {"account": row["account"] | {"before": [window]}}))
        for data in malformed:
            with self.subTest(pending=data):
                pending.write_bytes(data)
                with self.assertRaisesRegex(ValueError, 'receipt is pending'):
                    self.reconcile()
                self.assertEqual(pending.read_bytes(), data)
        pending.unlink()
        pending.symlink_to(self.status)
        with self.assertRaises(OSError):
            self.reconcile()
        pending.unlink()
        os.mkfifo(pending)
        with self.assertRaisesRegex(ValueError, 'owned regular file'):
            self.reconcile()
        pending.unlink()
        self.assertFalse((attempt/'reconciled.json').exists())
        pending.write_bytes(raw)
        self.assertEqual(self.history.read_text(), self.running+'\n')
        self.assertEqual(self.reconcile()['client_state'], 'interrupted')
        self.assertEqual(self.history.read_text(), self.running+'\n')

    def test_rejects_changed_mandate_report_and_exit_code(self):
        attempt = self.fixture_receipt()
        mandate = self.folder/'mandate.json'
        mandate.write_text(json.dumps(dict(self.job, brief='Revised')))
        with self.assertRaisesRegex(ValueError, 'mandate fingerprint'):
            self.reconcile()
        mandate.write_text(json.dumps(self.job))
        self.report.write_text('changed')
        with self.assertRaisesRegex(ValueError, 'Report differs'):
            self.reconcile()
        self.report.unlink()
        (self.folder/'alternate').write_text('fixture')
        self.report.symlink_to('alternate')
        with self.assertRaises(OSError):
            self.reconcile()
        self.report.unlink()
        self.report.write_text('fixture')
        terminal = attempt/'terminal.json'
        row = json.loads(terminal.read_text())
        terminal.write_text(json.dumps(dict(row, exit_code=1)))
        with self.assertRaisesRegex(ValueError, 'Terminal receipt checksum differs'):
            self.reconcile()
        row.pop('seal_sha256')
        row['exit_code'] = True
        terminal.write_text(json.dumps(dict(row, seal_sha256=sha(row))))
        with self.assertRaisesRegex(ValueError, 'Invalid client exit code'):
            self.reconcile()

    def test_recovers_interruption_and_preserves_conflicting_reconciliation(self):
        attempt = self.fixture_receipt(124, report=None)
        result = self.reconcile()
        self.assertEqual(result['client_state'], 'interrupted')
        self.assertIsNone(result['report'])
        path = attempt/'reconciled.json'
        path.write_text('conflicting trace')
        with self.assertRaisesRegex(ValueError, 'Conflicting reconciled.json'):
            self.reconcile()
        self.assertEqual(path.read_text(), 'conflicting trace')

    def test_success_without_usable_report_is_uncertain(self):
        attempt = self.fixture_receipt(0, report=' \t\n')
        with self.assertRaisesRegex(ValueError, 'requires a nonblank UTF-8 report'):
            self.reconcile()
        self.assertFalse((attempt/'reconciled.json').exists())

    def test_failed_client_preserves_report_and_partial_receipt_is_refused(self):
        attempt = self.fixture_receipt(3)
        terminal = attempt/'terminal.json'
        original = terminal.read_bytes()
        terminal.write_bytes(original[:30])
        with self.assertRaises(json.JSONDecodeError):
            self.reconcile()
        self.assertFalse((attempt/'reconciled.json').exists())
        self.assertEqual(self.status.read_text(), self.running)
        terminal.write_bytes(original)
        result = self.reconcile()
        self.assertEqual((result['client_state'], result['exit_code']), ('failed', 3))
        self.assertEqual(self.report.read_text(), 'fixture')


if __name__ == '__main__':
    unittest.main()
