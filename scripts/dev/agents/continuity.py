"""Offline inspection of the public recovery path. No access to private files."""
import json
from pathlib import Path
import re
import subprocess as sp
import sys
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[3]


def require(test, message):
    if not test:
        raise ValueError(message)


def inventory(text, folder, records):
    """The checkpoint is a floor. Later deliveries add articles and revisions without editing it."""
    count, = re.findall(r'^(\d+) current records at this baseline\.', text, re.M)
    require(len(records) >= int(count), 'Records missing since the checkpoint')
    entries = re.findall(r'\]\(([^)]+/record.json)\) \| (\d+) \|', text)
    require(entries and len(entries) == text.count('/record.json)'), 'Missing revision evidence')
    for link, rev in entries:
        path = (folder/link).resolve()
        require(path in records and json.loads(path.read_bytes())['revision'] >= int(rev),
                'Article older than in the checkpoint')
    return len(entries)


def preserved(root):
    """Compare with the delivered catalogue this branch starts from. Nothing published may vanish or go back."""
    git = lambda *args: sp.run(['git', '-C', str(root), *args], capture_output=True, text=True)
    base = git('merge-base', 'HEAD', 'origin/main')
    if base.returncode:
        return False  # A copy without the delivery history keeps the checkpoint floor alone.
    base = base.stdout.strip()
    changes = git('diff', '--no-renames', '--name-status', '--diff-filter=DMT', base, '--', 'knowledges')
    require(not changes.returncode, 'Catalogue comparison unavailable')
    for row in changes.stdout.splitlines():
        status, path = row.split('\t', 1)
        if re.fullmatch(r'knowledges/(?:[0-9a-f]{2}/){4}article-[0-9a-f]{24}/record\.json', path):
            require(status != 'D' and (root/path).is_file(), 'Published record removed')
            before = json.loads(git('show', f'{base}:{path}').stdout)['revision']
            require(json.loads((root/path).read_bytes())['revision'] >= before, 'Published record moved back')
    return True


def check(root):
    root = root.resolve()
    index = root / 'notes/README.md'
    checkpoint, = re.findall(r'\[current checkpoint\]\((handover/[A-Z0-9-]+\.md)\)', index.read_text())
    snapshot = index.parent / checkpoint
    require(snapshot.is_file(), 'Stale checkpoint index')
    for entry in ['AGENTS.md', 'CLAUDE.md', 'scripts/dev/agents/initial.md', 'docs/governance/README.md']:
        require('notes/README.md' in (root/entry).read_text(), 'Missing continuity entry in '+entry)
    paths = {index, snapshot, *(root/'notes'/name for name in ('decisions.md','operations.md','backlog.md'))}
    reachable = {index}
    for path in paths:
        require(path.resolve() == path and path.is_file(), 'Missing or indirect note')
        body = path.read_text()
        require(not re.search(r'(?i)\b[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}\b|/(?:home|srv|tmp)/|PRIVATE KEY-----', body),
                'Review private-looking material in '+path.name)
        for link in re.findall(r'\]\(([^)#\s]+)',body):
            if link.startswith('https://'):
                continue
            target = (path.parent / unquote(link)).resolve()
            require(target.is_relative_to(root) and target.relative_to(root).parts[0] not in ('local','.git')
                    and target.is_file(), 'Invalid public link in '+path.name)
            if path == index:
                reachable.add(target)
    require(paths <= reachable, 'Missing recovery path in notes index')
    text = snapshot.read_text()
    for heading in ['Delivered', 'Paused', 'Environments and unknowns', 'Next action']:
        require('\n## '+heading+'\n' in text, 'Missing checkpoint section '+heading)
    records = list((root/'knowledges').glob('*/*/*/*/*/record.json'))
    pinned = inventory(text, snapshot.parent, records)
    compared = preserved(root)
    print(f'PASS public recovery · {len(paths)} notes · {len(records)} records · {pinned} pinned editions · '
          + ('delivered catalogue preserved' if compared else 'no delivery history to compare'))


if __name__ == '__main__':
    try:
        check(ROOT)
    except (ValueError, KeyError, OSError, IndexError) as error:
        sys.exit(str(error))
