"""Maintain the private V1 feedback journal from the instance owner account."""

import argparse
import json
import os
from pathlib import Path
import re
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_path import instance_path
from v1_core import Problem
import v1_feedback as feedback
from v1_runner import LocalAPI


GROUP_KEY = re.compile(r"feedback-[0-9a-f]{32}")
DIMENSIONS = {
    "role": feedback.ROLES,
    "outcome": feedback.OUTCOMES,
    "category": feedback.CATEGORIES,
    "severity": feedback.SEVERITIES,
}
AGGREGATES = ("count", "first_seen", "last_seen")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse errors can contain arbitrary input, including a pasted key.
        self.print_usage(sys.stderr)
        self.exit(2, "Invalid command or arguments. Use --help.\n")


def arguments(argv):
    parser = Parser(prog="v1_feedback_cli.py", allow_abbrev=False, description=__doc__)
    parser.add_argument("--home", required=True, metavar="PATH", help="Absolute private instance path.")
    commands = parser.add_subparsers(dest="command", required=True)
    criteria = " ".join(f"{field.capitalize()} values are {', '.join(values)}."
                        for field, values in DIMENSIONS.items())
    commands.add_parser(
        "summary", allow_abbrev=False, help="Show retained groups as JSON (instance owner).",
        description="Count distinct retained attempts per exact role, outcome, category and severity. "
                    "Show the first and last occurrence and the closure time in Unix seconds.",
        epilog=criteria,
    )
    resolve = commands.add_parser(
        "resolve", allow_abbrev=False, help="Close a group (founder).",
        description="Close an open group. Repeating the operation while it is closed is a no-op.",
    )
    resolve.add_argument("group", metavar="GROUP", help="Group key from the summary.")
    purge = commands.add_parser(
        "purge", allow_abbrev=False, help="Purge resolved occurrences (founder).",
        description=f"Remove up to {feedback.PURGE_LIMIT} occurrences from groups closed before the cutoff.",
    )
    purge.add_argument("--older-than", type=int, required=True, metavar="UNIX_SECONDS",
                       help="Include groups closed strictly before this cutoff.")
    for command in (resolve, purge):
        command.add_argument("--key-file", type=Path, required=True, metavar="PATH",
                             help="Absolute path to the owner-only founder key file.")
    args = parser.parse_args(argv)
    if args.command == "resolve" and not GROUP_KEY.fullmatch(args.group):
        resolve.error("Invalid group key.")
    if args.command == "purge" and not 0 <= args.older_than < 2**63:
        purge.error("Invalid cutoff.")
    return args


def summary(home):
    groups = []
    for group in feedback.summary(home):
        if (not isinstance(group["key"], str) or not GROUP_KEY.fullmatch(group["key"])
                or any(group[field] not in values for field, values in DIMENSIONS.items())
                or any(type(group[field]) is not int for field in AGGREGATES)
                or (group["resolved_at"] is not None and type(group["resolved_at"]) is not int)):
            raise ValueError("Invalid journal metadata.")
        groups.append({field: group[field] for field in ("key", *DIMENSIONS, *AGGREGATES, "resolved_at")})
    return {"groups": groups}


def fail(message):
    print(message, file=sys.stderr)
    return 1


def main(argv=None):
    args = arguments(argv)
    try:
        home = instance_path(args.home)
        info = home.stat()
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise PermissionError
    except (OSError, ValueError):
        return fail("An owner-only private instance is required.")

    if args.command != "summary":
        try:
            actor = LocalAPI(home, args.key_file)("O01", {})
        except (Problem, OSError, ValueError, KeyError, TypeError, sqlite3.Error):
            return fail("Founder authentication failed.")
        if actor.get("founder") is not True or actor.get("id") != "founder":
            return fail("Founder authentication failed.")

    try:
        if args.command == "summary":
            result = summary(home)
        elif args.command == "resolve":
            result = {"changed": feedback.resolve(home, args.group)}
        else:
            result = {"removed": feedback.purge(home, args.older_than)}
    except (OSError, ValueError, sqlite3.Error, IndexError):
        return fail("Feedback journal unavailable or invalid.")
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
