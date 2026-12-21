"""Build the isolated Linux command for one explicit assignment."""
import json
import os
import subprocess
from pathlib import Path
import runpy
import shutil
from mission import require

options=runpy.run_path(str(Path(__file__).with_name('codex-options.py')))['options']


def check_model(job):
    result = subprocess.run(['codex','debug','models'], stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=15)
    require(result.returncode == 0, 'Codex model catalog unavailable')
    catalog = json.loads(result.stdout)
    models = [m for m in catalog['models'] if m.get('visibility') == 'list'
              and m.get('slug') == job['model']]
    require(len(models) == 1, 'Model not listed by Codex. Review the mandate.')
    require(any(level.get('effort') == job['effort']
                for level in models[0].get('supported_reasoning_levels', [])),
            'Reasoning effort not listed for this model. Review the mandate.')


def resolver_mount():
    path = Path('/etc/resolv.conf')
    require(path.is_file(), 'Host DNS resolver file unavailable')
    target = path.resolve(strict=True)
    if target.is_relative_to('/etc'):
        return []
    require(target in (Path('/run/systemd/resolve/stub-resolv.conf'),
                       Path('/run/systemd/resolve/resolv.conf')),
            'Unrecognized external resolver path. Review the host configuration.')
    return ['--ro-bind',str(target),str(target)]


def command(job, work, interactive):
    home=Path.home()
    engine=job['provider']
    exe=shutil.which(engine)
    require(exe is not None, 'Selected client unavailable')
    if engine=='codex':
        cli=[exe] if interactive else [exe,'exec','--ephemeral','--json','--skip-git-repo-check']
        cli+=options('' if interactive else 'exec',exe)
        mode='read-only' if job['type']=='reviewer' else 'workspace-write'
        if mode=='workspace-write':
            cli+=['-c','sandbox_workspace_write.network_access=true']
        if not interactive:
            cli+=['--output-last-message',str(work.parent/'REPORT.md')]
        cli+=['--sandbox',mode,'-m',job['model'],'-c','approval_policy="never"',
              '-c','model_reasoning_effort="'+job['effort']+'"']
    else:
        require(shutil.which('bwrap'), 'Claude requires Bubblewrap')
        binary=Path(exe).resolve(strict=True)
        args=['bwrap','--unshare-all','--share-net','--die-with-parent','--clearenv',
              '--cap-drop','ALL',
              '--proc','/proc','--dev','/dev','--tmpfs','/tmp','--ro-bind','/usr','/usr',
              '--ro-bind','/etc','/etc','--dir','/session',
              '--setenv','HOME','/session','--setenv','LANG','C.UTF-8',
              '--setenv','TERM',os.getenv('TERM','xterm'),'--setenv','PATH','/usr/local/bin:/usr/bin:/bin',
              '--ro-bind' if job['type']=='reviewer' else '--bind',str(work),'/work','--chdir','/work']
        for name in ['bin','sbin','lib','lib64']:
            if Path('/'+name).exists():
                args.extend(['--symlink','usr/'+name,'/'+name])
        args.extend(resolver_mount())
        for directory in ('/srv/forge/tools/node-current','/srv/forge/tools/ms-playwright'):
            if Path(directory).is_dir():
                args.extend(['--ro-bind',str(Path(directory).resolve()),directory])
        if Path('/srv/forge/tools/ms-playwright').is_dir():
            args.extend(['--setenv','PLAYWRIGHT_BROWSERS_PATH','/srv/forge/tools/ms-playwright'])
        auth='.claude/.credentials.json'
        key=home/auth
        require(key.is_file() and not key.is_symlink() and key.stat().st_uid==os.getuid()
                and not key.stat().st_mode & 0o077,'Private client login required')
        args+=['--dir','/session/'+auth.split('/')[0],'--ro-bind',str(key),'/session/'+auth]
        args+=['--ro-bind',str(binary),'/client-bin','--setenv','DISABLE_AUTOUPDATER','1']
        cli=['/client-bin','--restricted','--strict-mcp-config','--mcp-config','{"mcpServers":{}}',
             '--disable-slash-commands','--model',job['model'],'--effort',job['effort'],
             '--tools','Bash,Glob,Grep,Read' if job['type']=='reviewer' else 'Bash,Edit,Glob,Grep,Read,Write']
        if not interactive:
            cli+=['--print']
        cli=args+['--']+cli
    report = 'Présente les résultats, preuves et limites dans ta réponse finale.'
    prompt=('Mission '+job['id']+' ('+job['type']+'). Travaille dans le dossier courant, copie du commit '+job['base']+
            '. Aucun sous-agent, aucun envoi, aucun accès opérateur ni publication. Respecte le périmètre. '
            'Ne consulte ni les fichiers du client, ni ses accès. N’utilise aucun crédit supplémentaire. '
            'Lance chaque script via son interpréteur. La revue préserve les sources. '
            +report+'\n'+job['brief'])
    return cli+['--',prompt]
