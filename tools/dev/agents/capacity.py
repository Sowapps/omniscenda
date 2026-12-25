"""Report Linux memory, PID budget, ephemeral TCP usage and active mission locks."""
import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import sys

STATE = Path(__file__).resolve().parents[3]/'local/state'/'waves'
SLOTS = int(os.getenv('OS_AGENT_SLOTS','4'))
RESERVE = int(os.getenv('OS_RESERVE_MIB','2048'))


def occupied(path):
    return locked(path) or locked(path.with_suffix('.worker'))


def locked(path):
    if not path.exists():
        return False
    with path.open('r') as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_SH | fcntl.LOCK_NB)
            return False
        except BlockingIOError:
            return True


def available(kind):
    group = Path('/sys/fs/cgroup')
    for row in Path('/proc/self/cgroup').read_text().splitlines():
        if row.startswith('0::'):
            child = row[3:].lstrip('/')
            if '..' not in Path(child).parts and (group/child).is_dir():
                group = group/child
    values = []
    while group.is_relative_to('/sys/fs/cgroup'):
        limit = group/(kind+'.max')
        current = group/(kind+'.current')
        if limit.exists() and current.exists() and (value := limit.read_text().strip()) != 'max':
            values.append(int(value)-int(current.read_text()))
        group = group.parent
    return min(values, default=None)


def report():
    memory = int(next(row.split()[1] for row in Path('/proc/meminfo').read_text().splitlines()
                      if row.startswith('MemAvailable:'))) // 1024
    budget = available('memory')
    low, high = map(int, Path('/proc/sys/net/ipv4/ip_local_port_range').read_text().split())
    ports = set()
    for path in [Path('/proc/net/tcp'),Path('/proc/net/tcp6')]:
        if path.exists():
            for row in path.read_text().splitlines()[1:]:
                port = int(row.split()[1].split(':')[-1], 16)
                if low <= port <= high:
                    ports.add(port)
    return dict(available_mib=memory if budget is None else min(memory,budget//1048576),
                free_pids=available('pids'),tcp_ports=len(ports),tcp_range=high-low+1,
                active=sorted(p.stem for p in STATE.glob('*.mission') if occupied(p)), slots=SLOTS)


def check(values):
    if SLOTS < 1 or RESERVE < 0:
        raise ValueError('Invalid host limits.')
    if values['available_mib'] < RESERVE or (values['free_pids'] is not None and values['free_pids'] < 32):
        raise ValueError('Insufficient memory or process headroom.')
    if values['tcp_ports'] * 10 >= values['tcp_range'] * 9:
        raise ValueError('High TCP occupancy.')
    if len(values['active']) >= SLOTS:
        raise ValueError('Mission slots in use.')


def private_state():
    STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    if STATE.resolve()!=STATE or STATE.stat().st_uid!=os.getuid() or STATE.stat().st_mode & 0o077:
        raise ValueError('Private mission state required.')


@contextmanager
def dispatch_lock():
    private_state()
    with (STATE/'dispatch.lock').open('a') as registry:
        fcntl.flock(registry,fcntl.LOCK_EX)
        yield


@contextmanager
def reserve(issue):
    private_state()
    with (STATE/f'{issue}.mission').open('a') as mission:
        with dispatch_lock():
            folder = STATE.parents[1]/'supervisor'
            if any(os.path.lexists(folder/name) for name in ('thread','holder','claude-lead.json')):
                import succession
                succession.caller(folder, succession.holder(folder), native=False)
            check(report())
            if locked(STATE/f'{issue}.worker'):
                raise ValueError('Mission worker is still running.')
            try:
                fcntl.flock(mission,fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError('Mission is already running.') from None
        yield mission.fileno()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--drained',action='store_true')
    args = parser.parse_args()
    result = report()
    print(json.dumps(result))
    if args.drained:
        sys.exit(2 if result['active'] else 0)
    try:
        check(result)
    except ValueError as error:
        sys.exit(str(error))
