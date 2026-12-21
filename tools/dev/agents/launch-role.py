"""Build the isolated Linux command for one explicit assignment."""
import os
from pathlib import Path
import runpy
import shutil
from mission import require

options=runpy.run_path(str(Path(__file__).with_name('codex-options.py')))['options']


def command(job, work, interactive):
    home=Path.home()
    engine=job['provider']
    exe=shutil.which(engine)
    require(exe is not None, 'Selected client unavailable')
    if engine=='codex':
        cli=[exe] if interactive else [exe,'exec','--skip-git-repo-check']
        cli+=options('' if interactive else 'exec',exe)
        mode='read-only' if job['type']=='reviewer' else 'workspace-write'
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
              '--setenv','TERM',os.getenv('TERM','xterm'),'--setenv','PATH','/usr/bin:/bin',
              '--bind',str(work),'/work','--chdir','/work']
        for name in ['bin','sbin','lib','lib64']:
            if Path('/'+name).exists():
                args.extend(['--symlink','usr/'+name,'/'+name])
        auth='.claude/.credentials.json'
        key=home/auth
        require(key.is_file() and not key.is_symlink() and key.stat().st_uid==os.getuid()
                and not key.stat().st_mode & 0o077,'Private client login required')
        args+=['--dir','/session/'+auth.split('/')[0],'--ro-bind',str(key),'/session/'+auth]
        args+=['--ro-bind',str(binary),'/client-bin','--setenv','DISABLE_AUTOUPDATER','1']
        cli=['/client-bin','--restricted','--strict-mcp-config','--mcp-config','{"mcpServers":{}}',
             '--disable-slash-commands','--model',job['model'],'--effort',job['effort'],
             '--tools','Bash,Edit,Glob,Grep,Read,Write']
        if not interactive:
            cli+=['--print']
        cli=args+['--']+cli
    report = ('Présente les résultats, preuves et limites dans ta réponse finale.'
              if engine=='codex' else 'Consigne les résultats, preuves et limites dans REPORT.md.')
    prompt=('Mission '+job['id']+' ('+job['type']+'). Travaille dans le dossier courant, copie du commit '+job['base']+
            '. Aucun sous-agent, aucun envoi, aucun accès opérateur ni publication. Respecte le périmètre. '
            'Ne consulte ni les fichiers du client, ni ses accès. N’utilise aucun crédit supplémentaire. '
            'Lance chaque script via son interpréteur. La revue préserve les sources. '
            +report+'\n'+job['brief'])
    return cli+['--',prompt]
