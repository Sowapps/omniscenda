"""Exercise real tmux and the native launch path without using a model."""
import json
import os
from pathlib import Path
import runpy
import sys
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
agents = Path(__file__).resolve().parents[1] / "agents"
sys.path.insert(0,str(agents))
import coordinator
import capacity
from mission import validate

role = runpy.run_path(str(agents/'launch-role.py'))


class CoordinatorTests(unittest.TestCase):
    def test_long_multilingual_assignment(self):
        with tempfile.TemporaryDirectory() as work:
            body = "été 世界 $HOME ' " * 1500
            command = [sys.executable, "-IB", "-c",
                       "import pathlib,sys;pathlib.Path('received').write_text(sys.argv[1])", body]
            self.assertEqual(coordinator.supervise(command, work, 124, 10, lambda: True,
                                                   {"PATH": "/usr/bin:/bin"}, interval=.1), 0)
            self.assertEqual((Path(work) / 'received').read_text(), body)

    def test_live_worker_without_coordinator_lock(self):
        with tempfile.TemporaryDirectory() as work, patch.object(capacity, 'STATE', Path(work)):
            root = Path(work)
            (root/'123.mission').touch()
            def check():
                self.assertEqual(capacity.report()['active'], ['123'])
                with self.assertRaises(ValueError):
                    with capacity.reserve(123):
                        self.fail('Duplicate task admitted')
                return False
            with self.assertRaisesRegex(RuntimeError, 'Quota'):
                coordinator.supervise(['/usr/bin/sleep','5'], work, 123, 6, check,
                                      dict(PATH=os.environ['PATH'], HOME=work),
                                      worker_lock=root/'123.worker')
            self.assertEqual(capacity.report()['active'], [])

    def test_isolated_tmux(self):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            before=os.getcwd()
            calls=[]
            def check():
                calls.append(True)
                return True
            program="""import pathlib,os,time
assert os.environ.get('TMUX','').startswith('/tmp/os-wave-')
assert 'GITHUB_TOKEN' not in os.environ
pathlib.Path('REPORT.md').write_text('fixture')
time.sleep(0.65)
"""
            with patch.dict(os.environ,GITHUB_TOKEN='test-only'):
                code=coordinator.supervise([sys.executable,'-IB','-c',program],work,123,4,
                                            check,dict(PATH=os.environ['PATH'], HOME=work, TMUX='foreign'),interval=0.1)
            self.assertEqual(code,0)
            self.assertTrue(calls)
            self.assertEqual((root/'REPORT.md').read_text(),'fixture')
            self.assertEqual(os.getcwd(),before)

    def test_failure_timeout_and_quota_stop(self):
        with tempfile.TemporaryDirectory() as work:
            def run(args,check=lambda:True):
                return coordinator.supervise(args,work,123,1,check,dict(PATH=os.environ['PATH'], HOME=work, TMUX='foreign'),interval=0.1)
            self.assertEqual(run(['/usr/bin/false']),1)
            self.assertEqual(run(['/usr/bin/sleep','3']),124)
            with self.assertRaisesRegex(RuntimeError,'Quota'):
                run(['/usr/bin/sleep','3'],lambda:False)
            self.assertEqual(run(['/usr/bin/true']),0)

    def test_deadline_survives_slow_checkpoint(self):
        with tempfile.TemporaryDirectory() as work:
            calls = []
            def slow():
                calls.append(True)
                time.sleep(1.6)
                return True
            # The worker must stop the client while the supervisor is still busy.
            command = [sys.executable,'-IB','-c',
                       "import time,pathlib;time.sleep(1.35);pathlib.Path('late').touch()"]
            code = coordinator.supervise(command,work,123,1,slow,
                                          dict(PATH=os.environ['PATH'], HOME=work),interval=0.1)
            self.assertEqual(code,124)
            self.assertEqual(calls,[True])
            self.assertFalse((Path(work)/'late').exists())

    def test_foreign_server_keeps_its_identically_named_session(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
            sock = str(Path(tmp)/'control')
            server = ['tmux','-S',sock,'-f','/dev/null']
            subprocess.run([*server,'new-session','-d','-s','os-123','sleep','20'], check=True)
            try:
                env = dict(PATH=os.environ['PATH'], HOME=tmp, TMUX=sock+',1,0')
                program = "import os,pathlib;pathlib.Path('owned').write_text(os.environ['TMUX'].split(',')[0])"
                code = coordinator.supervise([sys.executable,'-IB','-c',program],tmp,123,5,lambda:True,env)
                self.assertEqual(code,0)
                owned = (Path(tmp)/'owned').read_text()
                self.assertNotEqual(owned,sock)
                self.assertFalse(Path(owned).exists())
                subprocess.run([*server,'has-session','-t','=os-123'],check=True)
            finally:
                subprocess.run([*server,'kill-session','-t','=os-123'],check=True)

    def test_shutdown_checks_the_result_and_retries_only_its_session(self):
        real_run = subprocess.run
        attempts = []
        def flaky(argv, **kwargs):
            if 'kill-session' in argv:
                attempts.append(argv)
                if len(attempts) == 1:
                    return subprocess.CompletedProcess(argv, 1)
            return real_run(argv, **kwargs)
        with tempfile.TemporaryDirectory() as work, patch('subprocess.run', flaky):
            with self.assertRaisesRegex(RuntimeError,'Quota'):
                coordinator.supervise(['/usr/bin/sleep','5'],work,123,6,lambda:False,
                                      dict(PATH=os.environ['PATH'], HOME=work),interval=0.1)
        self.assertEqual(len(attempts),2)
        self.assertEqual(attempts[0],attempts[1])
        self.assertEqual(attempts[0][-2:],['-t','=os-123'])
        self.assertFalse(Path(attempts[0][2]).exists())

    def test_unconfirmed_shutdown_preserves_recovery_socket(self):
        real_run = subprocess.run
        attempts = []
        def unavailable(argv, **kwargs):
            if 'kill-session' in argv:
                attempts.append(argv)
                raise subprocess.TimeoutExpired(argv, 5)
            return real_run(argv, **kwargs)
        with tempfile.TemporaryDirectory() as work:
            try:
                with patch('subprocess.run', unavailable), self.assertRaisesRegex(
                        RuntimeError,'Cannot verify shutdown') as failure:
                    coordinator.supervise(['/usr/bin/sleep','8'],work,123,9,lambda:False,
                                          dict(PATH=os.environ['PATH'], HOME=work),interval=0.1)
                self.assertEqual(len(attempts),2)
                sock = Path(attempts[0][2])
                self.assertIn(str(sock),str(failure.exception))
                self.assertTrue(sock.is_socket())
                real_run(['tmux','-S',str(sock),'has-session','-t','=os-123'],check=True)
            finally:
                if attempts:
                    sock = Path(attempts[0][2])
                    def control(*args):
                        return real_run(['tmux','-S',str(sock),*args],capture_output=True,timeout=5)
                    coordinator.close_session(control,'os-123',str(sock))
                    sock.unlink(missing_ok=True)
                    (sock.parent/'exit').unlink(missing_ok=True)
                    sock.parent.rmdir()

    def test_native_default(self):
        job=dict(issue=7,id='T',type='reviewer',base='0'*40,provider='codex',
                 effort='low',model='fixture',brief='test')
        validate(dict(repository='Sowapps/omniscenda',missions=[job]))
        self.assertEqual((job['isolation'],job['seconds']),('native',900))
        with self.assertRaisesRegex(ValueError,'only available for Codex'):
            validate(dict(repository='Sowapps/omniscenda',missions=[
                dict(job,provider='claude',isolation='bubblewrap')]))

    def test_role_specific_sandbox_and_catalog(self):
        job=dict(id='T',type='executor',base='0'*40,provider='codex',
                 effort='low',model='fixture',brief='test')
        catalog=json.dumps(dict(models=[dict(slug='fixture', visibility='list',
                            supported_reasoning_levels=[dict(effort='low')])]))
        with patch('subprocess.run') as call:
            call.return_value.returncode=0
            call.return_value.stdout=catalog
            role['check_model'](job)
            with self.assertRaisesRegex(ValueError,'effort'):
                role['check_model'](dict(job,effort='high'))
            with self.assertRaisesRegex(ValueError,'not listed'):
                role['check_model'](dict(job,model='missing'))
        with patch.dict(role['command'].__globals__,options=lambda *args:[]), \
                patch('shutil.which',return_value='/usr/bin/codex'):
            command=role['command'](job,Path('/tmp/task/work'),False)
            self.assertIn('workspace-write',command)
            self.assertIn('--ephemeral',command)
            self.assertIn('sandbox_workspace_write.network_access=true',command)
            self.assertIn('approval_policy="never"',command)
            self.assertNotIn('bwrap',command)
        with self.assertRaisesRegex(ValueError,'timeout'):
            validate(dict(repository='Sowapps/omniscenda',missions=[dict(job,issue=1,seconds=0)]))


if __name__=='__main__':
    unittest.main()
