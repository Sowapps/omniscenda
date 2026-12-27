"""One heavy work at a time, fewer agents meanwhile, and no wait without an end. No provider, no real load."""
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess as sp
import sys
import tempfile
import time

SOURCE = Path(__file__).resolve().parents[1] / 'agents'
with tempfile.TemporaryDirectory() as name:
    root = Path(name)
    agents = root / 'scripts/dev/agents'
    shutil.copytree(SOURCE, agents, ignore=shutil.ignore_patterns('__pycache__'))
    waves = root / 'local/state/waves'
    waves.mkdir(parents=True, mode=0o700)
    env = dict(PATH=os.environ['PATH'], HOME=name, OS_CALM_LOAD='1000', OS_RESERVE_MIB='0')

    def run(script, *args, **more):
        return sp.run([sys.executable, '-IB', '-c', 'import runpy,sys;sys.path.insert(0,sys.argv[1]);sys.argv=sys.argv[2:];runpy.run_path(sys.argv[0],run_name="__main__")',
                       str(agents), str(agents / script), *args], env=env | more, capture_output=True, text=True, timeout=30)

    def slots():
        return json.loads(run('capacity.py').stdout)['slots']

    def until(check):
        for _ in range(200):
            if check():
                return
            time.sleep(.05)
        raise AssertionError('Timed out')

    # The number of agents is a setting.
    assert slots() == 4
    assert json.loads(run('capacity.py', '--agents', '3', '--during-heavy', '1').stdout) == dict(agents=3, heavy=1) and slots() == 3
    for wrong in (('--agents', '0'), ('--agents', '21'), ('--agents', '1', '--during-heavy', '2'), ('--during-heavy', '0')):
        assert run('capacity.py', *wrong).returncode, wrong
    assert slots() == 3
    assert run('capacity.py', '--agents', '4', '--during-heavy', '2').returncode == 0

    # A heavy work runs at low priority, gives back its result and lowers the number while it runs.
    done = run('heavy.py', '--', sys.executable, '-c', 'import os,sys;print(os.nice(0));sys.exit(3)')
    assert done.returncode == 3 and int(done.stdout) >= 10, done
    started = root / 'started'
    # The work also asks for a heavy work of its own, which belongs to it.
    inner = f'import subprocess,sys;print(subprocess.call([sys.executable,"-B",{str(agents / "heavy.py")!r},"--wait","1","--","true"]))'
    done = run('heavy.py', '--', sys.executable, '-c', inner)
    assert done.stdout.strip() == '0', done
    # The thread that asked for it may end first.
    threaded = (f'import subprocess,sys,threading;c=[];t=threading.Thread(target=lambda:c.append(subprocess.Popen([sys.executable,"-B",{str(agents / "heavy.py")!r},"--","sleep","1"])));'
                't.start();t.join();print(c[0].wait())')
    done = run('heavy.py', '--', sys.executable, '-c', threaded)
    assert done.stdout.strip() == '0', done
    slow = [sys.executable, '-c', f'import time;open({str(started)!r},"w").close();time.sleep(60)']
    first = sp.Popen([sys.executable, '-B', str(agents / 'heavy.py'), '--', *slow], env=env)
    try:
        until(started.exists)
        assert slots() == 2
        # Another one gives up with its reason, even when it carries the number of a work that it does not belong to.
        second = run('heavy.py', '--wait', '1', '--', 'true')
        assert second.returncode == 75 and 'another heavy work' in second.stderr
        for owner in ('1', str(first.pid), 'x'):
            assert run('heavy.py', '--wait', '1', '--', 'true', OS_HEAVY=owner).returncode == 75, owner
        # A killed launcher takes its work with it, and frees the host.
        work = int(sp.run(['pgrep', '-P', str(first.pid)], capture_output=True, text=True, check=True).stdout.split()[0])
        first.send_signal(signal.SIGKILL)
        first.wait()
        until(lambda: slots() == 4 and not Path('/proc', str(work)).exists())
    finally:
        first.kill()
        first.wait()
    # So does a heavy command that the work started itself.
    started.unlink()
    nested = root / 'nested'
    deep = [sys.executable, '-c', f'import os,time;open({str(nested)!r},"w").write(str(os.getpid()));time.sleep(60)']
    outer = f'import subprocess,sys;subprocess.call([sys.executable,"-B",{str(agents / "heavy.py")!r},"--"]+{deep!r})'
    parent = sp.Popen([sys.executable, '-B', str(agents / 'heavy.py'), '--', sys.executable, '-c', outer], env=env)
    until(lambda: nested.exists() and nested.read_text())
    parent.send_signal(signal.SIGKILL)
    parent.wait()
    until(lambda: not Path('/proc', nested.read_text()).exists())
    until(lambda: slots() == 4)
    started.touch()
    # Stopping the launcher stops its work.
    started.unlink()
    third = sp.Popen([sys.executable, '-B', str(agents / 'heavy.py'), '--', *slow], env=env)
    until(started.exists)
    third.terminate()
    assert third.wait(timeout=10) != 0
    until(lambda: slots() == 4)

    # What a finished work leaves behind keeps nothing.
    helper = f'import subprocess;p=subprocess.Popen(["sleep","30"],start_new_session=True,close_fds=False,stdout=-3,stderr=-3);open({str(root / "helper")!r},"w").write(str(p.pid))'
    assert run('heavy.py', '--', sys.executable, '-c', helper).returncode == 0
    assert slots() == 4 and run('heavy.py', '--wait', '1', '--', 'true').returncode == 0
    os.kill(int((root / 'helper').read_text()), signal.SIGKILL)

    # An agent whose admission is under way is counted before the work begins.
    dispatch = (waves / 'dispatch.lock').open('a')
    fcntl.flock(dispatch, fcntl.LOCK_EX)
    fourth = sp.Popen([sys.executable, '-B', str(agents / 'heavy.py'), '--wait', '2', '--', 'true'], env=env, stderr=sp.PIPE, text=True)
    until(lambda: any(line.split()[0] for line in open('/proc/locks') if str(fourth.pid) in line.split()))
    late = [(waves / f'{n}.mission').open('w') for n in (5, 6, 7)]
    for lock in late:
        fcntl.flock(lock, fcntl.LOCK_EX)
    dispatch.close()
    assert '3 agents at work' in fourth.communicate(timeout=20)[1] and fourth.returncode == 75
    for lock in late:
        lock.close()

    # Too many agents or a busy host: it waits, then gives up. Nothing is stopped.
    held = [(waves / f'{n}.mission').open('w') for n in (1, 2, 3)]
    for lock in held:
        fcntl.flock(lock, fcntl.LOCK_EX)
    done = run('heavy.py', '--wait', '1', '--', 'true')
    assert done.returncode == 75 and '3 agents at work, 2 allowed' in done.stderr, done.stderr
    held.pop().close()
    assert run('heavy.py', '--wait', '1', '--', 'true').returncode == 0
    for lock in held:
        lock.close()
    done = run('heavy.py', '--wait', '1', '--', 'true', OS_CALM_LOAD='0.000001')
    assert done.returncode == 75 and 'load of the host' in done.stderr or os.getloadavg()[0] == 0, done.stderr
print('PASS one heavy work at a time, fewer agents meanwhile, a bounded wait and no agent stopped')
