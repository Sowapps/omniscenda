"""Offline checks for private supervisor handoffs. No network or client access."""
import argparse
import fcntl
import json
import os
import re
import sys
import tempfile
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3] / 'local'
INDEX = 'docs/follow-up.md'
TRACKED = {INDEX, 'docs/state.md'}
FIXED = {'README.md'}
WORK = re.compile(r'docs/work-[a-z0-9-]+\.md')
EVIDENCE = re.compile(r'docs/evidence/[0-9]{4}-[0-9]{2}-[0-9]{2}-[a-z0-9-]+\.md')
LINK = re.compile(r'\[[^][]+\]\((evidence/[a-z0-9-]+\.md)#([a-z0-9-]+)\)')
HEADER = '| ID | State | Scope and next step | Record | Receipt |'
STATES = ('standing', 'open', 'proposed', 'active', 'paused', 'verified', 'withdrawn')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fingerprint(data):
    return {'bytes': len(data), 'sha256': sha256(data).hexdigest()}


def read(name):
    path = ROOT / name
    require(path.resolve() == path and path.is_file(), f'Unsafe or missing file {name}')
    return path.read_bytes()


def parse(data):
    lines = data.decode().splitlines()
    require(lines.count(HEADER) == 1, 'Missing or duplicate register')
    start = lines.index(HEADER)
    require(lines[start+1:start+2] == ['| --- | --- | --- | --- | --- |'], 'Malformed register')
    rows = {}
    for line in lines[start+2:]:
        if line == '## Procedure':
            break
        if not line:
            continue
        parts = [part.strip() for part in line.split('|')]
        require(len(parts) == 7 and not parts[0] and not parts[-1], 'Malformed register row')
        key, status, scope, source, proof = parts[1:-1]
        require(re.fullmatch(r'[A-Z]+-[0-9]+', key) and key not in rows, f'Invalid or duplicate ID {key}')
        require(status in STATES and scope and scope != '-', f'Invalid state or scope {key}')
        rows[key] = (status, scope, source, proof)
    else:
        raise ValueError('Missing recording procedure')
    require(rows and any(r[0] == 'standing' for r in rows.values()), 'No standing rules')
    return rows


def section(link, data):
    match = LINK.fullmatch(link)
    require(match, f'Invalid evidence reference {link}')
    name, anchor = match.groups()
    raw = data['docs/' + name].decode()
    parts = re.split(r'^## (.+)$', raw, flags=re.M)
    texts = [body.strip() for title, body in zip(parts[1::2], parts[2::2])
             if title.lower().replace(' ', '-') == anchor]
    require(len(texts) == 1 and texts[0], f'Missing, duplicate or empty section {link}')
    return texts[0]


def validate(rows, data):
    for key, (state, scope, source, proof) in rows.items():
        record = section(source, data)
        if state in ('active', 'paused', 'verified', 'withdrawn'):
            require(re.findall(r'^Plan ([A-Z]+-[0-9]+)$', record, re.M) == [key],
                    f'{key} plan reference mismatch')
            proposal = '\nAstra, full proposal\n'
            decision = r'\nOperator, (?:immediately following that plan|answer to that plan)\n'
            require(record.count(proposal) == 1, f'{key} missing full proposal')
            parts = re.split(decision, record.split(proposal)[1])
            require(len(parts) == 2, f'{key} missing answer context')
            answer, sep, interpretation = parts[1].partition("\nAstra's interpretation.")
            require(sep and interpretation.strip() and
                    all(re.search(r'^> \S', text, re.M) for text in (parts[0], answer)),
                    f'{key} incomplete proposal, answer or interpretation')
        if state in ('verified', 'withdrawn'):
            receipt = section(proof, data)
            require(re.findall(r'^Plan ([A-Z]+-[0-9]+)$', receipt, re.M) == [key],
                    f'{key} receipt reference mismatch')
            require(receipt != record and all(re.search('^' + label + r' \S', receipt, re.M)
                    for label in ('Scope', 'Checks', 'Result', 'Limits')), f'{key} incomplete receipt')
        else:
            require(proof == '-', f'{key} unexpected closure receipt')
    for name in ('docs/state.md', 'README.md'):
        require(b'follow-up.md' in data[name], f'Missing handoff link in {name}')
    require(b'../scripts/dev/agents/initial.md' in data['README.md'], 'Missing tracked launch reference')
    require(not os.path.lexists(ROOT / 'launch/initial.md'), 'Duplicate private launch prompt')


def archive_path(digest):
    require(re.fullmatch('[a-f0-9]{64}', digest), 'Invalid register digest')
    return 'state/continuity/' + digest + '.md'


def publish(path, data):
    require(path.resolve() == path, 'Unsafe destination')
    # An interrupted stage must never leave an unrecognized file in docs/evidence.
    stage = ROOT / "state/continuity"
    require(stage.resolve() == stage, "Unsafe staging directory")
    stage.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(stage.stat().st_dev == path.parent.stat().st_dev, "Atomic replacement needs one filesystem")
    with tempfile.NamedTemporaryFile(dir=stage, prefix=".stage-", delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def record(manifest, data, changes, names, original):
    require(set(names) <= TRACKED | {n for n in data if EVIDENCE.fullmatch(n) or WORK.fullmatch(n)},
            'Only explicit tracking paths can be recorded')
    require(changes <= set(names), 'Review and name every changed path ' + str(sorted(changes)))
    for name in changes:
        if name in manifest and EVIDENCE.fullmatch(name):
            old = manifest[name]
            require(fingerprint(data[name][:old['bytes']]) == old, f'Preserve earlier evidence {name}')
    previous = manifest[INDEX]['sha256']
    current = fingerprint(data[INDEX])['sha256']
    if previous != current:
        old = read(archive_path(previous))
        require(fingerprint(old) == manifest[INDEX], 'Previous register damaged')
        new_rows = parse(data[INDEX])
        for key, row in parse(old).items():
            require(key in new_rows, f'Lost register row {key}')
            if row[0] in ('verified', 'withdrawn'):
                require(row == new_rows[key], f'Preserve verified receipt {key}')
            if row[0] == 'standing':
                require(new_rows[key][0] == 'standing' and row[2] == new_rows[key][2],
                        f'Preserve rule and original source {key}')
            if row[0] in ('active', 'paused'):
                require(new_rows[key][0] in ('active', 'paused', 'verified', 'withdrawn') and row[2] == new_rows[key][2],
                        f'Unresolved plan {key}')
    target = ROOT / archive_path(current)
    if target.exists():
        require(read(archive_path(current)) == data[INDEX], 'Register archive damaged')
    else:
        require(target.parent.resolve() == target.parent, 'Unsafe archive path')
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        publish(target, data[INDEX])
    if changes:
        require(read('MANIFEST.json') == original and all(read(n) == d for n, d in data.items()),
                'Concurrent edit detected')
        manifest.update({n: fingerprint(data[n]) for n in changes})
        publish(ROOT / 'MANIFEST.json', (json.dumps(manifest, indent=2, sort_keys=True) + '\n').encode())


def pending():
    file = ROOT / 'state/continuity/note.pending'
    require(file.resolve() == file, 'Unsafe pending note')
    return file


def check(mode, names):
    raw = read('MANIFEST.json')
    manifest = json.loads(raw)
    folder = ROOT / 'docs/evidence'
    require(folder.resolve() == folder and folder.is_dir(), 'Missing evidence folder')
    paths = TRACKED | FIXED | {n for n in manifest if n.startswith('docs/evidence/') or WORK.fullmatch(n)}
    paths.update('docs/' + p.name for p in (ROOT / 'docs').glob('work-*.md'))
    paths.update('docs/evidence/' + p.name for p in folder.iterdir())
    require(all(EVIDENCE.fullmatch(n) or WORK.fullmatch(n) for n in paths - TRACKED - FIXED), 'Unexpected evidence filename')
    data = {n: read(n) for n in sorted(paths)}
    rows = parse(data[INDEX])
    validate(rows, data)
    changes = {n for n in paths if fingerprint(data[n]) != manifest.get(n)}
    if mode == 'record':
        require(set(names) <= paths, 'Unknown tracking file')
        record(manifest, data, changes, names, raw)
    else:
        require(not names, 'Unexpected arguments')
        require(not changes, 'Unrecorded changes ' + str(sorted(changes)))
    live = [k for k, row in rows.items() if row[0] == 'active']
    print(mode, '·', len(rows), 'entries · active plans:', ', '.join(live) or 'none')
    for key, (state, scope, source, proof) in rows.items():
        if state in ('active', 'paused', 'open', 'proposed'):
            print(key, state, scope, source)
    print('Check exact authority, missing context, actual work and operator corrections manually.')
    require(mode != 'close' or not (live or any(r[0] == 'paused' for r in rows.values())),
            'Active or paused work remains')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['handoff', 'topic', 'close', 'record'])
    parser.add_argument('paths', nargs='*')
    args = parser.parse_args()
    require(ROOT.resolve() == ROOT, 'Unsafe private root')
    fd = os.open(ROOT, os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX if args.mode == 'record' else fcntl.LOCK_SH)
        require(not pending().exists(), 'Interrupted note. Reapply the same note before changing the register.')
        check(args.mode, args.paths)
    finally:
        os.close(fd)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError) as exc:
        sys.exit(f'Continuity check failed: {exc}')
