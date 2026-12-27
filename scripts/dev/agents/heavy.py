"""Run one heavy work alone on the shared host: full tests, builds, installs, walks of the whole project.

python3 -IB scripts/dev/agents/heavy.py [--wait SECONDS] -- COMMAND...
It runs at low priority, once the host is calm. Fewer agents may start meanwhile. No agent is ever stopped.
Exit 75 means that it gave up before it began, with the reason.
"""
import argparse
import fcntl
import os
import signal
import subprocess as sp
import sys
import time

import capacity

CALM = float(os.getenv('OS_CALM_LOAD') or os.cpu_count() or 1)


def obstacle():
    """What prevents a heavy work now. Its own lock already keeps new agents away."""
    running, allowed, load = len(capacity.report()['active']), capacity.limits()['heavy'], os.getloadavg()[0]
    if running > allowed:
        return f'{running} agents at work, {allowed} allowed'
    if load > CALM:
        return f'load of the host {load:.1f}, above {CALM:.0f}'
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--wait', type=int, default=900, help='Most seconds to wait for a calm host')
    parser.add_argument('command', nargs='+')
    args = parser.parse_args()
    low = ['ionice', '-c', '3', 'nice', '-n', '10', *args.command]
    path = capacity.STATE/'heavy.lock'
    if os.getenv('OS_HEAVY') and capacity.locked(path):
        os.execvp(low[0], low)  # Part of the heavy work that started it.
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
        while reason := obstacle():
            if time.monotonic() >= limit:
                print('Gave up:', reason, file=sys.stderr)
                return 75
            time.sleep(min(5, max(0.1, limit - time.monotonic())))
        # The work holds the lock itself, so that it stays alone even if this process is killed.
        os.set_inheritable(lock.fileno(), True)
        work = sp.Popen(low, env=dict(os.environ, OS_HEAVY='1'), pass_fds=(lock.fileno(),))
        for name in (signal.SIGTERM, signal.SIGINT):
            signal.signal(name, lambda number, _: work.send_signal(number))
        return work.wait()


if __name__ == '__main__':
    try:
        sys.exit(main())
    except ValueError as error:
        sys.exit(str(error))
