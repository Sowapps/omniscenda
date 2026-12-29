"""Report drift in the tested Codex Git and GitHub permissions without remote writes."""
from pathlib import Path
import json
import os
import re
import subprocess
import sys

TOOLS = set("""
create_pull_request update_pull_request merge_pull_request
convert_pull_request_to_draft mark_pull_request_ready_for_review
create_issue update_issue add_comment_to_issue update_issue_comment
create_file update_file delete_file
add_review_to_pr update_review_comment reply_to_review_comment
resolve_review_thread unresolve_review_thread
""".split())


def approvals(lines):
    # Inspect only the approval entries written by the CLI. Never print configuration.
    active = None
    result = {}
    for line in lines:
        if line.lstrip().startswith("["):
            active = re.fullmatch(r'\[apps\.(connector_[a-z0-9]+)\.tools\."github\.([a-z_]+)"\]', line.strip())
        elif active and re.fullmatch(r'\s*approval_mode\s*=\s*"approve"\s*', line):
            result.setdefault(active[1],set()).add(active[2])
    return max((available & TOOLS for available in result.values()), key=len, default=set())


def main():
    home = Path(os.environ.get("CODEX_HOME") or Path.home()/".codex")
    with (home/"config.toml").open(encoding="utf-8") as config:
        matched = approvals(config)
    print(f"GitHub MCP saved approvals {len(matched)}/{len(TOOLS)}")
    if matched != TOOLS:
        print("Unconfirmed in the tested format", *sorted(TOOLS-matched))
    # Ask the policy checker about command arguments. No Git operation is executed.
    missing = []
    for operation in "status fetch pull switch branch worktree add diff commit push merge rebase tag log rm mv revert".split():
        result = subprocess.run(["codex","execpolicy","check","--rules",str(home/"rules/default.rules"),
                                 "--","git",operation],capture_output=True,timeout=10)
        if result.returncode or json.loads(result.stdout).get("decision") != "allow":
            missing.append(operation)
    print("Git policy", "unconfirmed for " + " ".join(missing) if missing else "allow for 17 command prefixes")
    print("Local evidence only. No live call, remote grants or future approval guarantee.")
    return int(bool(missing or matched != TOOLS))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError,ValueError,subprocess.SubprocessError):
        sys.exit("Unable to verify the local approval baseline.")
