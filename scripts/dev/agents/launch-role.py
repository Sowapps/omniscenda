"""Build the native client command for one explicit assignment."""
import json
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


def command(job, work, interactive):
    engine=job['provider']
    exe=shutil.which(engine)
    require(exe is not None, 'Selected client unavailable')
    if engine=='claude':
        require(job['type']=='reviewer' and not interactive,'Claude is available for batch review only')
        native = runpy.run_path(str(Path(__file__).with_name("claude-options.py")))["options"]
        return [exe, *native(job)]
    cli=[exe] if interactive else [exe,'exec','--ephemeral','--json','--skip-git-repo-check']
    cli+=options('' if interactive else 'exec',exe)
    mode='read-only' if job['type']=='reviewer' else 'workspace-write'
    if mode=='workspace-write':
        cli+=['-c','sandbox_workspace_write.network_access=true']
    if not interactive:
        cli+=['--output-last-message',str(work.parent/'REPORT.md')]
    cli+=['--sandbox',mode,'-m',job['model'],'-c','approval_policy="never"',
          '-c','model_reasoning_effort="'+job['effort']+'"']
    report = 'Présente les résultats, preuves et limites dans ta réponse finale.'
    if 'against' in job:
        whole=(' et REVIEW/files.txt la liste des fichiers modifiés. '
               'Lis tout le diff, puis chaque fichier de la liste avec le code qui l’appelle, avant de conclure. Cette première lecture doit suffire : '
               'donne tous les défauts d’un coup, sans t’arrêter aux premiers trouvés. ')
        following=('. Une review complète a déjà eu lieu : celle-ci en est la suite. REVIEW/corrections.diff contient ce qui a changé depuis et REVIEW/files.txt les fichiers concernés. '
                   'Vérifie que chaque défaut du rapport précédent est corrigé, puis cherche ce que ces corrections cassent chez elles et chez ce qui les appelle. '
                   'Ne reprends pas le reste du lot : un défaut ancien qui n’a aucun lien avec ces corrections se range à part et n’empêche pas l’accord. ')
        report += (' REVIEW/changes.diff contient toutes les différences depuis '+job['against']+(following if 'since' in job else whole)+
                   'Avant le verdict, écris une section « ## Fichiers relus » avec une ligne par fichier de la liste, sous la forme exacte '
                   '`- chemin/du/fichier : lu en entier, puis ce que tu y as vérifié`, sans oublier la virgule. N’écris « lu en entier » que si c’est vrai. S’il en manque un, la review est nulle.')
    prompt=('Mission '+job['id']+' ('+job['type']+'). Travaille dans le dossier courant, copie du commit '+job['base']+
            '. Aucun sous-agent, aucun envoi, aucun accès opérateur ni publication. Respecte le périmètre. '
            'Ne consulte ni les fichiers du client, ni ses accès. N’utilise aucun crédit supplémentaire. '
            'Lance chaque script via son interpréteur. La revue préserve les sources. '
            +report+'\n'+job['brief'])
    return cli+['--',prompt]
