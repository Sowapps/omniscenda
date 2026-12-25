#!/usr/bin/env python3
# Adapted from SoHub tests/handover.py by Florent HAZARD, revision c9a193c.
"""Disposable two-holder exercise. No real service, client or remote is used."""
import json
import runpy
import os
from pathlib import Path
import sys
import shutil
import subprocess as sp
import tempfile
import uuid


SOURCE = Path(__file__).resolve().parents[3]

old, new = str(uuid.uuid4()), str(uuid.uuid4())


def fixture(args, client='codex'):
    # Disposable client processes, never the installed account or interactive CLI.
    options = ['resume','--test',old] if client=='codex' else ['--session-id',new]
    script = 'import sys,subprocess;sys.exit(subprocess.call('+repr(list(args))+'))'
    return [str(Path(work)/client),'-c',script,*options]


def command(*args, expected=True, data='', env=None, native='codex'):
    call = sp.run(fixture(args,native) if native else args, cwd=root, input=data, text=True, capture_output=True,
                  env=base if env is None else env, timeout=15)
    assert (call.returncode == 0) == expected, (args, call.stderr)
    return call.stdout


def save(name, value):
    path = state/name
    path.write_text(value if isinstance(value, str) else json.dumps(value))
    path.chmod(0o600)


def launch(*args, **kw):
    return command('bash', 'tools/dev/adp.sh', *args, **kw)


with tempfile.TemporaryDirectory() as work:
    root = Path(work)/'local-repo'
    root.mkdir()
    for name in ('codex','claude'):
        shutil.copy(sys.executable,Path(work)/name)
    base = dict(PATH=work+os.pathsep+os.environ['PATH'], HOME=work, CODEX_THREAD_ID=old,
                GIT_CONFIG_NOSYSTEM='1', GIT_TERMINAL_PROMPT='0')
    command('git', 'init', '-qb', 'main')
    command('git', 'config', 'user.name', 'Test')
    command('git', 'config', 'user.email', 'test@example.invalid')
    import pty
    import fcntl
    from concurrent.futures import ThreadPoolExecutor
    dev = root/'tools/dev'
    shutil.copytree(SOURCE/'tools/dev',dev,ignore=shutil.ignore_patterns('__pycache__'))
    (root/'app').mkdir()
    shutil.copy(SOURCE/'app/composer.json',root/'app')
    (root/'.gitignore').write_text('/local/\n')
    state = root/'local/supervisor'
    state.mkdir(parents=True, mode=0o700)
    save('holder','codex '+old)
    save('thread',old)
    save('claude-lead.json',dict(thread=new,model='opus',effort='high'))
    options = runpy.run_path(str(dev/'agents/succession.py'))['claude_options'](state,new)
    assert options == ['--model','opus','--effort','high','--autocompact','1000000']
    assert 'claude --session-id UUID '+' '.join(options) in (dev/'agents/README.md').read_text()
    assert 'Codex' in launch('--check-holder')
    launch('--check-holder',native='claude',env={**base,'CODEX_THREAD_ID':''},expected=False)
    # The real public recovery check runs separately against the real catalogue.
    (dev/'agents/continuity.py').write_text('print("Test checkpoint")')
    notes=root/'notes/handover'
    notes.mkdir(parents=True)
    for plan in ('TEST-01','TEST-02','TEST-03','TEST-04','TEST-05'):
        (notes/(plan+'.md')).write_text('Fixture')
    command('git','add','.')
    command('git','commit','-qm','Initial fixture')
    head = command('git','rev-parse','HEAD').strip()
    remote = Path(work)/'remote.git'
    command('git','init','-q','--bare',str(remote))
    command('git','remote','add','origin',str(remote))

    def prepare(plan, source, target, outgoing, incoming):
        record = dict(plan=plan,version='test',base=head,approval='GO',holder=source,
                      evidence='fixture',transferTo=target,scope=['handover'],verified=head,
                      targetThread=incoming,sourceThread=outgoing,readiness='verified',
                      routing='tested',model='Claude Opus 5.6',effort='high',
                      review=dict(revision=head,independent='test review'))
        save(plan+'.pending.json',record)
        launch('--open',plan,native=source)
        launch('--snapshot',plan,native=source)
        launch('--transfer',source,target,plan,native=source,expected=False)
        (state/'active.json').rename(state/(plan+'.closed.json'))
        return record

    plan='TEST-01'
    untouched=root/'untracked'
    untouched.write_text('keep')
    record=prepare(plan,'codex','claude',old,new)
    transfer=('--transfer','codex','claude',plan)
    launch(*transfer,expected=False)
    command('git','push','-q','origin','main')
    for change in (dict(approval='NO'),dict(verified='a'*40),dict(targetThread=old),
                   dict(readiness=''),dict(scope=['verify']),dict(transferTo='codex'),
                   dict(routing=''),dict(model='wrong'),dict(effort='low'),dict(sourceThread=new)):
        save(plan+'.closed.json',{**record,**change})
        launch(*transfer,expected=False)
    save(plan+'.closed.json',record)
    untouched.write_text('changed')
    launch(*transfer,expected=False)
    untouched.write_text('keep')
    missions = root/'local/state/waves'
    missions.mkdir(parents=True,mode=0o700,exist_ok=True)
    with (missions/'1.mission').open('w') as active:
        fcntl.flock(active,fcntl.LOCK_EX)
        launch(*transfer,expected=False)
    # A crash after reservation must never transfer on blind retry.
    save(plan+'.transferred',head)
    launch(*transfer,expected=False)
    assert 'Codex' in launch('--status')
    (state/(plan+'.transferred')).unlink()  # isolated test fixture only
    def race(_):
        return sp.run(fixture(['bash','tools/dev/adp.sh',*transfer]),cwd=root,
                      env=base,capture_output=True,timeout=15).returncode
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(race,range(2))) == [0,1]
    assert 'Claude' in launch('--check-holder',native='claude')
    launch('--check-holder',expected=False)
    prepare('TEST-02','claude','codex',new,old)
    launch('--transfer','claude','codex','TEST-02',native='claude')
    assert 'Codex' in launch('--check-holder')
    launch(*transfer,expected=False)
    assert 'Codex' in launch('--status')

    def recover(source,target,plan,confirm):
        args=['bash','tools/dev/adp.sh','--recover',source,target,plan]
        master,slave=pty.openpty()
        try:
            with sp.Popen(args,cwd=root,env={**base,'CODEX_THREAD_ID':''},
                          stdin=slave,stdout=slave,stderr=slave) as child:
                os.write(master,(confirm+'\n').encode())
                return child.wait(timeout=12)
        finally:
            os.close(slave)
            os.close(master)
    for source,target,outgoing,incoming,plan in [('codex','claude',old,new,'TEST-03'),
                                                ('claude','codex',new,old,'TEST-04')]:
        prepare(plan,source,target,outgoing,incoming)
        launch('--recover',source,target,plan,native=None,expected=False)
        assert recover(source,target,plan,'cancel') != 0
        assert recover(source,target,plan,'RECOVER '+plan+' '+target) == 0
        assert target.capitalize() in launch('--check-holder',native=target)
    assert untouched.read_text()=='keep'
    untouched.unlink()
    assert recover('codex','claude','TEST-05','RECOVER TEST-05 claude\nmandate\nready\nroute\nreview\nGO') == 0
    assert 'Claude' in launch('--check-holder',native='claude')
    save('claude-lead.json',dict(thread=new,model='opus',effort='low'))
    launch('--status',expected=False)
    save('claude-lead.json',dict(thread=str(uuid.uuid4()),model='opus',effort='high'))
    launch('--status',expected=False)
    print('PASS SoHub handover, two native fixtures, reverse transfer, snapshot, stale evidence, concurrent calls, crash and operator quota recovery both ways')
