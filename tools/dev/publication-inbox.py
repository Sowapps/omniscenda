"""Consume independently receipted, single-article OS exports on FORGE."""
import argparse
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import runpy
import stat
import subprocess
import sys
import time
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
BATCH = runpy.run_path(str(HERE / "publication-batch.py"))
SOURCE = runpy.run_path(str(HERE / "publication-source.py"))
from repository import atomic_write, sync_directory

D = SOURCE["D"]
require, decode, encode, sha = (D[key] for key in ("require", "decode", "encode", "sha"))
read_private = SOURCE["read_private"]
GROUP = "catalogue/non-classe"


class Expired(ValueError):
    pass


class InboxHandoff(SOURCE["Handoff"]):
    def _check_time(self):
        try:
            super()._check_time()
        except ValueError:
            if self._expires <= time.time():
                raise Expired("Handoff expired.") from None
            raise


def private_names(path):
    with SOURCE["open_directory"](path) as directory:
        info = os.fstat(directory)
        require(info.st_uid == os.geteuid() and not info.st_mode & 0o077,
                "Use owner-only inbox and receipt directories.")
        return {name for name in os.listdir(directory) if name.endswith(".json")}


def receipt_data(raw, article, source):
    require(len(raw) <= 1024, "Receipt exceeds the size limit.")
    receipt = decode(raw)
    require(isinstance(receipt, dict) and receipt.keys() == {"article", "source", "sha256"}
            and receipt["article"] == article and receipt["source"] == source
            and D["matches"](D["HASH"], receipt["sha256"]), "Invalid receipt identity, source or digest.")
    return receipt


def branch_name(receipt):
    # The reviewed base is pinned in the journal. Changing it cannot mint a
    # new branch for the same receipt. Leave room for batch generation suffixes.
    return "feat/inbox-" + sha(encode(receipt))[:48]


def validated(path, receipt):
    instance = InboxHandoff(path, receipt["sha256"], receipt["source"])
    require(instance.projection()["localArticleIds"] == [receipt["article"]],
            "Handoff must contain exactly the article named in the receipt.")
    return instance


def check_directory(path, forbidden):
    with SOURCE["open_directory"](path) as directory:
        info = os.fstat(directory)
        require(info.st_uid == os.geteuid() and not info.st_mode & forbidden, "Unsafe batch evidence directory.")


def preserve(path, raw):
    if not os.path.lexists(path):
        atomic_write(path, raw, replace=True)
    require(read_private(path) == raw, "Private evidence changed.")


def deliver(root, base, packet, receipt, raw_receipt):
    article = receipt["article"]
    branch = branch_name(receipt)
    folder = BATCH["delivery_folder"](root, branch)
    saved_packet, saved_receipt = folder / "handoff.json", folder / "receipt.json"
    with BATCH["writer"](root):
        batch = BATCH["Batch"](root, SimpleNamespace(home=saved_packet), branch, base, [article], GROUP,
                               binding={key: receipt[key] for key in ("source", "sha256")})
        if os.path.lexists(folder.parent):
            check_directory(folder.parent, 0o022)
        if os.path.lexists(folder):
            check_directory(folder, 0o077)
        if os.path.lexists(batch.path):
            state = decode(read_private(batch.path))
            require(state["scope"] == batch.scope, "Batch scope changed.")
            require(receipt_data(read_private(saved_receipt), article, receipt["source"]) == receipt
                    and sha(read_private(saved_packet)) == receipt["sha256"], "Private evidence changed.")
            if packet is not None:
                require(sha(read_private(packet)) == receipt["sha256"], "Handoff SHA-256 mismatch.")
            if state["sending"] or state["confirmed"]:
                remote = BATCH["tips"](root, state["branch"])[1]
                BATCH["confirm"](batch.path, state, remote)
                if state["confirmed"] and not state["sending"]:
                    return dict(status="already-confirmed", branch=state["branch"], confirmed=state["confirmed"])
        require(packet is not None, "Missing handoff file.")
        raw = read_private(packet)
        require(sha(raw) == receipt["sha256"], "Handoff SHA-256 mismatch.")
        validated(packet, receipt)
        folder.parent.mkdir(mode=0o700, exist_ok=True)
        folder.mkdir(mode=0o700, exist_ok=True)
        sync_directory(root)
        sync_directory(folder.parent)
        preserve(saved_packet, raw)
        if not os.path.lexists(saved_receipt):
            preserve(saved_receipt, raw_receipt)
        require(receipt_data(read_private(saved_receipt), article, receipt["source"]) == receipt,
                "Private evidence changed.")
        batch.instance = validated(saved_packet, receipt)
        # Hold the common writer lock across evidence, reconciliation and the
        # same zero-watch batch operation used by the supervised CLI.
        batch.start()
        with redirect_stdout(StringIO()):
            result = batch.supervise(0)
        if result["conflicts"]:
            return dict(status="blocked", **result)
        status = "confirmed" if result["confirmed"] else "no-change"
        return dict(status=status, **result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inbox", required=True, type=Path)
    parser.add_argument("--receipts", required=True, type=Path)
    parser.add_argument("--source", required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--root", type=Path, default=HERE.parents[1])
    parser.add_argument("--run", action="store_true", help="Deliver through the configured Git origin.")
    args = parser.parse_args()
    require(BATCH["COMMIT"].fullmatch(args.base), "Specify a full reviewed base.")
    try:
        SOURCE["H"]["identifier"](args.source)
    except SOURCE["H"]["Problem"]:
        raise ValueError("Invalid source identifier.") from None

    inbox, receipts = args.inbox.absolute(), args.receipts.absolute()
    packets, proofs = private_names(inbox), private_names(receipts)
    require(not inbox.samefile(receipts), "Use distinct inbox and receipt directories.")
    root = args.root.resolve()
    if args.run:
        require(os.fsdecode(BATCH["git"](root, "rev-parse", "--show-toplevel")).rstrip("\n") == str(root),
                "Use the root of the FORGE Git checkout.")
    failed = False
    for name in sorted(packets | proofs):
        article = name[:-5]
        branch = None
        try:
            require(D["matches"](D["ARTICLE_ID"], article), "Invalid article filename.")
            require(name in proofs, "Missing independent receipt.")
            raw_receipt = read_private(receipts / name)
            receipt = receipt_data(raw_receipt, article, args.source)
            branch = branch_name(receipt)
            packet = inbox / name if name in packets else None
            if args.run:
                result = deliver(root, args.base, packet, receipt, raw_receipt)
            else:
                require(packet is not None, "Missing handoff file.")
                validated(packet, receipt)
                result = dict(status="ready")
        except Expired as error:
            result = dict(status="expired", reason=str(error))
        except ValueError as error:
            result = dict(status="blocked", reason=str(error))
        except (OSError, RuntimeError, subprocess.SubprocessError):
            result = dict(status="blocked", reason="Cannot read input or complete delivery. Inspect the private journal.")
        if branch:
            result.setdefault("branch", branch)
        print(json.dumps(dict(article=article, **result), sort_keys=True), flush=True)
        failed |= result["status"] in {"blocked", "expired"}
    return 2 if failed else 0


if __name__ == "__main__":
    os.umask(0o077)
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(str(error) if isinstance(error, ValueError) else "Cannot open the private inbox or Git checkout.")
