"""Prepare a resolution for the one-shot client, or ask the operator about one release."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[3]


def contact(client):
    result = sp.run([*client, "check"], capture_output=True, text=True, timeout=30)
    match = re.search(r"paired contact ([0-9a-f-]{36})", result.stdout)
    if result.returncode or not match:
        raise ValueError("No verified operator route")
    return str(uuid.UUID(match[1]))


def question(tag, summary):
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag) or not 0 < len(summary.strip()) <= 1500:
        raise ValueError("Expected a stable tag and a short summary")
    version = tag[1:]
    major, minor, patch = map(int, version.split("."))
    number = major * 1000 + minor * 10 + patch
    if not 0 < number <= 9999 or minor >= 100 or patch >= 10:
        raise ValueError("Release outside the action numbering range")
    return dict(text=f"**Demande de MEP · OmniScenda {version}**\n\n{summary.strip()}",
                form=[dict(id="action", label=f"MEP d'OmniScenda {version}", kind="single", required=True,
                           options=[f"Mettre en production la {version}"], action=dict(key="os-mep", version=number))])


def expiry(minutes):
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


def prepare(folder, recipient, message, resolution):
    if resolution not in ("handled", "closed"):
        raise ValueError("Unknown resolution")
    message = str(uuid.UUID(message))
    if folder.resolve() != folder:
        raise ValueError("Indirect output folder")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=folder, prefix="resolve-", suffix=".json", delete=False) as out:
        json.dump(dict(tool="sohub_resolve", arguments=dict(contact=recipient, request=str(uuid.uuid4()),
                  expires_at=expiry(4), message_id=message, resolution=resolution)), out)
        return Path(out.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", type=Path, default=ROOT.parent / "sohub/scripts/dev/agent.py")
    modes = parser.add_subparsers(dest="action", required=True)
    ask = modes.add_parser("ask")
    ask.add_argument("tag")
    ask.add_argument("summary", type=Path)
    ask.add_argument("request", type=uuid.UUID, help="Reuse the approved request identifier on retry")
    close = modes.add_parser("resolve")
    close.add_argument("resolution", choices=["handled", "closed"])
    close.add_argument("message", type=uuid.UUID)
    args = parser.parse_args()
    client = [sys.executable, "-IB", str(args.client)]
    recipient = contact(client)
    if args.action == "resolve":
        print(prepare(ROOT / "local/state/mcp-input", recipient, str(args.message), args.resolution))
        return 0
    body = question(args.tag, args.summary.read_text())
    return sp.run([*client, "question", recipient, str(args.request), expiry(1200)],
                  input=json.dumps(body, ensure_ascii=False), text=True, timeout=60).returncode


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, sp.SubprocessError) as error:
        sys.exit(str(error))
