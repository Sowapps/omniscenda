"""Run one heavy work alone on the shared host: full tests, builds, installs, walks of the whole project.

python3 -IB scripts/dev/agents/heavy.py [--wait SECONDS] -- COMMAND...
It runs at low priority, once the host is calm. Fewer agents may start meanwhile. No agent is ever stopped.
Exit 75 means that it gave up before it began, with the reason.
"""
import argparse
import ctypes
import fcntl
import os
import signal
import subprocess as sp
import sys
import time

import capacity
from succession import lineage

CALM = float(os.getenv('OS_CALM_LOAD') or os.cpu_count() or 1)


def obstacle():
    """What prevents a heavy work now. Its own lock already keeps new agents away."""
    # An agent admitted just before this lock was taken finishes its admission first, so that it is counted.
    with capacity.dispatch_lock():
        running = len(capacity.report()['active'])
    allowed, load = capacity.limits()['heavy'], os.getloadavg()[0]
    if running > allowed:
        return f'{running} agents at work, {allowed} allowed'
    if load > CALM:
        return f'load of the host {load:.1f}, above {CALM:.0f}'
    return None


def inside():
    """Whether this command was started by the heavy work that runs, and not by something that it left behind."""
    owner = os.getenv('OS_HEAVY', '')
    return owner.isdigit() and int(owner) in lineage(os.getpid()) and capacity.locked(capacity.STATE/'heavy.lock')


def die_with_parent():
    """Without its launcher a work would go on without its lock (PR_SET_PDEATHSIG)."""
    ctypes.CDLL(None).prctl(1, signal.SIGKILL, 0, 0, 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--wait', type=int, default=900, help='Most seconds to wait for a calm host')
    parser.add_argument('command', nargs='+')
    args = parser.parse_args()
    low = ['ionice', '-c', '3', 'nice', '-n', '10', *args.command]
    path = capacity.STATE/'heavy.lock'
    if inside():
        # Part of the heavy work that started it, and ends with it, whatever thread asked for it.
        part = sp.Popen(low, preexec_fn=die_with_parent)
        while part.poll() is None:
            if not inside():
                part.kill()
            time.sleep(.2)
        return part.returncode
    capacity.private_state()
    limit = time.monotonic() + args.wait
    with path.open('a') as lock:
        reason = None
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                reason = 'another heavy work is running'
            if time.monotonic() >= limit:
                print('Gave up:', reason, file=sys.stderr)
                return 75
            time.sleep(1)
        time.sleep(1)  # What belonged to a work that was just killed looks for its owner five times a second, and ends first.
        while reason := obstacle():
            if time.monotonic() >= limit:
                print('Gave up:', reason, file=sys.stderr)
                return 75
            time.sleep(min(5, max(0.1, limit - time.monotonic())))
        # This process alone holds the lock, so that nothing left behind by the work keeps it. The number of the work names what belongs to it.
        work = sp.Popen(['sh', '-c', 'export OS_HEAVY=$$; exec "$@"', 'sh', *low], preexec_fn=die_with_parent)
        for name in (signal.SIGTERM, signal.SIGINT):
            signal.signal(name, lambda number, _: work.send_signal(number))
        return work.wait()


if __name__ == '__main__':
    try:
        sys.exit(main())
    except ValueError as error:
        sys.exit(str(error))
