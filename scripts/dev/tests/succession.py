#!/usr/bin/env python3
# Adapted from SoHub tests/handover.py by Florent HAZARD, revision c9a193c.
"""Disposable two-holder exercise. No real service, client or remote is used."""
import json
import runpy
import os
from pathlib import Path
import sys
import shlex
import shutil
import subprocess as sp
import tempfile
import time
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
    return command('bash', 'scripts/dev/adp.sh', *args, **kw)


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
    dev = root/'scripts/dev'
    shutil.copytree(SOURCE/'scripts/dev',dev,ignore=shutil.ignore_patterns('__pycache__'))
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
    # A Claude session started from Codex inherits its thread and must not pass as Codex.
    launch('--check-holder',native='claude',env={**base,'CLAUDECODE':'1'},expected=False)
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
        return sp.run(fixture(['bash','scripts/dev/adp.sh',*transfer]),cwd=root,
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
        args=['bash','scripts/dev/adp.sh','--recover',source,target,plan]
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

    # Opening a client: start, resume or rejoin the one bound conversation. Claude is the holder here.
    stub = Path(work)/'stub'
    stub.mkdir()
    for name in ('claude','codex'):
        (stub/name).write_text('#!/bin/sh\ncase "$*" in *--help) echo "--disable --sandbox SESSION_ID"; exit;; esac\n{ echo "'+name+'"; for a in "$@"; do echo "$a"; done; '
                               'echo "color=${NO_COLOR-unset} codex=${CODEX_THREAD_ID-unset} claude=${CLAUDECODE-unset}"; } > "$HOME/opened"\n')
        (stub/name).chmod(0o755)
    base.pop('CODEX_THREAD_ID')
    env = {**base,'PATH':str(stub)+os.pathsep+os.environ['PATH'],'NO_COLOR':'1','TMUX_TMPDIR':work,'TERM':'xterm'}

    def terminal(*args):
        """Run the launcher on a real terminal. Return the process and a reader for its output."""
        master,slave=pty.openpty()
        child=sp.Popen(['bash','scripts/dev/adp.sh',*args],cwd=root,env=env,stdin=slave,stdout=slave,stderr=slave,
                       start_new_session=True)
        os.close(slave)
        def finish():
            out=b''
            try:
                while data:=os.read(master,4096):
                    out+=data
            except OSError:
                pass
            os.close(master)
            return child.wait(timeout=12),out.decode(errors='replace')
        return child,finish

    def opened(*args):
        (Path(work)/'opened').unlink(missing_ok=True)
        code,out=terminal(*args)[1]()
        assert code==0,out
        return (Path(work)/'opened').read_text().splitlines()
    window=['--settings','{"tui":"default"}','--model','opus','--effort','high','--autocompact','1000000']
    clean='color=unset codex=unset claude=unset'
    # The holder's history is lost: refuse, never continue with an empty conversation.
    code,out=terminal()[1]()
    assert code==1 and 'Saved conversation missing' in out and not (Path(work)/'opened').exists()
    # A reserved conversation that never held the project starts under its own ID.
    fresh=str(uuid.uuid4())
    save('claude-lead.json',dict(thread=fresh,model='opus',effort='high'))
    save('holder','codex '+old)
    # Naming a client makes it the holder, never from inside another client and only if it can open.
    named=lambda:(state/'holder').read_text().strip()
    for inherited in ('CLAUDECODE','CODEX_THREAD_ID'):
        env[inherited]=old
        code,out=terminal('claude')[1]()
        assert code==1 and 'Only the operator' in out and named()=='codex '+old
        del env[inherited]
    assert not (state/'holders.jsonl').exists()
    assert opened('claude')==['claude','--session-id',fresh,'--name','ADP OS Claude',*window,clean]
    assert named()=='claude '+fresh
    # An unused reserved conversation can be opened again, by name or as the holder, without another record.
    for args in (('claude',),()):
        assert opened(*args)[:3]==['claude','--session-id',fresh]
    record,=[json.loads(line) for line in (state/'holders.jsonl').read_text().splitlines()]
    assert (record['old'],record['new'],record['thread'],record['revision'])==('codex','claude',fresh,head)
    save('holder','codex '+old)
    prompts=Path(work)/'.claude/history.jsonl'
    prompts.parent.mkdir()
    prompts.write_text(json.dumps(dict(sessionId=fresh)))
    code,out=terminal('claude')[1]()
    assert code==1 and 'Saved conversation missing' in out and named()=='codex '+old
    prompts.unlink()
    save('claude-lead.json',dict(thread=new,model='opus',effort='high'))
    save('holder','claude '+new)
    saved=Path(work)/'.claude/projects/fixture'
    saved.mkdir(parents=True)
    (saved/(new+'.jsonl')).write_text('{}')
    for args in ((),('claude',)):
        assert opened(*args)==['claude','--resume',new,'--name','ADP OS Claude',*window,clean]
    assert opened('codex')[:2]==['codex','resume'] and named()=='codex '+old
    resumed=opened()
    assert resumed[:2]==['codex','resume'] and old in resumed and named()=='codex '+old
    broken=root/'local/state/waves/broken.mission'
    broken.mkdir()
    assert opened('claude')[1]=='--resume' and named()=='claude '+new
    broken.rmdir()
    assert json.loads((state/'holders.jsonl').read_text().splitlines()[-1])['running'] is None
    changes=[json.loads(line)['new'] for line in (state/'holders.jsonl').read_text().splitlines()]
    assert changes==['claude','codex','claude'] and (state/'holders.jsonl').stat().st_mode & 0o077 == 0

    # A descriptor that closes during the listing must not hide the open history.
    module=runpy.run_path(str(dev/'agents/succession.py'))
    process=Path(work)/'process'
    (process/'fd').mkdir(parents=True)
    for number in range(6):
        (process/'fd'/str(number)).symlink_to('rollout-'+old+'.jsonl' if number==3 else 'socket')
    real=os.readlink
    def vanishing(link):
        if Path(link).name!='3':
            raise FileNotFoundError(link)
        return real(link)
    os.readlink=vanishing
    try:
        assert module['histories'](process)==['rollout-'+old+'.jsonl']
    finally:
        os.readlink=real

    tmux=['tmux','-L','test','-f','/dev/null']
    running=[str(Path(work)/'claude'),'-c','import time;time.sleep(60)','--session-id',new]
    def until(check):
        for _ in range(100):
            if value:=check():
                return value
            time.sleep(.05)
        raise AssertionError('Timed out')
    def quiet(*args):
        return sp.run([*tmux,*args],env=env,capture_output=True,text=True,timeout=10).stdout.strip()
    try:
        sp.run([*tmux,'new-session','-d','-s','other','sleep 60'],env=env,check=True)
        sp.run([*tmux,'new-session','-d','-s','lead',*running],env=env,check=True)
        until(lambda:quiet('display-message','-p','-t','=lead:','#{pane_current_command}')=='claude')
        (Path(work)/'opened').unlink()
        for args in ((),('claude',)):
            child,finish=terminal(*args)
            until(lambda:quiet('list-clients','-F','#{client_session}')=='lead')
            quiet('detach-client','-s','lead')
            assert finish()[0]==0 and not (Path(work)/'opened').exists()
        assert quiet('list-panes','-a','-F','#{session_name}').splitlines()==['lead','other']
        quiet('kill-session','-t','=lead')
        # A client suspended in this terminal comes back with the same command, as often as needed.
        sp.run([*tmux,'new-session','-d','-s','same','-c',str(root),'bash --norc --noprofile -i'],env=env,check=True)
        def clients():
            return [int(p) for p in sp.run(['pgrep','-f','^'+str(Path(work)/'claude')+' .*'+new],
                                           capture_output=True,text=True).stdout.split()]
        def status(pid):
            return Path('/proc',str(pid),'stat').read_text().rpartition(')')[2].split()
        def front(pid):
            return status(pid)[0]!='T' and status(pid)[2]==status(pid)[5]
        def keys(*args):
            quiet('send-keys','-t','=same:',*args)
        keys(shlex.join(running),'Enter')
        first,=until(clients)
        until(lambda:front(first))
        keys('C-z')
        until(lambda:status(first)[0]=='T')
        for _ in range(2):
            keys('bash scripts/dev/adp.sh','Enter')
            until(lambda:front(first))
            keys('C-z')
            until(lambda:status(first)[0]=='T' and status(first)[5]==quiet('display-message','-p','-t','=same:','#{pane_pid}'))
        # From another terminal, the suspended client is continued and shown.
        child,finish=terminal()
        until(lambda:front(first) and quiet('list-clients','-F','#{client_session}')=='same')
        quiet('detach-client','-s','same')
        assert finish()[0]==0
        # The same when that terminal was left scrolled back: the command must reach its shell.
        keys('C-z')
        until(lambda:status(first)[0]=='T')
        quiet('copy-mode','-t','=same:')
        until(lambda:quiet('display-message','-p','-t','=same:','#{pane_in_mode}')=='1')
        child,finish=terminal()
        until(lambda:front(first) and quiet('list-clients','-F','#{client_session}')=='same')
        quiet('detach-client','-s','same')
        assert finish()[0]==0
        # A client in use elsewhere is shown. The one suspended here must stay suspended.
        keys('C-z')
        until(lambda:status(first)[0]=='T')
        sp.run([*tmux,'new-session','-d','-s','lead',*running],env=env,check=True)
        used=until(lambda:next((p for p in clients() if p!=first),None))
        def elsewhere(*suspended):
            keys('bash scripts/dev/adp.sh','Enter')
            until(lambda:quiet('list-clients','-F','#{client_session}')=='lead')
            assert status(used)[0]!='T' and all(status(p)[0]=='T' for p in suspended)
            quiet('detach-client','-s','lead')
            until(lambda:not quiet('list-clients'))
        elsewhere(first)
        # Even when the suspended one was opened last.
        keys(shlex.join(running),'Enter')
        late=until(lambda:next((p for p in clients() if p not in (first,used)),None))
        until(lambda:front(late))
        keys('C-z')
        until(lambda:status(late)[0]=='T')
        elsewhere(first,late)
        for pid in (used,late):
            os.kill(pid,9)
        until(lambda:clients()==[first])
        # Stopped without a waiting shell: it must continue and receive no key.
        for pid in clients():
            os.kill(pid,9)
        quiet('kill-session','-t','=same')
        until(lambda:not clients())
        sp.run([*tmux,'new-session','-d','-s','bare','-c',str(root),shlex.join(running)+'; sleep 60'],env=env,check=True)
        alone,=until(clients)
        until(lambda:front(alone))
        os.kill(alone,19)
        until(lambda:status(alone)[0]=='T')
        child,finish=terminal()
        until(lambda:front(alone) and quiet('list-clients','-F','#{client_session}')=='bare')
        assert 'adp.sh' not in quiet('capture-pane','-p','-t','=bare:')
        quiet('detach-client','-s','bare')
        assert finish()[0]==0
        os.kill(alone,9)
        quiet('kill-session','-t','=bare')
        until(lambda:not clients())
        sp.run([*tmux,'new-session','-d','-s','same','-c',str(root),'bash --norc --noprofile -i'],env=env,check=True)
        keys(shlex.join(running),'Enter')
        first,=until(clients)
        until(lambda:front(first))
        keys('C-z')
        until(lambda:status(first)[0]=='T')
        # A question asked by a script in that shell must not be answered.
        (root/'ask.sh').write_text('read -r -p "Confirm? " reply; echo "got=<$reply>"')
        keys('source ./ask.sh','Enter')
        until(lambda:'Confirm?' in quiet('capture-pane','-p','-t','=same:'))
        child,finish=terminal()
        until(lambda:quiet('list-clients','-F','#{client_session}')=='same')
        time.sleep(.5)
        assert status(first)[0]=='T' and 'got=' not in quiet('capture-pane','-p','-t','=same:')
        quiet('detach-client','-s','same')
        assert finish()[0]==0
        keys('Enter')
        (root/'ask.sh').unlink()
        # The client opened last wins over an older one left suspended.
        time.sleep(.3)
        keys(shlex.join(running),'Enter')
        second=until(lambda:next((p for p in clients() if p!=first),None))
        until(lambda:front(second))
        keys('C-z')
        until(lambda:status(second)[0]=='T')
        keys('bash scripts/dev/adp.sh','Enter')
        until(lambda:front(second))
        assert status(first)[0]=='T' and len(clients())==2 and not (Path(work)/'opened').exists()
        # From another window of the same session, select the client instead of nesting it.
        until(lambda:front(second))
        quiet('new-window','-t','=same:','-c',str(root),'bash --norc --noprofile -i')
        keys('bash scripts/dev/adp.sh','Enter')
        until(lambda:quiet('display-message','-p','-t','=same:','#{pane_current_command}')=='claude')
        for pid in (first,second):
            os.kill(pid,9)
        quiet('kill-session','-t','=same')
        until(lambda:sp.run(['pgrep','-f',new],capture_output=True).returncode)
        sessions=Path(work)/'.claude/sessions'
        sessions.mkdir()
        idle='import time;time.sleep(60)'
        # Launch arguments, conversation recorded by the client, launcher arguments, result.
        for client,args,serves,call,message in [
                ('claude',['--session-id',new],None,(),'outside tmux'),
                ('claude',['--continue'],new,(),'outside tmux'),
                ('claude',['--session-id',new],str(uuid.uuid4()),(),None),
                ('claude',['--continue'],None,(),'Cannot identify'),
                ('claude',['--resume','--model','opus'],None,(),'Cannot identify'),
                ('claude',['--session-id',str(uuid.uuid4())],None,(),'Cannot identify'),
                ('claude',['-p','--resume',new],None,(),None),
                ('codex',['-p','profile','resume',old],None,('codex',),'outside tmux'),
                ('codex',['resume',old],str(uuid.uuid4()),('codex',),None),
                ('codex',[],old,('codex',),'outside tmux'),
                ('codex',['exec','resume',old],None,('codex',),None)]:
            (Path(work)/'opened').unlink(missing_ok=True)
            history=Path(work)/('rollout-test-'+str(serves)+'.jsonl')
            history.write_text('')
            script='f=open('+repr(str(history))+');'+idle if client=='codex' and serves else idle
            save('holder','claude '+new)
            with sp.Popen([str(Path(work)/client),'-c',script,*args],cwd=root) as outside:
                record=sessions/(str(outside.pid)+'.json')
                try:
                    time.sleep(.3)
                    if client=='claude' and serves:
                        born=Path('/proc',str(outside.pid),'stat').read_text().rpartition(')')[2].split()[19]
                        record.write_text(json.dumps(dict(sessionId=serves,procStart=born)))
                        record.chmod(0o644)
                    code,out=terminal(*call)[1]()
                    assert (code==1 and message in out) if message else code==0,(args,serves,out)
                    # A session that cannot be moved must be named, never left for the operator to find.
                    assert message!='outside tmux' or '(process '+str(outside.pid)+', opened ' in out,out
                    assert (Path(work)/'opened').exists()==(message is None)
                    assert named().split()[0]==('codex' if client=='codex' and not message else 'claude')
                finally:
                    outside.kill()
                    record.unlink(missing_ok=True)
    finally:
        quiet('kill-server')
    save('holder','claude '+new)
    save('claude-lead.json',dict(thread=new,model='opus',effort='low'))
    launch('--status',expected=False)
    save('claude-lead.json',dict(thread=str(uuid.uuid4()),model='opus',effort='high'))
    launch('--status',expected=False)
    print('PASS SoHub handover, two native fixtures, reverse transfer, snapshot, stale evidence, concurrent calls, crash, operator quota recovery both ways, rejoining an open client and naming the holder')
