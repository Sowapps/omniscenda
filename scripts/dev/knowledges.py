"""Ask OS on the forge for knowledges, and see what it does. OS writes, reads, publishes, links and sends by itself.

python3 -IB scripts/dev/knowledges.py ask "Title" ["Other"] [--meaning WORDS] | complete "Title" ["Other"] | choose REQUEST NUMBER-OR-WORDS | start | stop | status
python3 -IB scripts/dev/knowledges.py question "A real question?" ["Another?"] | answer REQUEST | allow REQUEST [NUMBER ...]
`ask` adds titles to the queue of OS and starts it when it rests. `complete` asks for more text in published ones. `choose` tells OS which
subject a title means: `status` shows the request and its numbered meanings. `start` changes nothing when OS already runs.
`stop` cuts the writings where they stand. They go on at the next start.
`question` asks in plain words. OS answers from the published knowledges, and writes or completes what is missing. `answer` shows where it stands.
`allow` starts the writings chosen among those that `answer` proposes, or none.
"""
import argparse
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


def status():
    if not HOME.exists():
        return "OS was never started here"
    data = call("K01")
    lines = [f"OS {'runs' if runs() else 'rests'} | model {data['service']['model']} {data['service']['blockers'] or ''} | exchange {json.dumps(data['service']['exchange'])}"]
    for row in data["items"]:
        when = time.strftime("%H:%M", time.localtime(row["updated"] if row["status"] not in ("queued",) else row["at"]))
        lines.append(f"{row['status']:9} {when} {row['title']}" + (f" | {row['seconds']} s, {row['tokens']:,} tokens" if row.get("tokens") else "") + (f" | {row['reason']}" if row.get("reason") else ""))
        if row["status"] == "choice":
            lines.append("          " + row["id"])
            lines += [f"          {n}. " + ("keep it as it is" if choice.get("keep") else f"{choice['title']} [{choice['place']}]: {choice['meaning']}" if row.get("about") else choice["meaning"])
                      for n, choice in enumerate(row["choices"], 1)]
    return "\n".join(lines)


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
    parser.add_argument("action", choices=("ask", "complete", "choose", "start", "stop", "status", "resume", "question", "answer", "allow"))
    parser.add_argument("titles", nargs="*")
    parser.add_argument("--meaning", help="Which subject one asked title means, when another one bears it")
    args = parser.parse_args()
    if bool(args.titles) != (args.action in ("ask", "complete", "choose", "question", "answer", "allow")) or args.action == "choose" and len(args.titles) != 2:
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
