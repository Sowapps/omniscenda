"""Report the resources of the host and the agents at work. Set how many agents may run, and how many during a heavy work of the supervisor."""
import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import sys
import tempfile

STATE = Path(__file__).resolve().parents[3]/'local/state'/'waves'
USUAL = dict(agents=4, heavy=2)
RESERVE = int(os.getenv('OS_RESERVE_MIB','2048'))


def limits():
    path = STATE/'limits.json'
    values = USUAL | (json.loads(path.read_text()) if path.is_file() and not path.is_symlink() else {})
    if set(values) != set(USUAL) or not all(type(v) is int and 1 <= v <= 20 for v in values.values()) or values['heavy'] > values['agents']:
        raise ValueError('Invalid number of agents. Set it again with --agents and --during-heavy.')
    return values


def slots():
    """How many agents may run now. A heavy work of the supervisor lowers it by itself while it runs."""
    forced = os.getenv('OS_AGENT_SLOTS')
    values = limits()
    usual = int(forced) if forced else values['agents']
    return min(usual, values['heavy']) if locked(STATE/'heavy.lock') else usual


def change(agents, heavy):
    with dispatch_lock():
        path = STATE/'limits.json'
        try:
            values = limits()
        except ValueError:
            values = dict(USUAL)
        values['agents'] = values['agents'] if agents is None else agents
        values['heavy'] = min(values['heavy'], values['agents']) if heavy is None else heavy
        if not 1 <= values['heavy'] <= values['agents'] <= 20:
            raise ValueError('Give 1 to 20 agents, and no more during a heavy work than usually.')
        with tempfile.NamedTemporaryFile('w', dir=STATE, delete=False) as out:
            json.dump(values, out)
        os.replace(out.name, path)
    return values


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
                active=sorted(p.stem for p in STATE.glob('*.mission') if occupied(p)), slots=slots())


def check(values):
    if values['slots'] < 1 or RESERVE < 0:
        raise ValueError('Invalid host limits.')
    if values['available_mib'] < RESERVE or (values['free_pids'] is not None and values['free_pids'] < 32):
        raise ValueError('Insufficient memory or process headroom.')
    if values['tcp_ports'] * 10 >= values['tcp_range'] * 9:
        raise ValueError('High TCP occupancy.')
    if len(values['active']) >= values['slots']:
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
    parser.add_argument('--agents', type=int, help='Set how many agents may run at the same time')
    parser.add_argument('--during-heavy', type=int, help='Set how many may run during a heavy work')
    args = parser.parse_args()
    try:
        if args.agents is not None or args.during_heavy is not None:
            print(json.dumps(change(args.agents, args.during_heavy)))
            sys.exit(0)
        result = report()
    except ValueError as error:
        sys.exit(str(error))
    print(json.dumps(result))
    if args.drained:
        sys.exit(2 if result['active'] else 0)
    try:
        check(result)
    except ValueError as error:
        sys.exit(str(error))
