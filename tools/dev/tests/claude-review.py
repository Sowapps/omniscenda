"""Exercise native Claude review with an interpreter standing in for the client."""
from argparse import Namespace
from contextlib import ExitStack, redirect_stdout
from io import StringIO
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

agents = Path(__file__).resolve().parents[1] / 'agents'
sys.path.insert(0, str(agents))
import capacity
import mission

execute = runpy.run_path(str(agents/'launch-agent.py'))['execute']
launcher = execute.__globals__
record = launcher['quota']
popen = subprocess.Popen
client = """
import json, os, sys
from pathlib import Path
assert not list(Path.cwd().iterdir())
assert 'ANTHROPIC_API_KEY' not in os.environ and 'GITHUB_TOKEN' not in os.environ
context = sys.stdin.read()
assert context.endswith('Contexte public été') and 'Mandat privé' not in context
print(json.dumps(dict(type='result', subtype='success', is_error=False, result='Review fixture')))
"""


class ClaudeReviewTests(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext(ExitStack())
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.job = dict(issue=9, id='CHECK', type='reviewer', provider='claude', model='fixture',
                        effort='low', base='0'*40, brief='Mandat privé',
                        public_context='Contexte public été', seconds=3)
        mission.validate(dict(repository=mission.PRODUCT, missions=[self.job]))
        self.args = Namespace(issue=9, approved=mission.sha(self.job), interactive=False,
                              retry_failed=False, confirm_claude_usage_credits_off=True)
        self.folder = self.root/'waves'/'9'
        self.calls = []
        self.limits = self.root/'claude-limits.json'
        self.auth = dict(loggedIn=True, authMethod='claude.ai', subscriptionType='max')
        self.program = client
        self.quota_phases = {}
        stack.enter_context(redirect_stdout(StringIO()))
        stack.enter_context(patch.object(subprocess,'check_output',self.authenticate))
        stack.enter_context(patch.object(subprocess,'Popen',self.launch))
        stack.enter_context(patch('shutil.which',return_value='/fixture/claude'))
        stack.enter_context(patch.object(capacity,'STATE',self.folder.parent))
        stack.enter_context(patch.object(capacity,'RESERVE',0))
        stack.enter_context(patch.dict(record.__globals__,STATE=self.root,subscription_status=lambda: (True, [])))
        stack.enter_context(patch.dict(launcher,resolve=lambda args: [self.job], quota=self.quota))
        stack.enter_context(patch.dict(os.environ,ANTHROPIC_API_KEY='fixture',GITHUB_TOKEN='fixture'))

    def authenticate(self, argv, **kwargs):
        self.assertEqual(argv,['/fixture/claude','auth','status'])
        self.assertEqual(list(Path(kwargs['cwd']).iterdir()),[])
        self.assertNotIn('ANTHROPIC_API_KEY',kwargs['env'])
        self.calls.append('auth')
        return json.dumps(self.auth)

    def launch(self, argv, **kwargs):
        self.assertEqual(argv[:2],['/fixture/claude','--print'])
        self.assertEqual(argv[argv.index('--tools')+1],'')
        self.assertEqual(argv[argv.index('--setting-sources')+1],'')
        self.assertEqual(argv[argv.index('--mcp-config')+1],'{"mcpServers":{}}')
        self.assertIn('--restricted',argv)
        self.assertIn('--strict-mcp-config',argv)
        self.assertIn('--no-session-persistence',argv)
        self.assertNotIn(self.job['public_context'],argv)
        self.assertTrue(kwargs['start_new_session'])
        self.assertEqual(capacity.report()['active'],['9'])
        self.calls.append('client')
        self.pid = popen([sys.executable,'-IB','-c',self.program],**kwargs)
        return self.pid

    def quota(self, provider, phase, issue, *, samples):
        self.calls.append(phase)
        value = self.quota_phases.get(phase)
        if value is not None:
            self.limits.write_text(json.dumps(value))
        else:
            self.limits.unlink(missing_ok=True)
        return record(provider,phase,issue,samples=samples)

    @staticmethod
    def exhausted():
        return dict(five_hour={'used_percentage': 19},
                    seven_day={'used_percentage': 100, 'resets_at': int(time.time())+600})

    def status(self):
        return json.loads((self.folder/'status.json').read_text())

    def test_explicit_context_and_unknown_quota_in_every_phase(self):
        self.program = 'import time; time.sleep(1.2)\n'+client
        self.assertEqual(execute(self.args),0)
        self.assertEqual(self.calls,['auth','before','client','checkpoint','after'])
        row = self.status()
        self.assertEqual((row['state'],row['exit_code']),('exited',0))
        self.assertEqual(row['account'],dict(before=[],after=[],checkpoints=1,available=0,
            missing_minutes={'before':[300,10080], 'after':[300,10080]}))
        self.assertEqual((self.folder/'REPORT.md').read_text(),'Review fixture')
        self.assertEqual(list((self.folder/'work').iterdir()),[])
        self.assertEqual(capacity.report()['active'],[])

    def test_declared_billing_is_insufficient(self):
        for status in (lambda: (False, []), lambda: (_ for _ in ()).throw(TimeoutError())):
            with patch.dict(record.__globals__,subscription_status=status), self.assertRaises(ValueError):
                execute(self.args)
            self.assertFalse(self.folder.exists())

    def test_exhausted_before(self):
        self.quota_phases['before'] = self.exhausted()
        with self.assertRaisesRegex(ValueError,'exhausted before'):
            execute(self.args)
        self.assertEqual(self.calls,['auth','before'])
        self.assertFalse(self.folder.exists())

    def test_exhausted_checkpoint(self):
        self.program = 'import time; time.sleep(20)'
        self.quota_phases['checkpoint'] = self.exhausted()
        with self.assertRaisesRegex(ValueError,'exhausted at checkpoint'):
            execute(self.args)
        self.assertEqual(self.status()['account']['exhausted_phase'],'checkpoint')
        self.assertEqual(self.status()['state'],'interrupted')
        self.assertEqual(self.pid.returncode,-9)
        self.assertEqual(capacity.report()['active'],[])

    def test_exhausted_after(self):
        self.quota_phases['after'] = self.exhausted()
        with self.assertRaisesRegex(ValueError,'exhausted after'):
            execute(self.args)
        row = self.status()
        self.assertEqual((row['state'],row['exit_code']),('interrupted',0))
        self.assertEqual(row['account']['exhausted_phase'],'after')
        self.assertEqual((self.folder/'REPORT.md').read_text(),'Review fixture')

    def test_timeout(self):
        self.job['seconds'] = 1
        self.args.approved = mission.sha(self.job)
        self.program = 'import time; time.sleep(20)'
        self.assertEqual(execute(self.args),124)
        self.assertEqual(self.status()['state'],'interrupted')
        self.assertEqual(self.pid.returncode,-9)
        self.assertEqual(capacity.report()['active'],[])

    def test_deadline_during_slow_checkpoint(self):
        self.job['seconds'] = 2
        self.args.approved = mission.sha(self.job)
        self.program = 'import time; time.sleep(20)'

        def delayed(*args, **kwargs):
            if args[1]=='checkpoint':
                time.sleep(5)
                self.fail('Checkpoint outlasted the review deadline')
            return self.quota(*args,**kwargs)

        with patch.dict(launcher,quota=delayed):
            self.assertEqual(execute(self.args),124)
        self.assertEqual(self.pid.returncode,-9)
        self.assertEqual(capacity.report()['active'],[])

    def test_sigterm_reaps_client(self):
        self.program = 'import time; time.sleep(20)'

        def terminate(*args, **kwargs):
            if args[1]=='checkpoint':
                os.kill(os.getpid(),signal.SIGTERM)
            return self.quota(*args,**kwargs)

        with patch.dict(launcher,quota=terminate), self.assertRaises(SystemExit) as failure:
            execute(self.args)
        self.assertEqual(failure.exception.code,143)
        self.assertEqual(self.pid.returncode,-9)
        self.assertEqual(self.status()['state'],'interrupted')
        self.assertEqual(capacity.report()['active'],[])

    def test_result_error_even_with_zero_process_exit(self):
        result = json.dumps(dict(type='result',subtype='success',is_error=True,result='error'))
        self.program = f'print({result!r})'
        with self.assertRaisesRegex(ValueError,'without a successful review result'):
            execute(self.args)
        self.assertFalse((self.folder/'REPORT.md').exists())
        self.assertEqual((self.status()['state'],self.status()['client_exit_code']),('failed',0))

    def test_interactive_and_unconfirmed_billing_refused_before_auth(self):
        self.args.interactive = True
        with self.assertRaisesRegex(ValueError,'batch review only'):
            execute(self.args)
        self.args.interactive = False
        self.args.confirm_claude_usage_credits_off = False
        with self.assertRaisesRegex(ValueError,'disable paid credits'):
            execute(self.args)
        self.assertEqual(self.calls,[])

    def test_non_subscription_refused(self):
        self.auth['authMethod'] = 'api_key'
        with self.assertRaisesRegex(ValueError,'subscription required'):
            execute(self.args)
        self.assertEqual(self.calls,['auth'])

    def test_manifest_requires_review_context_and_deadline(self):
        for overrides in (dict(type='executor'),dict(public_context='  '),
                          dict(public_context=None),dict(seconds=0),dict(seconds=True),
                          dict(isolation='bubblewrap')):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                mission.validate(dict(repository=mission.PRODUCT, missions=[self.job | overrides]))

    def test_stale_and_expired_quota_and_codex_policy(self):
        self.limits.write_text(json.dumps(self.exhausted()))
        old = time.time()-181
        os.utime(self.limits,(old,old))
        self.assertTrue(record('claude','before',9))
        data = self.exhausted()
        data['seven_day']['resets_at'] = int(old)
        self.limits.write_text(json.dumps(data))
        self.assertTrue(record('claude','before',9))
        with patch.dict(record.__globals__,codex_windows=lambda: []):
            self.assertTrue(record('codex','before',9))
        with patch.dict(record.__globals__,codex_windows=lambda: [(300,100,int(time.time())+600)]):
            self.assertFalse(record('codex','before',9))


if __name__ == '__main__':
    unittest.main()
