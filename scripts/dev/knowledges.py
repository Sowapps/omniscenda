"""Ask OS on the forge for knowledges, and see what it does. OS writes, reads, publishes, links and sends by itself.

python3 -IB scripts/dev/knowledges.py ask "Title" ["Other"] [--meaning WORDS] | complete "Title" ["Other"] | choose REQUEST NUMBER-OR-WORDS | start | stop | status
python3 -IB scripts/dev/knowledges.py diagnose [TITLE-OR-REQUEST ...]
python3 -IB scripts/dev/knowledges.py stats [--days N] [--csv]
python3 -IB scripts/dev/knowledges.py settings [--provider codex|claude|inherit --writers 1|2|3]
python3 -IB scripts/dev/knowledges.py campaign verify|measure NAME
python3 -IB scripts/dev/knowledges.py pace [work | rest]
python3 -IB scripts/dev/knowledges.py question "A real question?" ["Another?"] | answer REQUEST | allow REQUEST [NUMBER ...]
python3 -IB scripts/dev/knowledges.py invite NAME --site https://SITE
`ask` adds titles to the queue of OS and starts it when it rests. `complete` asks for more text in published ones. `choose` tells OS which
subject a title means: `status` shows the request and its numbered meanings. `start` changes nothing when OS already runs.
`stop` cuts the writings where they stand and reports the final sending. Unconfirmed transfers are checked at the next start.
`pace` tells how many titles OS writes at once: one while the supervisor works, as many as the host carries after 30 minutes without any activity. OS looks at the
time of the conversation file of the holder. `work` declares an activity, for 90 minutes when there is no such file, and `rest` ends it at once.
`question` asks in plain words. OS answers from the published knowledges, and writes or completes what is missing. `answer` shows where it stands.
`allow` starts the writings chosen among those that `answer` proposes, or none.
`invite` opens an account that asks questions and launches writings. It leaves a page in share/, behind the sign-in of the forge, with a link that
works once for ten minutes. It prints the address of that page and never the link. Run it again for a new link while no key was made.
"""
import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import secrets
import signal
import subprocess as sp
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "app"
PLACE = APP / "var/forge-os"
HOME = PLACE / "instance"
RESTS = PLACE / "stopped"
SETTINGS = ROOT / "local/state/acquisition-watch/writers.json"
DEFAULT_SETTINGS = {"provider":"inherit", "writers":3}
sys.path.insert(0, str(APP / "bin"))
sys.path.insert(0, str(ROOT / "scripts/dev/agents"))
sys.path.insert(0, str(ROOT / "scripts/dev"))
from capacity import locked


def git(*args):
    return sp.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True, timeout=30).stdout.strip()


def writer_settings():
    """Only explicit operator preferences persist. Invalid state may never increase concurrency."""
    if SETTINGS.is_symlink():
        raise ValueError("Invalid FORGE writer settings link")
    try:
        value = json.loads(SETTINGS.read_bytes())
    except FileNotFoundError:
        return DEFAULT_SETTINGS.copy()
    if (not isinstance(value, dict) or set(value) != set(DEFAULT_SETTINGS)
            or type(value["writers"]) is not int or value["writers"] not in (1, 2, 3)
            or value["provider"] not in ("codex", "claude", "inherit")):
        raise ValueError("Invalid FORGE writer settings")
    return value


def settings(args):
    parser = argparse.ArgumentParser(description="Configure future FORGE writer launches without restarting OS")
    parser.add_argument("--provider", choices=("codex", "claude", "inherit"))
    parser.add_argument("--writers", type=int, choices=(1,2,3))
    values = vars(parser.parse_args(args))
    if any(v is not None for v in values.values()):
        from knowledge_exchange import write
        with transition():
            saved = writer_settings()
            wanted = saved | {k:v for k,v in values.items() if v is not None}
            if saved != wanted:
                SETTINGS.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
                write(SETTINGS, json.dumps(wanted).encode())
    return {"nextLaunch":writer_settings(), "effectiveWriters":int(writer_environment()["OS_WRITER_LIMIT"])}


def writer_environment():
    settings = writer_settings()
    inherited = int(os.environ.get("OS_WRITER_LIMIT") or 0)
    if inherited < 0:
        raise ValueError("Invalid inherited writer limit")
    limit = min(inherited, settings["writers"]) if inherited else settings["writers"]
    env = dict(os.environ, OS_WRITER_LIMIT=str(limit))
    if settings["provider"] != "inherit":
        from study_run import CLIENT
        from acquire import CLIENTS
        for key in CLIENT:
            env.pop(key, None)
        env.update(CLIENTS[settings["provider"]])
    return env


def environment():
    """Only the exchange of the service reads the address of the branch. The texts are signed like every commit of this checkout."""
    return dict(writer_environment(), OS_PRIVATE_HOME=str(HOME), OS_KNOWLEDGE_HOME=str(APP / "var/knowledge"), OS_KNOWLEDGE_ORIGIN="forge", OS_KNOWLEDGE_REMOTE=git("remote", "get-url", "origin"),
                OS_KNOWLEDGE_AUTHOR_NAME=git("config", "user.name"), OS_KNOWLEDGE_AUTHOR_EMAIL=git("config", "user.email"))


def prepared():
    if not HOME.exists():
        import install
        PLACE.mkdir(mode=0o700, parents=True, exist_ok=True)
        install.initialize(install.preflight(), HOME)


def writer_locked():
    return locked(HOME / "knowledge-write.lock")


def runs():
    """A manual measurement holds the write lock and the stop marker, never the service PID."""
    return writer_locked() and not locked(RESTS)


def call(op, **data):
    from v1_api import run
    return run(dict(op=op, key=(HOME / "keys/founder.key").read_text().strip(), home=str(HOME), body=json.dumps(data), path={}, public=False, cli=True, token=secrets.token_hex(12)))


@contextmanager
def paused():
    """Keep the operator's stop marker in place while checking or lifting the pause."""
    if not RESTS.is_file() or RESTS.is_symlink():
        raise SystemExit("A confirmed acquisition pause is required.")
    with RESTS.open("rb") as marker:
        try:
            fcntl.flock(marker, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("The acquisition pause is in use.") from None
        if not os.path.samestat(RESTS.lstat(), os.fstat(marker.fileno())):
            raise SystemExit("The acquisition pause changed.")
        yield


@contextmanager
def transition():
    """Serialize start and stop even while the stop marker is created or removed."""
    PLACE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (PLACE / "service-control.lock").open("a") as control:
        fcntl.flock(control, fcntl.LOCK_EX)
        yield


def start(*, automatic=False, recovery=None):
    if automatic and not HOME.exists():
        return None
    with transition():
        if automatic and (RESTS.exists() or runs()):
            return None
        if recovery is not None:
            if not automatic:
                raise ValueError("Recovery requires automatic start")
            return recovery(launch_service)
        prepared()
        if RESTS.exists():
            with paused():
                return launch_service(resuming=True)
        return launch_service()


def role_owner():
    """The unique local PID holding both FORGE locks, independent of the PID receipt."""
    try:
        roles = [(HOME / f"knowledge-{role}.lock").stat() for role in ("write", "exchange")]
    except FileNotFoundError:
        return None
    needed = {(os.major(s.st_dev), os.minor(s.st_dev), s.st_ino) for s in roles}
    owners = set()
    for line in Path("/proc/locks").read_text().splitlines():
        fields = line.split()
        if fields[1:4] == ["FLOCK", "ADVISORY", "WRITE"]:
            major, minor, inode = fields[5].split(":")
            key = int(major, 16), int(minor, 16), int(inode)
            if key in needed:
                needed.remove(key)
                owners.add(int(fields[4]))
    if not needed and len(owners) == 1:
        owner = owners.pop()
        return owner if owner > 0 else None
    return None


def holds_roles(pid):
    return role_owner() == pid


def launch_service(*, resuming=False):
    pace()
    if writer_locked():
        if resuming:
            raise SystemExit("Another writer holds the lock. The pause remains in place.")
        return "OS already runs"
    with open(PLACE / "service.log", "a") as log:
        service = sp.Popen([sys.executable, "-IB", str(APP / "bin/knowledge_service.py"), "both",
                            "--confirm-start", "--pause-marker", str(RESTS)],
                           cwd=APP, env=environment(), stdin=sp.PIPE, stdout=log, stderr=sp.STDOUT, start_new_session=True)
    try:
        for _ in range(50):
            if service.poll() is not None:
                break
            if holds_roles(service.pid) and service.poll() is None:
                (PLACE / "service.pid").write_text(str(service.pid))
                # The worker waits for EOF. Until this byte is in the pipe a lost
                # launcher must leave the manual pause in force.
                service.stdin.write(b"1")
                service.stdin.flush()
                if resuming:
                    RESTS.unlink()
                service.stdin.close()
                return "OS started"
            time.sleep(.1)
    except BaseException:
        if resuming:
            RESTS.touch()
        service.terminate()
        raise
    finally:
        if not service.stdin.closed:
            service.stdin.close()
    if service.poll() is None:
        service.terminate()
    sys.exit("OS did not start. Read " + str(PLACE / "service.log"))


def stop_report(pid):
    from v1_titles import last_sign
    row = last_sign(HOME)
    result = row.get("exchange", {}).get("publication") if row.get("stopped") and str(row.get("pid")) == pid else None
    return "OS stopped | " + (result or "publication status unknown")


def stop():
    with transition():
        return stop_locked()


def stop_locked():
    RESTS.touch()
    recorded = PLACE / "service.pid"
    if not runs():
        return stop_report(recorded.read_text().strip()) if recorded.exists() else "OS rests"
    # The launching command may have died before or during the PID receipt write.
    # Only signal the verified role owner, never an old or reused PID.
    pid = role_owner()
    if pid is None:
        sys.exit("Pause requested. Cannot verify both OS locks in this PID namespace.")
    handle = os.pidfd_open(pid)
    try:
        args = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        if os.fsencode(APP / "bin/knowledge_service.py") not in args or not holds_roles(pid):
            sys.exit("Cannot confirm the OS service. Nothing was stopped.")
        signal.pidfd_send_signal(handle, signal.SIGTERM)
    finally:
        os.close(handle)
    for _ in range(900):
        if not runs():
            return stop_report(str(pid))
        time.sleep(.1)
    sys.exit("OS is still closing, publication unconfirmed")


def conversation():
    """The file that the client of the supervisor changes at each message and each action, or None."""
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


ASKER = ["A19", "A20", "A21", "A22", "K01", "K02", "K03", "K04", "K05"]


def invite(name, site):
    """An account for a person, with a key of ten minutes. Only the digest of that key is kept."""
    import hashlib
    if not site or not site.startswith("https://") or "/" in site.removeprefix("https://"):
        sys.exit("Give --site https://NAME, without a path")
    prepared()
    key = secrets.token_hex(32)
    digest = hashlib.sha256(key.encode()).hexdigest()
    known = next((row for row in call("O02", limit=100)["items"] if row["identityRef"] == name), None)
    account = call("O03", kind="human", identityRef=name, fingerprint=digest, temporary=True, **(dict(recoverActor=known["id"], revision=known["revision"]) if known else {}))
    if not known:
        call("O07", principal=account["id"], actions=ASKER, ceiling=0, expires=int(time.time()) + 365 * 86400)
    folder = ROOT / "share"
    for old in folder.glob("connexion-*.html"):
        old.unlink()  # Only this command writes them. A former link is dead or replaced.
    page = folder / f"connexion-{secrets.token_hex(6)}.html"
    page.write_text(f"""<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta name="referrer" content="no-referrer"><title>Première connexion</title>
<body style="font:1.1rem/1.6 system-ui;max-width:34rem;margin:3rem auto;padding:0 1rem"><h1>OmniScenda</h1><p>Ce lien ouvre votre accès une seule fois, pendant dix minutes.</p>
<p><a href="{site}/welcome/?lang=fr#{key}" rel="noreferrer">Ouvrir mon accès</a></p></body></html>
""", encoding="utf-8")
    page.chmod(0o644)  # The forge serves this folder behind its own sign-in.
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
    if sys.argv[1:2] == ["settings"]:
        os.umask(0o077)
        print(json.dumps(settings(sys.argv[2:])))
        return
    if sys.argv[1:2] == ["campaign"]:
        import v1_titles
        from knowledge_service import Service
        import title_campaign
        parser = argparse.ArgumentParser(description="Manage one bounded OS title campaign")
        parser.add_argument("operation", choices=("submit","report","verify","measure"))
        parser.add_argument("value", help="JSON file for submit, campaign name for report")
        args = parser.parse_args(sys.argv[2:])
        os.environ.update(environment())
        payload = args.value
        if args.operation == "submit":
            payload = json.loads(Path(payload).read_text())
            with transition():
                sign = v1_titles.last_sign(HOME)
                if (RESTS.exists() or not runs() or sign.get("stopped") or sign.get("campaignVersion") != 1
                        or not (0 <= time.time()-sign.get("seen",0) < v1_titles.SILENT)
                        or not holds_roles(sign.get("pid"))):
                    sys.exit("Campaign not submitted. Start the intended OS service first.")
                result = title_campaign.command(Service(HOME),args.operation,payload)
        elif args.operation in ("verify","measure"):
            from campaign_receipts import verify
            result = verify(PLACE, title_campaign.command(Service(HOME),"report",payload))
            if args.operation == "measure":
                from knowledge_stats import campaign_measures
                result = campaign_measures(result, HOME, int(time.time()))
        else:
            result = title_campaign.command(Service(HOME),args.operation,payload)
        print(json.dumps(result,ensure_ascii=False))
        return
    if sys.argv[1:2] == ["stats"]:
        from knowledge_stats import main as stats
        return stats(sys.argv[2:])
    if sys.argv[1:2] == ["diagnose"]:
        from acquisition_report import report
        print(json.dumps(report(PLACE, call("K01"), sys.argv[2:]), ensure_ascii=False))
        return
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("ask", "complete", "choose", "start", "stop", "status", "resume", "question", "answer", "allow", "invite", "pace"))
    parser.add_argument("titles", nargs="*")
    parser.add_argument("--meaning", help="Which subject one asked title means, when another one bears it")
    parser.add_argument("--site", help="The site where an invited person signs in")
    args = parser.parse_args()
    if args.action == "pace" and (len(args.titles) > 1 or set(args.titles) - {"work", "rest"}):
        parser.error("pace takes work, rest or nothing")
    if args.action != "pace" and bool(args.titles) != (args.action in ("ask", "complete", "choose", "question", "answer", "allow", "invite")) or args.action == "choose" and len(args.titles) != 2 or args.action == "invite" and len(args.titles) != 1:
        parser.error("ask and complete need titles, question needs words, choose needs a request and an answer, answer and allow need a request, the others take nothing")
    if args.meaning and (args.action != "ask" or len(args.titles) != 1):
        parser.error("--meaning goes with one asked title")
    os.umask(0o077)
    if args.action in ("ask","complete","choose","question","answer","allow","status"):
        os.environ.update(environment())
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
    elif args.action == "resume":
        # After a cut of the host or of the supervisor. An OS that was stopped on purpose, or never used, rests.
        outcome = start(automatic=True)
        if outcome:
            print(outcome)
    else:
        print({"start": start, "stop": stop, "status": status}[args.action]())


if __name__ == "__main__":
    from v1_core import Problem
    try:
        main()
    except (Problem, OSError, ValueError, sp.SubprocessError) as error:
        sys.exit(str(error))
