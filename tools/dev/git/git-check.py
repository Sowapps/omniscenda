"""Verify product staging and commit metadata under the configured host identity."""
import argparse
import json
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile
import os

ROOT=Path(__file__).resolve().parents[3]
TOOLS=Path(__file__).resolve().parent
os.environ.setdefault("GIT_NO_LAZY_FETCH", "1")  # These checks ask nothing from a remote.
sys.path.insert(0, str(TOOLS))
import specifications as specs  # noqa: E402


def git(*args):
    return sp.check_output(['git','--no-replace-objects',*args],cwd=ROOT)


def staged():
    sp.run(['git','diff','--cached','--check'],cwd=ROOT,check=True)
    names=git('diff','--cached','--name-only','--diff-filter=ACMRT','-z','--no-renames')
    if git('ls-files','--','local/'):
        raise ValueError('Private folder tracked')
    for raw in names.split(b'\0'):
        if not raw:
            continue
        name=raw.decode()
        path=Path(name)
        if any(s in path.parts for s in ('local','.codex','.claude','vendor','.git')) or path.suffix in ('.key','.pem') or path.name.startswith('.env'):
            raise ValueError('Review excluded content: '+name)
        content=git('show',':'+name)
        if re.search(rb'-{5}BEGIN [A-Z ]*PRIVATE KEY-{5}|github_pat_[a-zA-Z0-9_]{20,}|gh[pousr]_[a-zA-Z0-9]{20,}|/mnt/[a-z]/Users/',content):
            raise ValueError('Review sensitive content: '+name)
    sp.run([sys.executable, '-IB', TOOLS.parent/'spec-integrity.py', '--staged'], cwd=ROOT, check=True)
    sp.run([sys.executable, '-IB', TOOLS.parent/'knowledge.py', 'check', '--staged'], cwd=ROOT, check=True)
    print('Staged paths and content checked. Review the diff, provenance and release rights separately.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['staged','message','history','specifications','acceptance'])
    parser.add_argument('value',nargs='?')
    parser.add_argument("--contract")
    parser.add_argument("--chapters", action="store_true", help="With staged: refuse also what leaves its chapters behind, for a program whose hooks may be absent")
    parser.add_argument("--review", type=int)
    args=parser.parse_args()
    if args.action=='staged':
        staged()
        if args.chapters and (missing := specs.chapters(specs.names('--cached'))):
            raise ValueError('The chapters of ' + ' and '.join(missing) + ' did not change with this publication')
        return
    if not args.value:
        parser.error('Supply a message file or commit reference')
    if args.action in ('specifications','acceptance'):
        base=git('rev-parse','--verify','--end-of-options',args.value+'^{commit}').decode().strip()
        start=git('merge-base',base,'HEAD').decode().strip()
        failed = False
        head=git('rev-parse','HEAD').decode().strip()
        for revision in git('rev-list', start+'..'+head).decode().splitlines():
            if found := specs.committed(revision):
                print(revision[:10], specs.advice(found), file=sys.stderr)
                failed = True
        if failed:
            sys.exit(2)
        print('Specifications and lists checked per commit. Review content and acceptance evidence.')
        if args.action == 'acceptance':
            from acceptance import gate
            gate(base, args.contract, args.review, git, head)
        return
    if args.action == 'message' and (found := specs.staged(Path(args.value).read_text(encoding='utf-8'))):
        raise ValueError(specs.advice(found))
    ident=git('config','user.name').decode().strip()+' <'+git('config','user.email').decode().strip()+'>'
    with tempfile.TemporaryDirectory() as work:
        policy=Path(work)/'policy.json'
        policy.write_text(json.dumps({'author':[ident],'committer':[ident]}))
        value=str(Path(args.value).resolve()) if args.action=='message' else args.value
        sp.run([sys.executable,'-B',TOOLS/'metadata.py','--identities',policy,args.action,value],
               cwd=ROOT,check=True)


if __name__=='__main__':
    try:
        main()
    except (ValueError,OSError,sp.SubprocessError) as error:
        sys.exit(str(error))
