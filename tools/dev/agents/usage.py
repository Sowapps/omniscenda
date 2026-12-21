"""Summarize local mission history receipts."""
import argparse
from collections import Counter
from contextlib import contextmanager, ExitStack
import json
import os
from pathlib import Path
import re
import stat
import sys


STATE = Path(__file__).absolute().parents[3] / 'local/state/waves'
ITEM = re.compile(r'[A-Za-z0-9_-]{1,64}')
ISSUE = re.compile(r'[1-9][0-9]*')
MISSION = re.compile(r'[A-Z][A-Z0-9-]{0,47}')
FINGERPRINT = re.compile(r'[a-f0-9]{64}')
TERMINAL = ('exited', 'failed', 'interrupted')
COVERAGE = ('complete', 'partial', 'unavailable')
TOKENS = ('input_tokens', 'cached_input_tokens', 'output_tokens',
          'reasoning_output_tokens', 'total_tokens')
EVENTS = ('compaction_events', 'context_reset_events')
MEASUREMENTS = (*TOKENS, *EVENTS, 'elapsed_ms', 'report_bytes', 'brief_bytes')
MAX_LINE = 64 * 1024
DIRECTORY = os.O_DIRECTORY | os.O_NOFOLLOW


class HistoryError(ValueError):
    """A safe diagnostic about a history or its location."""


@contextmanager
def directory(path, parent=None):
    fd = os.open(path, DIRECTORY, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def invalid_constant(_value):
    raise ValueError


def number(value):
    if value is not None and (type(value) is not int or not 0 <= value < 2**53):
        raise ValueError
    return value


def account(samples):
    if samples is None:
        return None
    if not isinstance(samples, dict):
        raise ValueError
    checks = number(samples.get('checkpoints'))
    available = number(samples.get('available'))
    if None in (checks, available) or available > checks:
        raise ValueError
    result = dict(checkpoints=checks, available=available)
    for phase in ('before', 'after'):
        windows = samples.get(phase)
        result[phase] = None
        if windows is None:
            continue
        if not isinstance(windows, list):
            raise ValueError
        result[phase] = []
        for window in windows:
            if not isinstance(window, dict):
                raise ValueError
            minutes, used = number(window.get('minutes')), window.get('used_percent')
            if not minutes or type(used) not in (int, float) or not 0 <= used <= 100:
                raise ValueError
            result[phase].append(dict(minutes=minutes, used_percent=used, renewal=number(window.get('renewal'))))
    return result


def decode(raw, issue):
    row = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object,
                     parse_constant=invalid_constant)
    if (not isinstance(row, dict) or type(row.get('issue')) is not int
            or row['issue'] != issue or not isinstance(row.get('mission'), str)
            or not MISSION.fullmatch(row['mission'])
            or row.get('state') not in ('running', *TERMINAL)):
        raise ValueError
    fingerprint = row.get('fingerprint')
    if 'fingerprint' in row and (not isinstance(fingerprint, str)
                                 or not FINGERPRINT.fullmatch(fingerprint)):
        raise ValueError

    metrics = dict(items=None, elapsed_ms=None, report_bytes=None, usage=None)
    if 'items' in row:
        items = row['items']
        if (not isinstance(items, list) or len(items) > 32
                or any(not isinstance(item, str) or not ITEM.fullmatch(item) for item in items)):
            raise ValueError
        metrics['items'] = sorted(set(items))
    if row['state'] in TERMINAL:
        metrics['account'] = account(row.get('account'))
        for field in ('elapsed_ms', 'report_bytes', 'brief_bytes'):
            metrics[field] = number(row.get(field))
        if 'usage' in row:
            usage = row['usage']
            if not isinstance(usage, dict) or usage.get('coverage') not in COVERAGE:
                raise ValueError
            metrics['usage'] = {field: number(usage.get(field))
                                for field in (*TOKENS, *EVENTS, 'context_window_tokens', 'observed_compactions')}
            metrics['usage']['coverage'] = usage['coverage']
            if usage['coverage'] == 'complete':
                incoming, cached, outgoing, reasoning, total = (metrics['usage'][k] for k in TOKENS)
                if (row['state'] == 'interrupted' or None in (incoming, cached, outgoing, reasoning, total)
                        or incoming + outgoing != total or cached > incoming or reasoning > outgoing):
                    raise ValueError
    return (row['mission'], fingerprint), row['state'], metrics


def receipts(folder, issue):
    try:
        fd = os.open('history.jsonl', os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
    except FileNotFoundError:
        return
    with ExitStack() as stack:
        stack.callback(os.close, fd)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise HistoryError(f'Issue {issue}: history is not a regular file')
        stream = stack.enter_context(open(fd, 'rb', closefd=False))
        remaining = info.st_size
        line = 0
        while remaining:
            line += 1
            raw = stream.readline(min(MAX_LINE + 1, remaining))
            if not raw or len(raw) > MAX_LINE:
                raise HistoryError(f'Issue {issue}, line {line}: invalid history record')
            remaining -= len(raw)
            try:
                yield decode(raw, issue)
            except (ValueError, RecursionError):
                raise HistoryError(f'Issue {issue}, line {line}: invalid history record') from None


def attempts(folder, issue):
    result = []
    counts = Counter()
    pending = None
    orphans = 0
    for identity, state, metrics in receipts(folder, issue):
        mission, _ = identity
        if state == 'running':
            counts[mission] += 1
            pending = dict(issue=issue, mission=mission, attempt=counts[mission],
                           state='running', items=metrics['items'], elapsed_ms=None,
                           report_bytes=None, brief_bytes=None, account=None, usage=None, attribution='unattributed')
            if metrics['items']:
                pending['attribution'] = 'single' if len(metrics['items']) == 1 else 'shared'
            result.append(pending)
            pending_identity = identity
            continue
        if pending is None or identity != pending_identity:
            orphans += 1
        else:
            if pending['items'] is not None and pending['items'] != metrics['items']:
                raise HistoryError(f'Issue {issue}: inconsistent item attribution')
            pending.update(metrics, state=state)
            items = metrics['items']
            if items:
                pending['attribution'] = 'single' if len(items) == 1 else 'shared'
        pending = None
    return result, orphans


def totals(rows):
    coverage = dict.fromkeys(COVERAGE, 0)
    sums = {}
    samples = dict.fromkeys(MEASUREMENTS, 0)
    unmeasured = 0
    without_complete_total = 0
    retries = 0
    for row in rows:
        retries += row['attempt'] > 1
        usage = row['usage'] or {}
        level = usage.get('coverage', 'unavailable')
        coverage[level] += 1
        unmeasured += level == 'unavailable' or all(usage.get(field) is None for field in TOKENS)
        without_complete_total += level != 'complete' or usage.get('total_tokens') is None
        values = {field: usage.get(field) for field in EVENTS}
        if level == 'complete':
            values.update((field, usage.get(field)) for field in TOKENS)
        values.update(brief_bytes=row['brief_bytes'], elapsed_ms=row['elapsed_ms'], report_bytes=row['report_bytes'])
        for field, value in values.items():
            if value is not None:
                sums[field] = sums.get(field, 0) + value
                samples[field] += 1
    return dict(attempts=len(rows), retries=retries, coverage=coverage,
                unmeasured_attempts=unmeasured,
                attempts_without_complete_total=without_complete_total,
                sums={field: sums.get(field) for field in MEASUREMENTS},
                samples=samples)


def summarize(state, issue=None, item=None):
    rows = []
    orphans = 0
    with ExitStack() as stack:
        waves = stack.enter_context(directory(state.anchor))
        for component in state.parts[1:]:
            try:
                waves = stack.enter_context(directory(component, waves))
            except FileNotFoundError:
                waves = None
                break
        if waves is not None:
            names = [str(issue)] if issue is not None else sorted(
                (name for name in os.listdir(waves) if ISSUE.fullmatch(name)), key=int)
            for name in names:
                try:
                    with directory(name, waves) as folder:
                        history, ignored = attempts(folder, int(name))
                except FileNotFoundError:
                    continue
                except OSError:
                    raise HistoryError(f'Issue {name}: cannot read mission history safely') from None
                orphans += ignored
                rows.extend(row for row in history if item is None or item in (row['items'] or ()))

    groups = {label: [] for label in ('single', 'shared', 'unattributed')}
    singles = {}
    missions = {}
    for row in rows:
        groups[row['attribution']].append(row)
        if row['attribution'] == 'single':
            singles.setdefault(row['items'][0], []).append(row)
        missions.setdefault((row['issue'], row['mission']), []).append(row)
    return dict(attempts=rows, totals=totals(rows),
                by_attribution={label: totals(group) for label, group in groups.items()},
                by_item={key: totals(singles[key]) for key in sorted(singles)},
                by_mission=[dict(issue=key[0], mission=key[1], totals=totals(group))
                            for key, group in missions.items()],
                orphan_terminal_records=orphans)


def main(argv=None, *, state=STATE):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--item', metavar='ID')
    parser.add_argument('--issue', metavar='NUM')
    args = parser.parse_args(argv)
    if args.item is not None and not ITEM.fullmatch(args.item):
        parser.error('expected an opaque item identifier')
    if args.issue is not None and (not ISSUE.fullmatch(args.issue) or len(args.issue) > 255):
        parser.error('expected a positive decimal issue number')
    try:
        result = summarize(state, int(args.issue) if args.issue is not None else None, args.item)
        output = json.dumps(result, indent=2)
    except HistoryError as error:
        print(f'usage: {error}', file=sys.stderr)
        return 1
    except (OSError, ValueError):
        print('usage: cannot read or summarize mission histories safely', file=sys.stderr)
        return 1
    print(output)
    return 0


if __name__ == '__main__':
    sys.exit(main())
