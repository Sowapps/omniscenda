"""Resolve one explicit task from a private file or a reviewed issue manifest."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess as sp

ROOT = Path(__file__).resolve().parents[3]
os.environ.setdefault('GIT_NO_LAZY_FETCH','1')  # A review is prepared from this repository alone.
LOCAL = ROOT/'local'
PRODUCT = 'Sowapps/omniscenda'


def run(*cmd):
    return sp.check_output(cmd,cwd=ROOT,timeout=20,text=True,stdin=sp.DEVNULL).strip()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def validate(manifest):
    require(manifest.get('repository')==PRODUCT,'Unexpected product')
    jobs=manifest['missions']
    require(isinstance(jobs,list) and jobs,'No jobs')
    numbers=set()
    ids=set()
    for job in jobs:
        number=job['issue']
        require(type(number) is int and number>0 and number not in numbers,'Duplicate or invalid issue')
        items = job.get('items', [])
        require(isinstance(items, list) and len(items) <= 32
                and all(isinstance(item, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,64}', item) for item in items)
                and len(set(items)) == len(items), 'Expected distinct opaque item identifiers')
        numbers.add(number)
        require(re.fullmatch('[A-Z][A-Z0-9-]{0,47}',job['id']) and job['id'] not in ids,'Invalid mission ID')
        ids.add(job['id'])
        require(job['type'] in ['executor','reviewer'],'Only delivery and review tasks can be delegated')
        require(re.fullmatch('[a-f0-9]{40}',job['base']),'Specify the reviewed product commit')
        if 'against' in job:
            # A Claude reviewer has no checkout, so it cannot read a whole change.
            require(job['type']=='reviewer' and job['provider']=='codex' and isinstance(job['against'],str) and re.fullmatch('[a-f0-9]{40}',job['against']) and job['against']!=job['base'],
                    'Specify the integrated commit that the reviewed change starts from')
        if 'since' in job or 'after' in job:
            require('against' in job and isinstance(job.get('since'),str) and re.fullmatch('[a-f0-9]{40}',job['since']) and job['since']!=job['base']
                    and type(job.get('after')) is int and 0<job['after']!=number,'A review that follows another one names it and the commit that it read')
        require(job['provider'] in ('codex','claude'),'Explicit provider required')
        require(job.setdefault('isolation','native')=='native','Native client required')
        job.setdefault('seconds',900)
        require(type(job['seconds']) is int and 1<=job['seconds']<=3600,
                'Specify a native batch timeout between 1 and 3600 seconds')
        if job['provider']=='claude':
            require(job['type']=='reviewer','Claude is available for batch review only')
            context=job.get('public_context')
            require(isinstance(context,str) and context.strip() and len(context.encode())<=64*1024,
                    'Supply explicit public_context of up to 64 KiB for Claude review')
        require(re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}',job['model']),'Invalid model')
        require(job['effort'] in ('low','medium','high','xhigh'),'Invalid effort')
        require(isinstance(job['brief'],str) and 0<len(job['brief'].strip())<=24000,'Missing task brief')
    return jobs


def changed(against, base, cwd=None):
    """Every file of a change, as its reviewer receives them and as the acceptance asks for them."""
    raw=sp.check_output(['git','--no-replace-objects','diff','--name-only','--no-renames','-z',against,base,'--'],cwd=cwd or ROOT,timeout=60)
    return [name.decode() for name in raw.split(b'\0') if name]


def corrected(job, cwd=None):
    """The files that a review answers for: the whole change, or what moved in it since the review that it follows."""
    names=changed(job['against'],job['base'],cwd)
    if 'since' not in job:
        return names
    moved=set(changed(job['since'],job['base'],cwd))
    return [name for name in names if name in moved]


def issue(number):
    repo=os.environ.get('OS_MISSION_REPO',PRODUCT)
    require(re.fullmatch('Sowapps/[A-Za-z0-9_.-]+',repo) and type(number) is int and number>0,
            'Invalid mission repository or issue')
    row=json.loads(run('gh','api','--hostname','github.com',f'repos/{repo}/issues/{number}'))
    require('pull_request' not in row and row['state']=='open' and row['number']==number,'Open issue required')
    return row


def resolve(args):
    if args.manifest:
        content=args.manifest.read_text()
    else:
        content=issue(args.from_issue)['body']
    manifest=json.loads(content)
    if args.from_issue:
        for job in manifest['missions']:
            require(job['issue']!=args.from_issue,'Select a distinct assignment')
            job['brief']=issue(job['issue'])['body']
    jobs=validate(manifest)
    origin=run('git','remote','get-url','origin')
    host='github.com'
    require(origin in {f'https://{host}/{PRODUCT}',f'https://{host}/{PRODUCT}.git',
            f'git@{host}:{PRODUCT}.git',f'ssh://git@{host}/{PRODUCT}.git'},'Unexpected product origin')
    for base in {j['base'] for j in jobs}|{j[name] for j in jobs for name in ('against','since') if name in j}:
        require(run('git','cat-file','-t',base)=='commit','Unavailable commit')
    return jobs


def source(parser):
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--manifest',type=Path)
    group.add_argument('--from-issue',type=int)
