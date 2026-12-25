"""Rehearse direct startup, concurrent rejection and later resume without a client."""
import fcntl, hashlib, json, os, pty, shutil, subprocess as sp, tempfile, time, uuid
from pathlib import Path

base = Path(__file__).resolve().parents[2]
with tempfile.TemporaryDirectory() as name:
    project = Path(name)/'project'
    kit = project/'local'
    kit.mkdir(parents=True)
    dev = project/'tools/dev'
    shutil.copytree(base/'dev',dev,ignore=shutil.ignore_patterns('__pycache__'))
    (project/'app').mkdir()
    (project/'app/composer.json').write_text('{"name":"sowapps/omniscenda"}')
    (kit/'supervisor').mkdir(mode=0o700)
    shortcut = kit/'adp.sh'
    original = b'# Original launcher\n'
    shortcut.write_bytes(original)
    receipt = {'adp.sh': {'sha256': hashlib.sha256(original).hexdigest()}}
    (kit/'MANIFEST.json').write_text(json.dumps(receipt))
    delivery = project/'delivery.json'
    delivery.write_text(json.dumps(receipt))
    (kit/'probe.py').write_text('# additional local tool')
    result = sp.run(['python3', '-IB', dev/'inspect-local.py', '--baseline', delivery],
                    capture_output=True, text=True)
    assert result.returncode == 2 and 'probe.py' in result.stdout
    receipt['probe.py'] = {'sha256': hashlib.sha256((kit/'probe.py').read_bytes()).hexdigest()}
    (kit/'MANIFEST.json').write_text(json.dumps(receipt))
    install = ['python3', '-IB', dev/'inspect-local.py', '--install-shortcut']
    shortcut.write_bytes(b'# Local edit\n')
    assert sp.run(install, capture_output=True).returncode == 2
    assert shortcut.read_bytes() == b'# Local edit\n'
    shortcut.write_bytes(original)
    for _ in range(2):
        sp.run(install, check=True, capture_output=True)
    assert (kit/'adp.sh.previous').read_bytes() == original
    assert os.access(shortcut, os.X_OK)
    assert sp.check_output([shortcut,'--status'], text=True).strip() == 'First launch pending'
    assert os.access(dev/'adp.sh', os.X_OK)
    shortcut.chmod(0o600)
    sp.run(install, check=True, capture_output=True)
    assert os.access(shortcut, os.X_OK) and (kit/'adp.sh.previous').read_bytes()==original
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
    clients=[]
    def run(in_terminal):
        master,slave=pty.openpty()
        env=dict(PATH=os.defpath,HOME=name)
        if in_terminal:
            env['TMUX']='existing-terminal'
        p=sp.Popen([shortcut if in_terminal else dev/'adp.sh'],env=env,cwd=name,stdin=slave,stdout=slave,stderr=slave)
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
        assert sp.check_output(['bash',dev/'adp.sh','--status'],text=True).strip()=='Holder: Astra SUP-004 Codex'
        for p,master,_ in clients:
            if p.poll() is None:
                os.write(master,b'\r')
                assert p.wait(timeout=4)==0
        # Simulate quota exhaustion after thread.started and before writing holder.
        holder = kit/'supervisor/holder'
        holder.unlink()
        assert 'Reconcile holder' in sp.check_output([shortcut,'--status'],text=True)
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
        sp.run(install, check=True, capture_output=True)
        assert (kit/'supervisor/thread').read_text().strip() == thread
        print('PASS one active terminal, concurrent rejection and later resume on the same thread')
    finally:
        for p,master,_ in clients:
            if p.poll() is None: os.write(master,b'\r')
            p.wait(timeout=4)
            os.close(master)
        for f in locks:f.close()
