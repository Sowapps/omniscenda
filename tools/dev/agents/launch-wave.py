"""Preview mandates, check running missions or reconcile terminal Codex evidence."""
import argparse
import json
import subprocess
import sys
import capacity
import coordinator
import recovery
from mission import resolve,sha,source,run

parser=argparse.ArgumentParser(description=__doc__)
actions=parser.add_subparsers(dest='action',required=True)
source(actions.add_parser('plan'))
actions.add_parser('status')
reconcile=actions.add_parser('reconcile')
reconcile.add_argument('issue',type=int)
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
    elif args.action=='reconcile':
        print(json.dumps(recovery.reconcile(capacity.STATE,args.issue,coordinator.stopped)))
    else:
        print(json.dumps(capacity.report()))
        for receipt in sorted(capacity.STATE.glob('*/status.json')):
            raw=receipt.read_bytes()
            row=json.loads(raw)
            row.pop('reconciled_client_state',None)
            if row['state']=='running' and not capacity.occupied(capacity.STATE/(receipt.parent.name+'.mission')):
                row['state']='interrupted'
                issue=row.get('issue')
                if type(issue) is int and receipt.parent.name==str(issue):
                    result=recovery.reconciled_state(capacity.STATE,issue,raw,coordinator.stopped)
                    if result is not None:
                        row['reconciled_client_state']=result
            print(json.dumps(row))
except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as error:
    sys.exit(str(error))
