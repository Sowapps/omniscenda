"""Inspect a pending deployment or relay a verified operator answer to that exact request."""
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys

URL = "https://agents.sowapps.com/omniscenda/deploy"


def request(*options):
    netrc = os.environ.get("OS_DEPLOY_NETRC")
    if not netrc:
        raise ValueError("OS_DEPLOY_NETRC must name the operator-provided access file")
    response = sp.run(["curl", "--disable", "--silent", "--proto", "=https", "--max-time", "40",
                       "--netrc-file", netrc, "--write-out", "\n%{http_code}", *options, URL],
                      capture_output=True, text=True, timeout=60)
    body, _, code = response.stdout.rpartition("\n")
    if response.returncode or not code.startswith("2"):
        raise ValueError("Deployment response uncertain. Check status before any retry.")
    return body


def status():
    row = json.loads(request())
    print({k: row.get(k) for k in ("id", "tag", "commit", "status", "reason", "changed_at")})
    return row


def deliver(identity, tag, commit, words):
    row = status()
    if (row["id"], row["tag"], row["commit"], row["status"]) != (identity, tag, commit, "waiting"):
        raise ValueError("Another request, or it no longer waits. Nothing sent.")
    if not words.strip() or not re.fullmatch(r"v\d+\.\d+\.\d+", tag) or not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("Invalid answer, tag or commit. Nothing sent.")
    request("--data-urlencode", "id=" + identity, "--data-urlencode", "approval=" + words)
    result = status()
    if (result.get("id"), result.get("tag"), result.get("commit")) != (identity, tag, commit):
        raise ValueError("Another request shown. Verify delivery before any retry.")
    if result.get("status") not in {"approved", "deploying", "running", "deployed", "done"}:
        raise ValueError("Approval not confirmed. Verify delivery before any retry.")


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--status"]:
            status()
        elif len(sys.argv) == 5:
            deliver(*sys.argv[1:4], Path(sys.argv[4]).read_text().strip())
        else:
            sys.exit("Expected --status or ID TAG COMMIT APPROVAL_FILE")
    except (ValueError, OSError, KeyError, sp.SubprocessError) as error:
        sys.exit(str(error))
