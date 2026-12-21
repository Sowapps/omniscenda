"""Supervise one approved job and retain its private receipt and report."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess as sp
import sys
import tarfile
import tempfile
import time
import telemetry
import capacity
import coordinator
from mission import LOCAL,ROOT,require,resolve,sha,source

role=runpy.run_path(str(Path(__file__).with_name('launch-role.py')))
command=role['command']
quota=runpy.run_path(str(Path(__file__).with_name('quota.py')))['record']


def checkout(base,work):
    with tempfile.TemporaryFile() as output:
        sp.run(['git','archive','--format=tar',base],stdout=output,cwd=ROOT,check=True,timeout=60)
        output.seek(0)
        with tarfile.open(fileobj=output) as archive:
            require(all(f.isfile() or f.isdir() for f in archive),'Unexpected file in product')
            archive.extractall(work,filter='data')


def receipt(folder,job,state,code=None,**metrics):
    item=dict(issue=job['issue'],mission=job['id'],fingerprint=sha(job),state=state,
              time=datetime.now(timezone.utc).isoformat(timespec='seconds'),exit_code=code,items=job.get('items', []),**metrics)
    path=folder/'pending'
    path.write_text(json.dumps(item)+'\n')
    with (folder/'history.jsonl').open('a') as history:
        print(json.dumps(item),file=history)
    path.replace(folder/'status.json')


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
            require(not args.interactive,'Use batch mode for supervised Codex assignments')
            require(shutil.which('tmux'),'Codex assignments require a private tmux server')
            sp.run(['codex','login','status'],check=True,timeout=10,capture_output=True)
            role['check_model'](job)
        samples = dict(before=None, after=None, checkpoints=0, available=0)
        require(quota(engine,'before',args.issue,samples=samples),'No verified quota remaining')
        if not folder.exists():
            with tempfile.TemporaryDirectory(dir=capacity.STATE) as scratch:
                delivery=Path(scratch)/'task'
                checkout(job['base'],delivery/'work')
                (delivery/'mandate.json').write_text(json.dumps(job,ensure_ascii=False,indent=2)+'\n')
                delivery.rename(folder)
        usage = telemetry.empty()
        started = time.monotonic_ns()
        report_bytes = None
        receipt(folder,job,'running')
        code=124
        try:
            cmd=command(job,work,args.interactive)
            print('Starting',job['id'],'in',work,flush=True)
            # Do not forward repository tokens or the application's environment.
            env={name:os.environ[name] for name in
                 ('PATH','HOME','USER','LOGNAME','LANG','LC_ALL','TERM','COLORTERM','TZ','PLAYWRIGHT_BROWSERS_PATH')
                 if name in os.environ}
            # A Git command in the archive must not resolve the supervisor's checkout.
            env['GIT_CEILING_DIRECTORIES']=str(work.parent)
            report=folder/'REPORT.md'
            if not args.interactive and (report.exists() or report.is_symlink()):
                require(args.retry_failed and report.is_file() and not report.is_symlink(),
                        'Preserve the previous report before retrying')
                archive=Path(tempfile.mkdtemp(prefix='failed-', dir=folder))
                report.rename(archive/'REPORT.md')
            if engine=='codex':
                code=coordinator.supervise(cmd,work,args.issue,job['seconds'],
                    lambda: quota(engine,'checkpoint',args.issue,samples=samples),env,
                    worker_lock=capacity.STATE/f'{args.issue}.worker',usage=usage)
            elif not args.interactive:
                with report.open('x') as out:
                    code=sp.run(cmd,pass_fds=(lock,),cwd=work,env=env,stdout=out).returncode
            else:
                code=sp.run(cmd,pass_fds=(lock,),cwd=work,env=env).returncode
            if not args.interactive and not report.is_symlink() and report.is_file():
                report_bytes = report.stat().st_size
            if code==0 and not args.interactive:
                code=1
                if report.is_symlink() or not report.is_file() or not report.read_text(encoding="utf-8").strip():
                    raise ValueError('Client returned without a report')
                code=0
            return code
        finally:
            state='exited' if code==0 else ('interrupted' if code==124 or code<0 else 'failed')
            if state == 'interrupted' and usage['coverage'] == 'complete':
                usage['coverage'] = 'partial'
            elapsed = (time.monotonic_ns()-started)//1_000_000
            try:
                quota(engine,'after',args.issue,samples=samples)
            finally:
                receipt(folder,job,state,code,usage=usage,report_bytes=report_bytes,
                        elapsed_ms=elapsed,brief_bytes=len(job['brief'].encode()),account=samples)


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
    except (RuntimeError,ValueError,TypeError,KeyError,OSError,sp.SubprocessError,tarfile.TarError) as error:
        sys.exit(str(error))
