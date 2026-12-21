"""Run one reviewed job in the foreground. A tmux pane can own this command."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import runpy
import subprocess as sp
import sys
import tarfile
import tempfile
import capacity
from mission import LOCAL,ROOT,require,resolve,sha,source

command=runpy.run_path(str(Path(__file__).with_name('launch-role.py')))['command']
quota=runpy.run_path(str(Path(__file__).with_name('quota.py')))['record']


def checkout(base,work):
    with tempfile.TemporaryFile() as output:
        sp.run(['git','archive','--format=tar',base],stdout=output,cwd=ROOT,check=True,timeout=60)
        output.seek(0)
        with tarfile.open(fileobj=output) as archive:
            require(all(f.isfile() or f.isdir() for f in archive),'Unexpected file in product')
            archive.extractall(work,filter='data')


def receipt(folder,job,state,code=None):
    item=dict(issue=job['issue'],mission=job['id'],fingerprint=sha(job),state=state,
              time=datetime.now(timezone.utc).isoformat(timespec='seconds'),exit_code=code)
    path=folder/'pending'
    path.write_text(json.dumps(item)+'\n')
    path.replace(folder/'status.json')
    with (folder/'history.jsonl').open('a') as history:
        print(json.dumps(item),file=history)


def execute(args):
    with capacity.reserve(args.issue) as lock:
        job=next((x for x in resolve(args) if x['issue']==args.issue),None)
        require(job and sha(job)==args.approved,'Recheck the task and its approval fingerprint')
        folder=capacity.STATE/str(args.issue)
        previous=folder/'status.json'
        work=folder/'work'
        if folder.exists():
            require(args.retry_failed and previous.is_file() and work.is_dir(),'Existing delivery. Check status.')
            record=json.loads(previous.read_text())
            require(record['state']=='failed' and record['fingerprint']==sha(job),'No matching failed job')
        else:
            require(not args.retry_failed,'No previous attempt')
        engine=job['provider']
        if engine=='claude':
            require(args.confirm_claude_usage_credits_off,'Check subscription and disable paid credits first')
            auth=json.loads(sp.check_output(['claude','auth','status'],text=True,timeout=10))
            require(auth.get('loggedIn') and auth.get('authMethod')=='claude.ai' and
                    auth.get('subscriptionType') in ('pro','max','ultra'),'Claude subscription required')
        else:
            sp.run(['codex','login','status'],check=True,timeout=10,capture_output=True)
        require(quota(engine,'before',args.issue),'No verified quota remaining')
        if not folder.exists():
            with tempfile.TemporaryDirectory(dir=capacity.STATE) as scratch:
                delivery=Path(scratch)/'task'
                checkout(job['base'],delivery/'work')
                (delivery/'mandate.json').write_text(json.dumps(job,ensure_ascii=False,indent=2)+'\n')
                delivery.rename(folder)
        receipt(folder,job,'running')
        code=1
        try:
            cmd=command(job,work,args.interactive)
            print('Starting',job['id'],'in',work,flush=True)
            # Do not forward repository tokens or the application's environment.
            env={name:os.environ[name] for name in
                 ('PATH','HOME','USER','LOGNAME','LANG','LC_ALL','TERM','COLORTERM','TZ')
                 if name in os.environ}
            report=folder/'REPORT.md'
            if not args.interactive and (report.exists() or report.is_symlink()):
                require(args.retry_failed and report.is_file() and not report.is_symlink(),
                        'Preserve the previous report before retrying')
                archive=Path(tempfile.mkdtemp(prefix='failed-', dir=folder))
                report.rename(archive/'REPORT.md')
            if engine=='claude' and not args.interactive:
                with report.open('x') as out:
                    result=sp.run(cmd,pass_fds=(lock,),cwd=work,env=env,stdout=out)
            else:
                result=sp.run(cmd,pass_fds=(lock,),cwd=work,env=env)
            if result.returncode==0 and not args.interactive:
                require(report.is_file() and not report.is_symlink() and report.read_text().strip(),
                        'Client returned without a report')
            code=result.returncode
            return code
        finally:
            receipt(folder,job,'exited' if code==0 else 'failed',code)
            quota(engine,'after',args.issue)


if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    source(parser)
    parser.add_argument('issue',type=int)
    parser.add_argument('--approved',required=True)
    parser.add_argument('--interactive',action='store_true')
    parser.add_argument('--retry-failed',action='store_true')
    parser.add_argument('--confirm-claude-usage-credits-off',action='store_true')
    args=parser.parse_args()
    try:
        require(args.issue>0,'Expected a positive issue number')
        sys.exit(execute(args))
    except (ValueError,TypeError,KeyError,OSError,sp.SubprocessError,tarfile.TarError) as error:
        sys.exit(str(error))
