"""Exercise real tmux and the native launch path without using a model."""
import json
import os
from pathlib import Path
import runpy
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch
agents = Path(__file__).resolve().parents[1] / "agents"
sys.path.insert(0,str(agents))
import coordinator
from mission import validate

role = runpy.run_path(str(agents/'launch-role.py'))


class CoordinatorTests(unittest.TestCase):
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

    def test_native_default(self):
        job=dict(issue=7,id='T',type='reviewer',base='0'*40,provider='codex',
                 effort='low',model='fixture',brief='test')
        validate(dict(repository='Sowapps/omniscenda',missions=[job]))
        self.assertEqual((job['isolation'],job['seconds']),('native',900))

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
