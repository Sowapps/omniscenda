"""Rehearse direct startup, concurrent rejection and later resume without a client."""
import fcntl, hashlib, json, os, pty, shutil, subprocess as sp, tempfile, time, uuid
from pathlib import Path

base = Path(__file__).resolve().parents[3]
with tempfile.TemporaryDirectory() as name:
    project = Path(name)/'project'
    kit = project/'local'
    kit.mkdir(parents=True)
    dev = project/'scripts/dev'
    shutil.copytree(base/'scripts/dev',dev,ignore=shutil.ignore_patterns('__pycache__'))
    (project/'app').mkdir()
    (project/'app/composer.json').write_text('{"name":"sowapps/omniscenda"}')
    (kit/'supervisor').mkdir(mode=0o700)
    launcher = dev/'adp.sh'
    link = Path(name)/'adp'
    link.symlink_to(launcher)
    assert os.access(launcher, os.X_OK)
    assert sp.check_output([link,'--status'], text=True).strip() == 'First launch pending'
    # The private folder never holds a launcher.
    tools = project/'tools/dev'
    tools.mkdir(parents=True)
    inspect = ['python3', '-IB', shutil.copy(base/'tools/dev/inspect-local.py', tools)]
    (kit/'probe.py').write_text('# additional local tool')
    baseline = {'probe.py': {'sha256': hashlib.sha256((kit/'probe.py').read_bytes()).hexdigest()}}
    (kit/'MANIFEST.json').write_text(json.dumps(baseline))
    assert sp.run(inspect, capture_output=True).returncode == 0
    (kit/'adp.sh').write_text('# Copy')
    result = sp.run(inspect, capture_output=True, text=True)
    assert result.returncode == 2 and 'scripts/dev/adp.sh' in result.stdout
    (kit/'adp.sh').unlink()
    (kit/'probe.py').write_text('# changed')
    result = sp.run(inspect, capture_output=True, text=True)
    assert result.returncode == 2 and 'probe.py' in result.stdout
    script=dev/'agents/supervisor.py'
    assert all('tmux' not in p.read_text().lower() for p in (script,dev/'adp.sh'))
    stub="""
options=lambda mode: []
def first(folder):
    import time
    with open('init-count','a') as f: print('start',file=f)
    time.sleep(.15)
    bind(folder,str(uuid.uuid4()))
def interactive(command):
    assert command[:2]==['codex','resume']
    assert 'model_reasoning_effort="high"' in command and '--no-alt-screen' in command
    assert 'tui.fullscreen_transcript=false' in command and not any('approval_policy' in x for x in command)
    os.execvp('python3',['python3','-IB','client.py',command[-1]])
"""
    script.write_text(script.read_text().replace("if __name__ == '__main__':",stub+"\nif __name__ == '__main__':")
                      .replace("['codex','login','status']","['/usr/bin/true']"))
    (project/'client.py').write_text("""
import os,sys
with open('calls','a') as out:
    print(os.getpid(),os.ttyname(0),sys.argv[1],file=out)
input()
""")
    stub=Path(name)/'stub'
    stub.mkdir()
    (stub/'forge').write_text('#!/bin/sh\n# A stand-in for the launcher of the forge: one session, the environment of a new login.\n[ "$1 $2 $3 $4" = "agent start ADP --" ] || exit 64\nshift 4\nif [ -e "$HOME/session" ]; then echo joined > "$HOME/joined"; exit 0; fi\nexec env -i HOME="$HOME" PATH=/usr/bin:/bin TERM=xterm "$@"\n')
    (stub/'forge').chmod(0o755)
    clients=[]
    def run(in_terminal):
        master,slave=pty.openpty()
        env=dict(PATH=str(stub)+os.pathsep+os.defpath,HOME=name)
        if in_terminal:
            env['TMUX']='existing-terminal'
        p=sp.Popen([link if in_terminal else launcher],env=env,cwd=name,stdin=slave,stdout=slave,stderr=slave)
        clients.append((p,master,os.ttyname(slave)))
        os.close(slave)
    locks=[(kit/'supervisor'/n).open('w') for n in ('active.lock','launcher.lock')]
    try:
        for f in locks:fcntl.flock(f,fcntl.LOCK_EX)
        run(True)
        run(False)
        for i in range(100):
            if (project/'calls').exists() and sum(p.poll() is not None for p,_,_ in clients)==1:break
            time.sleep(.03)
        thread=str(uuid.UUID((kit/'supervisor/thread').read_text().strip()))
        assert (project/'init-count').read_text().splitlines()==['start']
        assert sorted(p.poll() or 0 for p,_,_ in clients)==[0,1]
        assert (project/'calls').read_text().splitlines()==[f'{p.pid} {tty} {thread}' for p,_,tty in clients if p.poll() is None]
        assert sp.check_output(['bash',dev/'adp.sh','--status'],text=True).strip()=='Holder: ADP OS Codex'
        for p,master,_ in clients:
            if p.poll() is None:
                os.write(master,b'\r')
                assert p.wait(timeout=4)==0
        # Simulate quota exhaustion after thread.started and before writing holder.
        holder = kit/'supervisor/holder'
        holder.unlink()
        assert 'Reconcile holder' in sp.check_output([launcher,'--status'],text=True)
        assert not holder.exists()
        receipt = kit/'supervisor/TEST-01.transferred'
        receipt.write_text('fixture')
        run(False)
        assert clients[-1][0].wait(timeout=4) != 0 and not holder.exists()
        receipt.unlink()
        run(False)
        for i in range(100):
            if len((project/'calls').read_text().splitlines())==2:break
            time.sleep(.03)
        assert (project/'calls').read_text().splitlines()[1].endswith(' '+thread)
        assert holder.read_text().strip() == 'codex '+thread
        assert (project/'init-count').read_text().splitlines()==['start']
        assert (kit/'supervisor/thread').read_text().strip() == thread
        print('PASS one active terminal, concurrent rejection and later resume on the same thread')
    finally:
        for p,master,_ in clients:
            if p.poll() is None: os.write(master,b'\r')
            p.wait(timeout=4)
            os.close(master)
        for f in locks:f.close()
