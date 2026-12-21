"""Read subscription limits without launching model work or saving client responses."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import subprocess as sp
import time

STATE = Path(__file__).resolve().parents[3]/'local/state'


def codex_windows():
    def timeout(*_):
        raise TimeoutError('Quota request timed out')
    client = sp.Popen(['codex','app-server','--listen','stdio://'],stdin=sp.PIPE,
                      stdout=sp.PIPE,stderr=sp.DEVNULL,text=True)

    def call(method, params, number=None):
        msg = dict(method=method, params=params)
        if number is not None:
            msg['id'] = number
        print(json.dumps(msg), file=client.stdin, flush=True)
        if number is not None:
            for line in client.stdout:
                event = json.loads(line)
                if event.get('id') == number:
                    return event['result']
            raise ValueError('Quota service disconnected')

    previous = signal.signal(signal.SIGALRM, timeout)
    signal.alarm(12)
    try:
        call('initialize',{'clientInfo':{'name':'os_limits','version':'1.0'}},1)
        call('initialized',{})
        limits = call('account/rateLimits/read',{},2)['rateLimits']
        return [(w['windowDurationMins'],w['usedPercent'],w['resetsAt'])
                for w in [limits.get('primary'),limits.get('secondary')] if w]
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM,previous)
        client.stdin.close()
        try:
            client.wait(timeout=2)
        except sp.TimeoutExpired:
            client.terminate()
            try:
                client.wait(timeout=2)
            except sp.TimeoutExpired:
                client.kill()
                client.wait()
        client.stdout.close()


def claude_windows():
    source = STATE/'claude-limits.json'
    if abs(time.time()-source.stat().st_mtime)>180:
        raise ValueError('Refresh the Claude status line')
    limits = json.loads(source.read_text())
    return [(m,limits[k]['used_percentage'],limits[k]['resets_at'])
            for k,m in [('five_hour',300),('seven_day',10080)] if limits.get(k)]


def observe(provider, phase, issue):
    windows = []
    try:
        for minutes, used, end in (codex_windows if provider=='codex' else claude_windows)():
            if (type(minutes) is int and minutes>0 and type(used) in (float,int)
                    and 0<=used<=100 and type(end) is int and time.time()<end):
                windows.append(dict(minutes=minutes,used_percent=used,renewal=end))
    except (ValueError,TypeError,AttributeError,OSError,KeyError,sp.SubprocessError):
        windows = []
    return dict(provider=provider,phase=phase,issue=issue,windows=windows,
                time=datetime.now(timezone.utc).isoformat(timespec='seconds'))


def record(provider, phase, issue, *, samples=None):
    item = observe(provider,phase,issue)
    if samples is not None:
        if phase == 'checkpoint':
            samples['checkpoints'] += 1
            samples['available'] += int(bool(item['windows']))
        else:
            samples[phase] = item['windows']
    STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (STATE/'quota.jsonl').open('a') as log:
        print(json.dumps(item),file=log)
    print(json.dumps(item),flush=True)
    return bool(item['windows']) and all(w['used_percent']<100 for w in item['windows'])


if __name__ == '__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('provider',choices=['codex','claude'])
    parser.add_argument('phase',choices=['before','checkpoint','after'])
    parser.add_argument('issue',type=int,nargs='?',default=0)
    args=parser.parse_args()
    raise SystemExit(0 if record(args.provider,args.phase,args.issue) else 2)
