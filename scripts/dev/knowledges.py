"""Ask OS on the forge for knowledges, and see what it does. OS writes, reads, publishes, links and sends by itself.

python3 -IB scripts/dev/knowledges.py ask "Title" ["Other"] [--meaning WORDS] | complete "Title" ["Other"] | choose REQUEST NUMBER-OR-WORDS | start | stop | status
python3 -IB scripts/dev/knowledges.py pace [work | rest]
python3 -IB scripts/dev/knowledges.py question "A real question?" ["Another?"] | answer REQUEST | allow REQUEST [NUMBER ...]
python3 -IB scripts/dev/knowledges.py invite NAME --site https://SITE | site [on | off]
`ask` adds titles to the queue of OS and starts it when it rests. `complete` asks for more text in published ones. `choose` tells OS which
subject a title means: `status` shows the request and its numbered meanings. `start` changes nothing when OS already runs.
`stop` cuts the writings where they stand. They go on at the next start.
`pace` tells how many titles OS writes at once: one while the supervisor works, as many as the host carries after 30 minutes without any activity. OS looks at the
time of the conversation file of the holder. `work` declares an activity, for 90 minutes when there is no such file, and `rest` ends it at once.
`question` asks in plain words. OS answers from the published knowledges, and writes or completes what is missing. `answer` shows where it stands.
`allow` starts the writings chosen among those that `answer` proposes, or none.
`invite` opens an account that asks questions and launches writings. It leaves a page in share/, behind the sign-in of the forge, with a link that
works once for ten minutes. It prints the address of that page and never the link. Run it again for a new link while no key was made.
`site on` makes the site of this copy serve the accounts and the questions of OS, through a private file of app/var. `off` goes back to what the host set.
"""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import signal
import subprocess as sp
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "app"
PLACE = APP / "var/forge-os"
HOME = PLACE / "instance"
RESTS = PLACE / "stopped"
sys.path.insert(0, str(APP / "bin"))


def git(*args):
    return sp.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True, timeout=30).stdout.strip()


def environment():
    """Only the exchange of the service reads the address of the branch. The texts are signed like every commit of this checkout."""
    return dict(os.environ, OS_PRIVATE_HOME=str(HOME), OS_KNOWLEDGE_HOME=str(APP / "var/knowledge"), OS_KNOWLEDGE_ORIGIN="forge", OS_KNOWLEDGE_REMOTE=git("remote", "get-url", "origin"),
                OS_KNOWLEDGE_AUTHOR_NAME=git("config", "user.name"), OS_KNOWLEDGE_AUTHOR_EMAIL=git("config", "user.email"))


def prepared():
    if not HOME.exists():
        import install
        PLACE.mkdir(mode=0o700, parents=True, exist_ok=True)
        install.initialize(install.preflight(), HOME)


def runs():
    """The service holds its lock for as long as it lives."""
    path = HOME / "knowledge-write.lock"
    if not path.exists():
        return False
    with path.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return False
        except BlockingIOError:
            return True


def call(op, **data):
    from v1_api import run
    return run(dict(op=op, key=(HOME / "keys/founder.key").read_text().strip(), home=str(HOME), body=json.dumps(data), path={}, public=False, cli=True, token=secrets.token_hex(12)))


def start():
    prepared()
    pace()
    RESTS.unlink(missing_ok=True)
    if runs():
        return "OS already runs"
    with open(PLACE / "service.log", "a") as log:
        service = sp.Popen([sys.executable, "-IB", str(APP / "bin/knowledge_service.py"), "both"], cwd=APP, env=environment(), stdin=sp.DEVNULL, stdout=log, stderr=sp.STDOUT, start_new_session=True)
    (PLACE / "service.pid").write_text(str(service.pid))
    for _ in range(50):
        if runs():
            return "OS started"
        if service.poll() is not None:
            break
        time.sleep(.1)
    sys.exit("OS did not start. Read " + str(PLACE / "service.log"))


def stop():
    RESTS.touch()
    if not runs():
        return "OS rests"
    pid = int((PLACE / "service.pid").read_text())
    if b"knowledge_service.py" not in Path(f"/proc/{pid}/cmdline").read_bytes():
        sys.exit("The recorded process is not OS. Nothing was stopped.")
    os.kill(pid, signal.SIGTERM)
    for _ in range(900):
        if not runs():
            return "OS stopped, its texts go on at the next start"
        time.sleep(.1)
    sys.exit("OS is still closing its writings")


def conversation():
    """The file that the client of the supervisor changes at each message and each action, or None."""
    sys.path.insert(0, str(Path(__file__).parent / "agents"))
    import succession
    folder = succession.home()
    client = succession.holder(folder)
    thread = succession.binding(folder, client)
    places = (succession.claude_home() / "projects").glob(f"*/{thread}.jsonl") if client == "claude" else (Path(os.getenv("CODEX_HOME") or Path.home() / ".codex") / "sessions").rglob(f"*{thread}.jsonl")
    found = sorted(places, key=lambda path: path.stat().st_mtime)
    return str(found[-1]) if found else None


def pace(said=None):
    import activity
    prepared()
    try:
        watch = conversation()
    except (OSError, ValueError):
        watch = None
    now = int(time.time())
    fields = dict(works=now, rests=None) if said == "work" else dict(rests=now, works=None) if said == "rest" else {}
    if watch or fields:  # Another holder has another file. An unreadable record keeps the last known one.
        activity.declare(HOME, **(dict(watch=watch) if watch else {}), **fields)
    return "one title at a time, someone works here" if activity.busy(HOME) else "as many titles as the host and the quota carry"


def status():
    if not HOME.exists():
        return "OS was never started here"
    data = call("K01")
    lines = ["pace: " + pace(), f"OS {'runs' if runs() else 'rests'} | model {data['service']['model']} {data['service']['blockers'] or ''} | exchange {json.dumps(data['service']['exchange'])}"]
    for row in data["items"]:
        when = time.strftime("%H:%M", time.localtime(row["updated"] if row["status"] not in ("queued",) else row["at"]))
        lines.append(f"{row['status']:9} {when} {row['title']}" + (f" | {row['seconds']} s, {row['tokens']:,} tokens" if row.get("tokens") else "") + (f" | {row['reason']}" if row.get("reason") else ""))
        if row["status"] == "choice":
            lines.append("          " + row["id"])
            lines += [f"          {n}. " + ("keep it as it is" if choice.get("keep") else f"{choice['title']} [{choice['place']}]: {choice['meaning']}" if row.get("about") else choice["meaning"])
                      for n, choice in enumerate(row["choices"], 1)]
    return "\n".join(lines)


def served(wanted=None):
    """Whether the site of this copy serves the instance of OS. `on` writes the private setting that says it, `off` removes it. No record is touched."""
    path = APP / "var/site.json"
    if path.parent.is_symlink():
        sys.exit("app/var is a link to another place. Nothing was changed.")
    if wanted == "on":
        prepared()
        if missing := [name for name in ("keys", "application.sqlite", "requests/requests.sqlite3", "data/state.json") if not (HOME / name).exists()]:
            sys.exit(f"The instance of OS is not whole, so its site would stay closed. Missing: {', '.join(missing)}. Nothing was changed.")
        # The site refuses a setting that another account could change, so the file is private from its first byte.
        handle, pending = tempfile.mkstemp(prefix="site.", dir=path.parent)
        try:
            with open(handle, "w") as out:
                json.dump(dict(instance=str(HOME.relative_to(APP / "var"))), out)
            os.replace(pending, path)
        finally:
            Path(pending).unlink(missing_ok=True)
    elif wanted == "off":
        path.unlink(missing_ok=True)
    # The code of the site itself says what it will do.
    home = sp.run(["php", "-r", "require $argv[1]; echo json_encode(App\\PrivateV1\\StoragePath::working());", str(APP / "src/PrivateV1/StoragePath.php")],
                  capture_output=True, text=True, check=True, timeout=30).stdout
    found = json.loads(home)
    if found == "":
        sys.exit("the site of this copy is closed: app/var/site.json names no usable instance, or app/var is open to other accounts")
    return "the site of this copy serves the accounts and the questions of OS" if found else "the site of this copy serves the instance of its host"


def every(op, **data):
    """The rows of a list, whatever its length."""
    page = call(op, limit=100, **data)
    while True:
        yield from page["items"]
        if not page.get("next"):
            return
        page = call(op, limit=100, cursor=page["next"], **data)


LINK = 600        # Seconds of an invitation, as in the accounts.
LASTS = 30 * 86400  # Seconds that a right still holds, or it is given again.
ASKER = ["A19", "A20", "A21", "A22", "K01", "K02", "K03", "K04", "K05"]


def invite(name, site):
    """An account for a person, with a key of ten minutes. Only the digest of that key is kept."""
    import hashlib
    if not site or not re.fullmatch(r"https://[A-Za-z0-9.-]+", site):
        sys.exit("Give --site https://NAME, without a path")
    served("on")
    now, folder, mark = int(time.time()), ROOT / "share", "connexion-" + hashlib.sha256(name.encode()).hexdigest()[:8]
    # The page of another person stays as long as its link.
    for old in folder.glob("connexion-*.html"):
        if now - old.lstat().st_mtime >= LINK or old.is_symlink():
            old.unlink()  # Only this command writes them.
    # A page is written whole and after its key, so one that is there opens an access. No second key can be made before it ends.
    if open_ := next((path for path in folder.glob(mark + "-*.html") if f'"{site}/' in path.read_text(encoding="utf-8")), None):
        return open_.name
    key = secrets.token_hex(32)
    digest = hashlib.sha256(key.encode()).hexdigest()
    known = next((row for row in every("O02") if row["identityRef"] == name), None)
    if known and known["kind"] != "human":
        sys.exit("This name belongs to a program, not to a person. Nothing was changed.")
    # The rights come first for a known person, so that a refusal leaves no key without them.
    if known and not set(ASKER) <= {action for grant in every("O06", principal=known["id"]) if grant["status"] == "active" and min(grant["expires"], grant.get("revokedAt") or grant["expires"]) > now + LASTS for action in grant["actions"]}:
        call("O07", principal=known["id"], actions=ASKER, ceiling=0, expires=min(now + 365 * 86400, known.get("expires") or now + 365 * 86400))
    page = folder / f"{mark}-{secrets.token_hex(6)}.html"
    try:
        account = call("O03", kind="human", identityRef=name, fingerprint=digest, temporary=True, **(dict(recoverActor=known["id"], revision=known["revision"]) if known else {}))
    except Exception as refusal:
        if known and "already has a key" in str(refusal):
            sys.exit("This person already has a key, or a link of less than ten minutes. Without a key, ask again in ten minutes.")
        raise
    if not known:
        call("O07", principal=account["id"], actions=ASKER, ceiling=0, expires=now + 365 * 86400)
    pending = folder / f".{page.name}"
    pending.write_text(f"""<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta name="referrer" content="no-referrer"><title>Première connexion</title>
<body style="font:1.1rem/1.6 system-ui;max-width:34rem;margin:3rem auto;padding:0 1rem"><h1>OmniScenda</h1><p>Ce lien ouvre votre accès une seule fois, pendant dix minutes.</p>
<p><a href="{site}/welcome/?lang=fr#{key}" rel="noreferrer">Ouvrir mon accès</a></p></body></html>
""", encoding="utf-8")
    pending.chmod(0o644)  # The forge serves this folder behind its own sign-in.
    os.replace(pending, page)
    return page.name


def told(row):
    """A question and what was found, in plain text."""
    found = row.get("question") or {}
    lines = [row["payload"]["text"], f"{row['id']} | {found.get('status', 'not followed')} | {found.get('tokens', 0):,} tokens" + (f" | {found['message']}" if found.get("message") else "")]
    for part in (found.get("answer") or {}).get("paragraphs", []):
        lines.append("  " + part["text"] + " [" + ", ".join(source["title"] for source in part["sources"]) + "]")
    lines += [f"  {point['state']:10} {point['need']}" + (f" ({point['title']})" if point.get("title") else "") for point in found.get("points", [])]
    lines += [f"  {work['status']:10} {'complete ' if work['complete'] else ''}{work['title']} {work['reason']}" for work in found.get("works", [])]
    lines += [f"  proposed {n}. {'complete ' if made['complete'] else ''}{made['title']}: {made['cover']}" for n, made in enumerate(found.get("proposed", []), 1)]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("ask", "complete", "choose", "start", "stop", "status", "resume", "question", "answer", "allow", "invite", "pace", "site"))
    parser.add_argument("titles", nargs="*")
    parser.add_argument("--meaning", help="Which subject one asked title means, when another one bears it")
    parser.add_argument("--site", help="The site where an invited person signs in")
    args = parser.parse_args()
    if args.action == "pace" and (len(args.titles) > 1 or set(args.titles) - {"work", "rest"}):
        parser.error("pace takes work, rest or nothing")
    if args.action == "site" and (len(args.titles) > 1 or set(args.titles) - {"on", "off"}):
        parser.error("site takes on, off or nothing")
    if args.action not in ("pace", "site") and bool(args.titles) != (args.action in ("ask", "complete", "choose", "question", "answer", "allow", "invite")) or args.action == "choose" and len(args.titles) != 2 or args.action == "invite" and len(args.titles) != 1:
        parser.error("ask and complete need titles, question needs words, choose needs a request and an answer, answer and allow need a request, the others take nothing")
    if args.meaning and (args.action != "ask" or len(args.titles) != 1):
        parser.error("--meaning goes with one asked title")
    os.umask(0o077)
    if args.action == "ask":
        prepared()
        for first in range(0, len(args.titles), 24):
            print("asked", ", ".join(row["title"] for row in call("K02", titles=args.titles[first:first + 24], **(dict(meaning=args.meaning) if args.meaning else {}))["items"]))
        print(start())
    elif args.action == "complete":
        for title in args.titles:
            print("asked", call("K02", title=title, complete=True)["items"][0]["title"])
        print(start())
    elif args.action == "choose":
        key, answer = args.titles
        row = next((row for row in call("K01")["items"] if row["id"] == key), None)
        if row is None:
            sys.exit("No such request. Read status.")
        done = call("K04", id=key, revision=row["revision"], **(dict(choice=int(answer)) if answer.isdigit() else dict(meaning=answer)))
        print(done["status"], done["title"])
        print(start())
    elif args.action == "question":
        prepared()
        for text in args.titles:
            print(told(call("A19", text=text, locale="fr")))
        print(start())
    elif args.action == "answer":
        for key in args.titles:
            print(told(call("A21", id=key)))
    elif args.action == "allow":
        key, *numbers = args.titles
        row = call("A21", id=key)["question"]
        if row is None:
            sys.exit("This request is followed by nobody.")
        call("K05", id=key, revision=row["revision"], writings=[int(n) for n in numbers])
        print(told(call("A21", id=key)))
        print(start())
    elif args.action == "invite":
        print("https://share.forge.sowapps.com/omniscenda/" + invite(args.titles[0], args.site))
    elif args.action == "pace":
        print(pace(*args.titles))
    elif args.action == "site":
        print(served(*args.titles))
    elif args.action == "resume":
        # After a cut of the host or of the supervisor. An OS that was stopped on purpose, or never used, rests.
        if HOME.exists() and not RESTS.exists() and not runs():
            print(start())
    else:
        print({"start": start, "stop": stop, "status": status}[args.action]())


if __name__ == "__main__":
    from v1_core import Problem
    try:
        main()
    except (Problem, OSError, ValueError, sp.SubprocessError) as error:
        sys.exit(str(error))
