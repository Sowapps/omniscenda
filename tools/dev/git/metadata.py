#!/usr/bin/env python3
"""Check the Git message and identities without echoing rejected data."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unicodedata


AI = r"(?:openai|chatgpt|codex|gpt(?:[- ]?\d[\w.-]*)?|claude(?:[- ]?code)?|anthropic|copilot|gemini|cursor|windsurf|devin|aider|cline|deepseek|grok|mistral|qwen|llama|amazon[- ]?q)"
RULES = {
    "co-authorship trailer": r"(?m)^[\s>*-]*co[\s_-]*authored[\s_-]*by\s*[:=]",
    "session field": r"(?m)^[\s>*-]*(?:(?:claude|codex|chatgpt|openai|agent|conversation)[\s_-]*)?(?:session(?:[\s_-]*(?:id|url|link))?|conversation[\s_-]*id|thread[\s_-]*id)\s*[:=]",
    "session link": r"(?:chatgpt\.com|chat\.openai\.com|claude\.ai|claude\.com|(?:platform|developers)\.openai\.com)(?:/[^\s<>]*)?/(?:c|s|chat|share|session(?:s)?|thread(?:s)?|task(?:s)?|agent(?:s)?|code)/[^\s<>]+",
    "session identifier": r"\b(?:[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}|(?:thread|sess(?:ion)?|conv|task)_[a-z0-9_-]{8,})\b",
    "AI attribution": (
        rf"\b(?:generated|written|created|reviewed|assisted|authored|implemented|powered|"
        rf"made|pair[ -]programmed|rédigé\w*|généré\w*|relu\w*|assisté\w*|écrit\w*|"
        rf"créé\w*|produit\w*)[\s_-]+(?:with|by|par|avec)\s*[:=]?\s*"
        rf"(?:[\[\x60*_]+\s*)?(?:{AI}|(?:an? |une? )?(?:ai|ia)(?:[ -]assistant(?:e)?)?)\b"
        rf"|(?m:^[\s>*-]*(?:ai|ia)[\s_-]*(?:assisted|generated|author|attribution)"
        rf"(?:[\s_-]*by)?\s*[:=])"
        rf"|(?m:^[\s>*-]*(?:(?:signed[\s_-]*off|reviewed|acked|tested|reported|"
        rf"suggested|assisted|generated|written|authored)[\s_-]*by|author|committer|"
        rf"assistant|agent)\s*[:=][^\n]*\b{AI}\b)"
        r"|[\w.+-]+@(?:[\w-]+\.)*(?:openai\.com|anthropic\.com|claude\.ai|chatgpt\.com)\b"
    ),
}
IDENTITY = re.compile(rb"(.+ <[^<>\n]+>) -?\d+ [+-]\d{4}")


def git(*args):
    return subprocess.check_output(
        ["git", "--no-replace-objects", *args],
        env={**os.environ, "GIT_NO_REPLACE_OBJECTS": "1"},
    )


def allowed_identities(path):
    policy = json.loads(path.read_text(encoding="utf-8"))
    roles = {"author", "committer"}
    if not isinstance(policy, dict) or set(policy) != roles:
        raise ValueError("configure both author and committer roles")
    for identities in policy.values():
        if not isinstance(identities, list) or not identities:
            raise ValueError("identity list missing or empty")
        for identity in identities:
            if not isinstance(identity, str) or not re.fullmatch(r"[^<>\r\n\x00]+ <[^<>\s]+>", identity):
                raise ValueError("expected identity format: Name <email>")
    return {role: set(values) for role, values in policy.items()}


def findings(message):
    canonical = unicodedata.normalize("NFKC", message).casefold()
    canonical = "".join(c for c in canonical if unicodedata.category(c) != "Cf")
    problems = [label for label, pattern in RULES.items() if re.search(pattern, canonical)]
    if "\x00" in message:
        problems.append("NUL byte")
    return problems


def check_identity(payload, role, allowed):
    match = IDENTITY.fullmatch(payload)
    if not match:
        return f"format {role}"
    identity = match[1].decode("utf-8")
    if identity not in allowed[role]:
        return f"{role} identity is not on the allowlist"
    if re.search(rf"\b{AI}\b", identity, re.I) or findings(identity):
        return f"prohibited {role} metadata"
    return None


def hook(message, allowed):
    problems = findings(message.read_text(encoding="utf-8"))
    for role in sorted(allowed):
        reason = check_identity(git("var", f"GIT_{role.upper()}_IDENT").rstrip(b"\n"), role, allowed)
        if reason:
            problems.append(reason)
    if problems:
        print("Commit rejected — " + ", ".join(problems), file=sys.stderr)
    return int(bool(problems))


def history(refs, allowed, limit, since=None):
    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        print("Shallow checkout: only locally available commits are checked.")
    if git("for-each-ref", "--format=%(refname)", "refs/replace").strip():
        raise ValueError("replacement refs present")
    grafts = Path(git("rev-parse", "--git-path", "info/grafts").decode().strip())
    if grafts.exists() or os.environ.get("GIT_GRAFT_FILE"):
        raise ValueError("Git grafts present or configured")
    heads = []
    for ref in refs:
        sha = git("rev-parse", "--verify", "--end-of-options", ref).decode().strip()
        if git("cat-file", "-t", sha).strip() != b"commit":
            raise ValueError("the check accepts only commit objects")
        heads.append(sha)
    if since is not None:
        baseline = git("rev-parse", "--verify", "--end-of-options", since + "^{commit}").decode().strip()
        for head in heads:
            git("merge-base", "--is-ancestor", baseline, head)
        heads.append("^" + baseline)
    commits = git("rev-list", *heads, "--").decode().splitlines()
    if not commits:
        raise ValueError("no commits to check")
    failed = 0
    for sha in commits:
        raw = git("cat-file", "commit", sha)
        headers, separator, message = raw.partition(b"\n\n")
        problems = findings(message.decode("utf-8")) if separator else ["unreadable message"]
        if b"\x00" in raw:
            problems.append("NUL byte")
        # Also inspect free-form metadata in additional headers.
        problems.extend(findings(headers.decode("utf-8")))
        for role in sorted(allowed):
            prefix = role.encode() + b" "
            names = [line[len(prefix):] for line in headers.split(b"\n") if line.startswith(prefix)]
            reason = check_identity(names[0], role, allowed) if len(names) == 1 else f"missing or duplicate {role} field"
            if reason:
                problems.append(reason)
        if problems:
            failed += 1
            if failed <= limit:
                print(f"{sha} — {', '.join(dict.fromkeys(problems))}")
    print(f"{len(commits)} commits, {failed} rejected, {max(0, failed - limit)} diagnostics omitted")
    return int(bool(failed))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identities", "--identites", type=Path, required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("message").add_argument("file", type=Path)
    final = commands.add_parser("history", aliases=["historique"])
    final.add_argument("--since", "--depuis", help="exclude this base and its ancestors (incremental checking only)")
    final.add_argument("--limit", "--limite", type=int, default=15)
    final.add_argument("refs", nargs="+")
    args = parser.parse_args()
    try:
        allowed = allowed_identities(args.identities)
        if args.command == "message":
            return hook(args.file, allowed)
        if args.limit < 0:
            raise ValueError("negative limit")
        return history(args.refs, allowed, args.limit, args.since)
    except (OSError, UnicodeError, json.JSONDecodeError, subprocess.CalledProcessError):
        print("Check unavailable — check the local policy, Git, and UTF-8 encoding.", file=sys.stderr)
        return 2
    except ValueError as error:
        print(f"Check unavailable — {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
