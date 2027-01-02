"""Build the FORGE slug report on change. Never publishes the private input."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time
from contextlib import contextmanager

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HOME = ROOT / 'app/var/forge-os/instance'
BOOKS = ROOT / 'app/var/knowledge'
DATA = ROOT / 'local/state/slug-coverage'
OUTPUT = ROOT / 'share/slugs.html'


def private(path, data):
    with tempfile.NamedTemporaryFile(dir=DATA, delete=False) as handle:
        handle.write(data)
    os.replace(handle.name, path)


def inspect(evidence=False):
    args = ['php', '-d', 'memory_limit=512M', str(HERE / 'snapshot.php')]
    if evidence:
        args.append('--evidence')
    return sp.check_output(args, timeout=180, cwd=ROOT, env=dict(
        PATH=os.defpath, OS_PRIVATE_HOME=str(HOME), OS_KNOWLEDGE_HOME=str(BOOKS)))


def signature():
    # Ignore unrelated queue writes to the shared database. Ask OS only for the public decisions.
    decisions = sp.check_output([sys.executable, '-IB', str(ROOT/'app/bin/v1_public.py'), str(HOME)],
                                cwd=ROOT/'app', timeout=60, env={'PATH': os.defpath})
    h = hashlib.sha256(decisions)
    for path in (BOOKS/'current', HOME/'data/state.json', DATA/'reviewed.json', DATA/'examined.json'):
        stat = path.stat() if path.exists() else None
        h.update(str((stat.st_ino, stat.st_mtime_ns, stat.st_size) if stat else None).encode())
    for path in sorted((ROOT/'app/src/PrivateV1').glob('*')):
        if path.suffix not in ('.php', '.json'):
            continue
        h.update(str(path.stat().st_mtime_ns).encode())
    return h.hexdigest()


@contextmanager
def lock(name):
    with (DATA/name).open('a') as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def watch(until):
    with lock('watch.lock'):
        last = None
        while time.time() < until:
            try:
                current = signature()
                if current != last or not OUTPUT.exists() or time.time()-OUTPUT.stat().st_mtime >= 360:
                    result = sp.run([sys.executable, '-B', str(ROOT/'scripts/dev/agents/heavy.py'),
                                     '--wait', '45', '--', sys.executable, '-IB', str(Path(__file__).resolve()),
                                     'refresh'], cwd=ROOT, timeout=360)
                    if result.returncode == 0:
                        last = current
            except (OSError, sp.SubprocessError) as error:
                print(type(error).__name__, file=sys.stderr, flush=True)
            time.sleep(45)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['evidence', 'init', 'refresh', 'watch'])
    parser.add_argument('--until', type=int)
    args = parser.parse_args()
    os.umask(0o077)
    DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    if args.action == 'watch':
        if not args.until or args.until <= time.time():
            parser.error('Supply a future Unix timestamp with --until')
        return watch(args.until)
    with lock('build.lock'):
        build(args.action)


def build(action):
    if action == 'evidence':
        result = inspect(True)
        print(len(json.loads(result)), 'bilingual subjects')
        private(DATA / 'evidence.json', result)
        return
    before = signature()
    snapshot = json.loads(inspect())
    review = DATA / 'reviewed.json'
    receipts = json.loads(review.read_bytes()) if review.exists() else {}
    examination = DATA / 'examined.json'
    examined = json.loads(examination.read_bytes()) if examination.exists() else {}
    history = DATA / 'review-history.json'
    seen = set(json.loads(history.read_bytes())) if history.exists() else set()
    for row in snapshot['rows']:
        row['verified'] = row['reason'] == 'clear' and receipts.get(row['id']) == row['seal']
        row['examined'] = examined.get(row['id']) == row['seal']
        if examination.exists():
            row['verified'] = row['verified'] and row['examined']
        if row['verified']:
            seen.add(row['id'])
        row['previouslyVerified'] = row['id'] in seen
    if before != signature():
        raise SystemExit('Inputs changed, repeat observation')
    private(history, json.dumps(sorted(seen)).encode())
    private(DATA / 'current.json', json.dumps(snapshot, ensure_ascii=False).encode())
    sp.run([sys.executable, '-IB', str(HERE / 'coverage.py'), str(DATA / 'current.json'),
            str(DATA / 'baseline.json'), str(OUTPUT), *(['--init'] if action == 'init' else [])], check=True)


if __name__ == '__main__':
    main()
