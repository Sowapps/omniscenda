"""Supervise one approved job and retain its private receipt and report."""
import argparse
from contextlib import ExitStack, suppress
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import signal
import subprocess as sp
import sys
import tarfile
import tempfile
import time
import telemetry
import capacity
import coordinator
from mission import ROOT,corrected,require,resolve,sha,source

role=runpy.run_path(str(Path(__file__).with_name('launch-role.py')))
command=role['command']
quota=runpy.run_path(str(Path(__file__).with_name('quota.py')))['record']


def difference(job,work):
    """The archive has no Git, so the whole change stands in it as a file, with the list of those to answer for. A review that follows another one also has the corrections apart."""
    against,base=job['against'],job['base']
    place=work/'REVIEW'
    git=['git','--no-replace-objects']
    require(not place.exists(),'The product holds a REVIEW folder')
    names=corrected(job,ROOT)
    require(names,'Nothing changed to review')
    place.mkdir()
    # An attribute of the repository can leave a file out of the archive. A reader would miss a caller without knowing it.
    kept=sp.run([*git,'ls-tree','-r','-z','--name-only','--full-tree',base],cwd=ROOT,check=True,capture_output=True).stdout.decode().split('\0')
    for name in (n for n in kept if n and (n in names or not (work/n).is_file())):
        file=work/name
        file.parent.mkdir(parents=True,exist_ok=True)
        file.write_bytes(sp.run([*git,'cat-file','blob',f'{base}:{name}'],cwd=ROOT,check=True,capture_output=True,timeout=60).stdout)
    (place/'files.txt').write_text('\n'.join(names)+'\n')
    for name,start,only in [('changes.diff',against,[]),*([('corrections.diff',job['since'],names)] if 'since' in job else [])]:
        with (place/name).open('wb') as output:
            sp.run([*git,'diff','--no-color','--no-ext-diff','--no-textconv','--binary','--no-renames',start,base,'--',*only],stdout=output,cwd=ROOT,check=True,timeout=60)


def checkout(base,work):
    with tempfile.TemporaryFile() as output:
        sp.run(['git','--no-replace-objects','archive','--format=tar',base],stdout=output,cwd=ROOT,check=True,timeout=60)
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


def claude_review(cmd, cwd, env, context, report, seconds, checkpoint, lock, *, usage=None, interval=30):
    class DeadlineExpired(Exception):
        pass

    def timeout(*_):
        raise DeadlineExpired

    def terminate(signum, _):
        raise SystemExit(128+signum)

    # Keep the approved context out of argv and give the client no checkout.
    with tempfile.TemporaryFile(dir=cwd) as prompt, tempfile.TemporaryFile(dir=cwd) as out:
        prompt.write(('Effectue une revue indépendante du contexte public ci-dessous. '
                      'Présente tes constats, preuves et limites.\n\n'+context).encode())
        prompt.seek(0)
        deadline = time.monotonic()+seconds
        next_check = time.monotonic()+min(1,interval)
        with sp.Popen(cmd, cwd=cwd, env=env, stdin=prompt, stdout=out, stderr=sp.DEVNULL,
                      pass_fds=(lock,), start_new_session=True) as client:
            previous_term = signal.signal(signal.SIGTERM,terminate)
            previous_alarm = signal.signal(signal.SIGALRM,timeout)
            try:
                # The deadline also applies while a quota checkpoint is in progress.
                signal.setitimer(signal.ITIMER_REAL,max(0.001,deadline-time.monotonic()))
                while True:
                    now = time.monotonic()
                    if now>=next_check:
                        require(checkpoint(),'Claude quota exhausted at checkpoint or billing changed')
                        next_check = time.monotonic()+interval
                        continue
                    try:
                        code = client.wait(timeout=next_check-now)
                        break
                    except sp.TimeoutExpired:
                        pass
            except DeadlineExpired:
                return 124
            finally:
                signal.setitimer(signal.ITIMER_REAL,0)
                signal.signal(signal.SIGALRM,previous_alarm)
                # Only this batch owns the new process group.
                try:
                    with suppress(ProcessLookupError):
                        os.killpg(client.pid,signal.SIGKILL)
                    client.wait()
                finally:
                    signal.signal(signal.SIGTERM,previous_term)
        if code==0:
            out.seek(0)
            data = out.read(2*1024*1024+1)
            result = None
            if len(data)<=2*1024*1024:
                with suppress(ValueError,RecursionError):
                    result = json.loads(data)
            if (isinstance(result,dict) and result.get('type')=='result' and
                    result.get('subtype')=='success' and result.get('is_error') is False and
                    isinstance(result.get('result'),str) and result['result'].strip()):
                counters = result.get("usage")
                if usage is not None and isinstance(counters, dict):
                    values = [telemetry.count(counters.get(k)) for k in (
                        "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens")]
                    if None not in values:
                        usage.update(input_tokens=sum(values[:3]), cached_input_tokens=values[1],
                                     output_tokens=values[3], total_tokens=sum(values), coverage="partial")
                with report.open('x',encoding='utf-8') as stream:
                    stream.write(result['result'])
        return code


def execute(args):
    with capacity.reserve(args.issue) as lock, ExitStack() as scratch:
        job=next((x for x in resolve(args) if x['issue']==args.issue),None)
        require(job and sha(job)==args.approved,'Recheck the task and its approval fingerprint')
        folder=capacity.STATE/str(args.issue)
        previous=folder/'status.json'
        work=folder/'work'
        if folder.exists():
            require(args.retry_failed and previous.is_file() and (work.is_dir() or 'against' in job),'Existing delivery. Check status.')
            record=json.loads(previous.read_text())
            require(record['state']=='failed' and record['fingerprint']==sha(job),'No matching failed job')
        else:
            require(not args.retry_failed,'No previous attempt')
        engine=job['provider']
        # Do not forward API keys, repository tokens or the application's environment.
        env={name:os.environ[name] for name in
             ('PATH','HOME','USER','LOGNAME','LANG','LC_ALL','TERM','COLORTERM','TZ','PLAYWRIGHT_BROWSERS_PATH')
             if name in os.environ}
        if engine=='claude':
            require(not args.interactive,'Claude is available for batch review only')
            require(args.confirm_claude_usage_credits_off,'Check subscription and disable paid credits first')
            cmd=command(job,work,False)
            review_dir=scratch.enter_context(tempfile.TemporaryDirectory(prefix='os-review-',dir='/tmp'))
            env.update(CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1', DISABLE_AUTOUPDATER='1',
                       CLAUDE_CODE_DISABLE_FAST_MODE='1', CLAUDE_CODE_DISABLE_AUTO_MEMORY='1')
            auth=json.loads(sp.check_output([cmd[0],'auth','status'],cwd=review_dir,env=env,
                                           stdin=sp.DEVNULL,text=True,timeout=10))
            require(auth.get('loggedIn') is True and auth.get('authMethod')=='claude.ai' and
                    auth.get('apiProvider','firstParty')=='firstParty' and
                    auth.get('subscriptionType') in ('pro','max','ultra'),'Claude subscription required')
        else:
            require(not args.interactive,'Use batch mode for supervised Codex assignments')
            require(shutil.which('tmux'),'Codex assignments require a private tmux server')
            sp.run(['codex','login','status'],check=True,timeout=10,capture_output=True)
            role['check_model'](job)
        samples = dict(before=None, after=None, checkpoints=0, available=0)
        require(quota(engine,'before',args.issue,samples=samples),
                'Claude extra usage must be disabled and verified' if 'billing_unverified' in samples else
                f'{engine.title()} quota exhausted before review')
        if not folder.exists():
            with tempfile.TemporaryDirectory(dir=capacity.STATE) as staging:
                delivery=Path(staging)/'task'
                if engine=='claude':
                    (delivery/'work').mkdir(parents=True)
                else:
                    checkout(job['base'],delivery/'work')
                    if 'against' in job:
                        difference(job,delivery/'work')
                (delivery/'mandate.json').write_text(json.dumps(job,ensure_ascii=False,indent=2)+'\n')
                delivery.rename(folder)
        elif 'against' in job:  # A new attempt never trusts what the former one left.
            shutil.rmtree(work,ignore_errors=True)
            work.mkdir()
            checkout(job['base'],work)
            difference(job,work)
        usage = telemetry.empty()
        started = time.monotonic_ns()
        report_bytes = None
        client_metrics = {}
        receipt(folder,job,'running')
        code=124
        try:
            if engine=='codex':
                cmd=command(job,work,args.interactive)
                print('Starting',job['id'],'in',work,flush=True)
            else:
                print('Starting',job['id'],flush=True)
            report=folder/'REPORT.md'
            if not args.interactive and (report.exists() or report.is_symlink()):
                require(args.retry_failed and report.is_file() and not report.is_symlink(),
                        'Preserve the previous report before retrying')
                archive=Path(tempfile.mkdtemp(prefix='failed-', dir=folder))
                report.rename(archive/'REPORT.md')
            if engine=='codex':
                # A Git command in the archive must not resolve the supervisor's checkout.
                env['GIT_CEILING_DIRECTORIES']=str(work.parent)
                code=coordinator.supervise(cmd,work,args.issue,job['seconds'],
                    lambda: quota(engine,'checkpoint',args.issue,samples=samples),env,
                    worker_lock=capacity.STATE/f'{args.issue}.worker',usage=usage)
            else:
                code=claude_review(cmd,review_dir,env,job['public_context'],report,job['seconds'],
                                   lambda: quota(engine,'checkpoint',args.issue,samples=samples),lock,usage=usage)
                if code!=124:
                    client_metrics['client_exit_code'] = code
            if not args.interactive and not report.is_symlink() and report.is_file():
                report_bytes = report.stat().st_size
                client_metrics['report_sha256'] = hashlib.sha256(report.read_bytes()).hexdigest()
            if code==0 and not args.interactive:
                code=1
                if report.is_symlink() or not report.is_file() or not report.read_text(encoding="utf-8").strip():
                    raise ValueError('Claude returned without a successful review result' if engine=='claude'
                                     else 'Client returned without a report')
                code=0
            return code
        finally:
            state='exited' if code==0 else ('interrupted' if code==124 or code<0 else 'failed')
            if state == 'interrupted' and usage['coverage'] == 'complete':
                usage['coverage'] = 'partial'
            elapsed = (time.monotonic_ns()-started)//1_000_000
            try:
                permitted = quota(engine,'after',args.issue,samples=samples)
                if engine=='claude' and not permitted and code==0:
                    state='interrupted'
                    raise ValueError('Claude quota exhausted after review or billing changed')
            finally:
                receipt(folder,job,state,code,usage=usage,report_bytes=report_bytes,
                        elapsed_ms=elapsed,brief_bytes=len(job['brief'].encode()),account=samples,**client_metrics)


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
