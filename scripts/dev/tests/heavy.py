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
    for wrong in (('--agents', '0'), ('--agents', '21'), ('--agents', '1', '--during-heavy', '2')):
        assert run('capacity.py', *wrong).returncode or slots() == 3, wrong
    assert slots() == 3
    assert run('capacity.py', '--agents', '4', '--during-heavy', '2').returncode == 0

    # A heavy work runs at low priority, gives back its result and lowers the number while it runs.
    done = run('heavy.py', '--', sys.executable, '-c', 'import os,sys;print(os.nice(0));sys.exit(3)')
    assert done.returncode == 3 and int(done.stdout) >= 10, done
    started = root / 'started'
    slow = [sys.executable, '-c', f'import time;open({str(started)!r},"w").close();time.sleep(60)']
    first = sp.Popen([sys.executable, '-B', str(agents / 'heavy.py'), '--', *slow], env=env)
    try:
        until(started.exists)
        assert slots() == 2
        # Another one gives up with its reason, and one that belongs to the first runs.
        second = run('heavy.py', '--wait', '1', '--', 'true')
        assert second.returncode == 75 and 'another heavy work' in second.stderr
        assert run('heavy.py', '--wait', '1', '--', 'true', OS_HEAVY='1').returncode == 0
        # A killed launcher leaves its work alone on the host.
        work = int(sp.run(['pgrep', '-P', str(first.pid)], capture_output=True, text=True, check=True).stdout.split()[0])
        first.send_signal(signal.SIGKILL)
        first.wait()
        assert slots() == 2
        os.kill(work, signal.SIGKILL)
        until(lambda: slots() == 4)
    finally:
        first.kill()
        first.wait()
    # Stopping the launcher stops its work.
    started.unlink()
    third = sp.Popen([sys.executable, '-B', str(agents / 'heavy.py'), '--', *slow], env=env)
    until(started.exists)
    third.terminate()
    assert third.wait(timeout=10) != 0
    until(lambda: slots() == 4)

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
