"""Claude status-line input. Retain numeric quota fields only."""
import json
import os
from pathlib import Path
import sys
import tempfile

os.umask(0o077)
state=Path(__file__).resolve().parents[3]/'local/state'
state.mkdir(mode=0o700,parents=True,exist_ok=True)
data=json.load(sys.stdin).get('rate_limits') or {}
out={}
for key in ('five_hour','seven_day'):
    item=data.get(key) or {}
    used,end=item.get('used_percentage'),item.get('resets_at')
    if type(used) in (float,int) and 0<=used<=100 and type(end) is int:
        out[key]=dict(used_percentage=used,resets_at=end)
with tempfile.NamedTemporaryFile('w',dir=state,delete=False) as f:
    json.dump(out,f)
Path(f.name).replace(state/'claude-limits.json')
print(' · '.join(str(v['used_percentage'])+'%' for v in out.values()) or 'Quota unknown')
