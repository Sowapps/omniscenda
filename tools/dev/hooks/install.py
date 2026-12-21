"""Preview the local interpreter check. Install only on explicit request, without overwriting existing hooks."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess as sp
import sys

local=Path(__file__).resolve().parents[1]
root=local.parents[1]
entry=local/'hooks/pre-tool-use.php'
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--install',action='store_true')
args=parser.parse_args()
config=root/'.codex/hooks.json'
if config.is_symlink() or config.parent.is_symlink():
    sys.exit('Refusing linked hook configuration')
rule={'type':'command','command':'php '+shlex.quote(str(entry)),'timeout':3,'statusMessage':'PreToolUse'}
config_data={'hooks':{'PreToolUse':[{'matcher':'^Bash$','hooks':[rule]}]}}
for command,denied in [('test.py',True),('python3 -B test.py',False)]:
    sample=dict(hook_event_name='PreToolUse',tool_name='Bash',tool_input={'command':command})
    answer=sp.check_output(['php',entry],input=json.dumps(sample),text=True,timeout=5)
    if bool(answer)!=denied or denied and json.loads(answer)['hookSpecificOutput']['permissionDecision']!='deny':
        sys.exit('Interpreter check failed')
if config.exists():
    if json.loads(config.read_text())!=config_data:
        sys.exit('Different project hooks present. Preserve them and review the addition.')
    print('Configuration present. Check trust in /hooks.')
elif args.install:
    if sp.run(['git','check-ignore','-q','.codex/hooks.json'],cwd=root).returncode:
        sys.exit('Exclude .codex/hooks.json locally before installation. Keep it out of the product.')
    config.parent.mkdir(exist_ok=True)
    with config.open('x') as out:
        print(json.dumps(config_data,indent=2),file=out)
    print('Check trust in /hooks. No client permissions changed.')
else:
    print('Interpreter actions verified. Preview only.')
