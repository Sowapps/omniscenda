"""Read subscription limits without launching model work or saving client responses."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import stat
import subprocess as sp
import time
import tempfile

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


def subscription_status():
    """Ask the installed client for aggregate limits only. No user turn, no profile edits."""
    requests = [{"type": "control_request", "request_id": key, "request": request}
                for key, request in (("init", {"subtype": "initialize"}),
                                     ("usage", {"subtype": "get_usage", "detached": True,
                                                "skip_behaviors": True}))]
    env = {k: os.environ[k] for k in ("PATH", "USER", "HOME", "LANG") if k in os.environ}
    with tempfile.TemporaryDirectory() as work:
        result = sp.run(["claude", "--print", "--restricted", "--tools", "",
                         "--permission-mode", "dontAsk", "--strict-mcp-config", "--mcp-config",
                         '{"mcpServers":{}}', "--no-session-persistence", "--verbose",
                         "--input-format", "stream-json", "--output-format", "stream-json",
                         "--settings", '{"disableAllHooks":true,"forceLoginMethod":"claudeai"}'],
                        input="".join(json.dumps(r) + "\n" for r in requests), cwd=work, env=env,
                        capture_output=True, timeout=12, text=True, check=True)
    for line in result.stdout.splitlines():
        event = json.loads(line)
        if event.get("type") != "control_response":
            continue
        response = event["response"]
        if response.get("request_id") != "usage" or response.get("subtype") != "success":
            continue
        limits = response["response"]["rate_limits"]
        disabled = (limits.get("extra_usage") or {}).get("is_enabled") is False
        windows = []
        for name, minutes in (("five_hour", 300), ("seven_day", 10080)):
            row = limits.get(name) or {}
            try:
                instant = datetime.fromisoformat(row["resets_at"])
                if instant.tzinfo:
                    windows.append((minutes, row["utilization"], int(instant.timestamp())))
            except (TypeError, KeyError, ValueError, OverflowError):
                continue
        return disabled, windows
    raise ValueError("No client usage response")


def claude_windows(billing):
    try:
        disabled, windows = subscription_status()
        billing['extra_usage_off'] = disabled
        if windows:
            return windows
    except (ValueError, KeyError, TypeError, AttributeError, OSError, sp.SubprocessError):
        pass
    return status_line_windows()


def status_line_windows():
    fd = os.open(STATE/'claude-limits.json', os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size>4096 or abs(time.time()-info.st_mtime)>180:
            raise ValueError('Refresh the Claude status line')
        limits = json.loads(source.read(4097))
    return [(m,limits[k]['used_percentage'],limits[k]['resets_at'])
            for k,m in [('five_hour',300),('seven_day',10080)]
            if isinstance(limits.get(k), dict) and {'used_percentage','resets_at'} <= limits[k].keys()]


def observe(provider, phase, issue):
    windows, billing = [], {}
    try:
        for minutes, used, end in (codex_windows() if provider=='codex' else claude_windows(billing)):
            if (type(minutes) is int and minutes>0 and type(used) in (float,int)
                    and 0<=used<=100 and type(end) is int and time.time()<end):
                windows.append(dict(minutes=minutes,used_percent=used,renewal=end))
    except (ValueError,TypeError,AttributeError,OSError,KeyError,RecursionError,sp.SubprocessError):
        windows = []
    return dict(provider=provider,phase=phase,issue=issue,windows=windows,**billing,
                time=datetime.now(timezone.utc).isoformat(timespec='seconds'))


def record(provider, phase, issue, *, samples=None):
    item = observe(provider,phase,issue)
    exhausted = any(w['used_percent']>=100 for w in item['windows'])
    if samples is not None:
        if phase == 'checkpoint':
            samples['checkpoints'] += 1
            samples['available'] += int(bool(item['windows']))
        else:
            samples[phase] = item['windows']
        if provider == 'claude' and phase != 'checkpoint':
            samples.setdefault('missing_minutes', {})[phase] = sorted(
                {300, 10080} - {row['minutes'] for row in item['windows']})
        if provider == 'claude' and exhausted:
            samples.setdefault('exhausted_phase',phase)
    STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (STATE/'quota.jsonl').open('a') as log:
        print(json.dumps(item),file=log)
    print(json.dumps(item),flush=True)
    if provider == 'claude' and samples is not None:
        off = item.get('extra_usage_off')
        if off is False or (phase == 'before' and off is not True):
            samples['billing_unverified'] = phase
            return False
    return not exhausted


if __name__ == '__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('provider',choices=['codex','claude'])
    parser.add_argument('phase',choices=['before','checkpoint','after'])
    parser.add_argument('issue',type=int,nargs='?',default=0)
    args=parser.parse_args()
    raise SystemExit(0 if record(args.provider,args.phase,args.issue) else 2)
