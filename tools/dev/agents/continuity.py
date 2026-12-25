"""Offline inspection of the public recovery path. No access to private files."""
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[3]


def require(test, message):
    if not test:
        raise ValueError(message)


def check(root):
    root = root.resolve()
    index = root / 'notes/README.md'
    checkpoint, = re.findall(r'\[current checkpoint\]\((handover/[0-9-]+\.md)\)', index.read_text())
    snapshot = index.parent / checkpoint
    require(snapshot == max((root/'notes/handover').glob('????-??-??.md')), 'Stale checkpoint index')
    for entry in ['AGENTS.md', 'CLAUDE.md', 'tools/dev/agents/initial.md', 'docs/governance/README.md']:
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
    count, = re.findall(r'^(\d+) current records at this baseline\.', text, re.M)
    records = list((root/'knowledges').glob('*/*/*/*/*/record.json'))
    require(len(records) == int(count), 'Inventory changed. Reconcile the checkpoint')
    entries = re.findall(r'\]\(([^)]+/record.json)\) \| (\d+) \|', text)
    require(entries and len(entries) == text.count('/record.json)'), 'Missing revision evidence')
    for link, rev in entries:
        path = (snapshot.parent/link).resolve()
        require(path in records and json.loads(path.read_bytes())['revision'] == int(rev),
                'Stale article revision in checkpoint')
    print(f'PASS public recovery · {len(paths)} notes · {count} records · {len(entries)} pinned editions')


if __name__ == '__main__':
    try:
        check(ROOT)
    except (ValueError, KeyError, OSError, IndexError) as error:
        sys.exit(str(error))
