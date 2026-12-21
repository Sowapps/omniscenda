"""Preview a mandate or check running missions. Launch each approved assignment separately."""
import argparse
import json
import subprocess
import sys
import capacity
from mission import resolve,sha,source,run

parser=argparse.ArgumentParser(description=__doc__)
actions=parser.add_subparsers(dest='action',required=True)
source(actions.add_parser('plan'))
actions.add_parser('status')
args=parser.parse_args()
try:
    if args.action=='plan':
        for job in resolve(args):
            spec = 'docs/specifications/'
            delta = run('git','diff','--no-ext-diff','--name-only',job['base'],'--',spec)
            new = run('git','ls-files','--others','--exclude-standard','--',spec)
            if delta or new:
                print('REVIEW the pinned task omits local specification changes',
                      delta, new, file=sys.stderr)
            print(json.dumps(job,ensure_ascii=False,indent=2))
            print('Approval fingerprint',sha(job))
    else:
        print(json.dumps(capacity.report()))
        for receipt in sorted(capacity.STATE.glob('*/status.json')):
            row=json.loads(receipt.read_text())
            if row['state']=='running' and not capacity.occupied(capacity.STATE/(receipt.parent.name+'.mission')):
                row['state']='interrupted'
            print(json.dumps(row))
except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as error:
    sys.exit(str(error))
