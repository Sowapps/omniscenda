"""Host-side release control for prebuilt slots. Never invoked by an HTTP request."""
import argparse
import http.client
import json
import os
import secrets
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exchange_control as control
from knowledge_exchange import EDITION, FORMAT, REMOTE, Refused, write
from knowledge_edition import digests_of
from knowledge_service import Service
from releases import COMMIT, receipt
from storage_path import instance_path, storage_path
from v1_administration import binding, private_text
from v1_core import Problem, digest, identifier, require


def seal(folder):
    files = digests_of(storage_path(folder))
    require(files, "Missing release.")
    return digest(files)


def replace_link(path, commit):
    temporary = path.with_name(".select")
    temporary.unlink(missing_ok=True)
    temporary.symlink_to("releases/" + commit)
    os.replace(temporary, path)


class Host:
    def __init__(self, home, root, exchange=None):
        self.home, self.root = instance_path(home), storage_path(root)
        self.service = Service(self.home, exchange=exchange)
        self.exchange = self.service.exchange
        self.link = self.root / "current"
        self.instance = binding(self.home)["instance"]

    def policy(self):
        policy = json.loads(private_text(self.root / "policy.json"))
        require(policy["instance"] == self.instance, "Wrong host.", 403)
        require(binding(self.home).get("knowledgeHome") == self.exchange.folder
                == storage_path(policy["knowledgeHome"]), "Wrong knowledge folder.", 409)
        return policy

    def checked(self, commit):
        require(COMMIT.fullmatch(commit), "Invalid revision.")
        slot = self.policy()["releases"].get(commit)
        require(slot and slot["format"] == FORMAT, "Unknown or incompatible release.")
        require(slot["digest"] == seal(self.root / "releases" / commit), "Damaged release.")
        return commit

    def observe(self):
        target = os.readlink(self.link)
        code = self.checked(Path(target).name)
        require(target == "releases/" + code, "Invalid release path.")
        port = self.policy()["probePort"]
        require(type(port) is int and 0 < port < 65536, "Invalid host probe.")
        state = self.exchange.status()
        edition = self.exchange.current().name
        require(EDITION.fullmatch(edition) and edition == state.get("edition")
                and COMMIT.fullmatch(state.get("commit") or ""), "Unverified edition.")
        nonce = secrets.token_hex(16)
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("GET", "/runtime", headers={"Cache-Control": "no-cache", "X-OS-Probe": nonce})
            response = conn.getresponse()
            body = response.read(1025)
            require(response.status == 200 and len(body) <= 1024 and json.loads(body) ==
                    dict(instance=self.instance, code=code, edition=edition, nonce=nonce),
                    "Serving process has not confirmed the selected revision.", 409)
        finally:
            conn.close()
        pair = dict(code=code, knowledge=state["commit"], edition=edition)
        report = dict(pair, instance=self.instance, seen=int(time.time()), evidence="served-code-and-edition")
        path = storage_path(self.home / "versions.json")
        write(path, json.dumps(report).encode())
        path.chmod(0o600)
        return pair

    def resolve(self, row):
        ex = self.exchange
        require(not ex.outstanding() and not ex.conflicts() and not ex.status().get("aside")
                and not ex.status().get("conflicts") and not ex.waiting(), "Unsettled work.")
        kind, ref = row["kind"], row["reference"]
        if self.policy().get("tagOnly", True) and kind != "tag":
            raise Problem(409, "tags-only")
        named = {"tag": "refs/tags/", "branch": "refs/heads/", "commit": ""}[kind] + ref
        if row["component"] == "code":
            source = storage_path(self.root / "source.git")
            result = subprocess.run(["git", "--no-replace-objects", "-C", str(source), "rev-parse",
                                     "--verify", "--end-of-options", named + "^{commit}"],
                                    capture_output=True, check=True, text=True, timeout=15)
            return self.checked(result.stdout.strip())
        tip = ex.tip(REMOTE)
        require(tip and ex.fetch() == tip, "Synchronize before switching.")
        if kind != "commit":
            rows = dict(line.split()[::-1] for line in ex.git(
                "ls-remote", "--", ex.remote, named, named + "^{}", network=True).decode().splitlines())
            ref = rows.get(named + "^{}", rows.get(named, ""))
        require(COMMIT.fullmatch(ref) and ex.git("merge-base", ref, tip).decode().strip() == ref,
                "Outside confirmed knowledge history.")
        return ref

    def update(self, row, status, **changes):
        def save(ctx, config):
            if status in ("prepared", "applying"):
                control.recheck(ctx, config, row, "H07")
                require(ctx.now < row["expires"], "Expired request.", 403)
                require(not control.pending(ctx) and not control.mode(ctx).get("deploying"), "Busy.", 409)
            mode = control.mode(ctx)
            if status == "applying":
                require(mode["revision"] == row["schedule"], "Schedule changed.", 409)
                # Offline tools see only the knowledge root. Fence it before committing
                # the database transition, through serving verification or recovery.
                self.exchange.status(switching=row["id"])
                ctx.save("exchangeMode", "scheduler", dict(mode, automatic=False,
                         deploying=row["id"]), mode["revision"])
            elif row["status"] == "applying":
                require(mode.get("deploying") == row["id"], "Recovery needed.", 409)
                selected = row["component"] == "knowledge" and status == "completed"
                resumed = dict(automatic=False, pinned=row["commit"]) if selected else row["previous"]
                ctx.save("exchangeMode", "scheduler", dict(resumed, instance=self.instance), mode["revision"])
            return ctx.save("release", row["id"], dict(row, status=status, **changes), row["revision"])
        finished = receipt(control.store(self.service, save))
        if row["status"] == "applying":
            self.exchange.status(switching=None)
        return finished

    def restore(self, row):
        before = row["before"]
        ex = self.exchange
        if row["component"] == "code":
            replace_link(self.link, self.checked(before["code"]))
        else:
            name = before["edition"]
            require(EDITION.fullmatch(name) and storage_path(ex.folder / "editions" / name).is_dir(),
                    "Previous edition missing.")
            write(ex.folder / "current", (name + "\n").encode())
            ex.status(**row["backup"])
        pair = self.observe()
        require(pair == before, "Restore unverified.")
        return self.update(row, "restored", after=pair, reason="switch-interrupted")

    def operate(self, request=None, expected=None, recover=False):
        self.policy()  # Even the lock initializes a directory. Check both bindings first.
        if not request:
            with self.exchange.held(allow_pinned=True):
                return self.observe()
        with self.service.alone("both"), self.exchange.held(deployment=request, allow_pinned=True):
            def read(ctx, config):
                row = ctx.get("release", identifier(request))
                require(config["instance"] == row["instance"] == self.instance, "Wrong instance.", 403)
                if not recover and row["status"] in ("requested", "prepared"):
                    control.recheck(ctx, config, row, "H07")
                return row, control.mode(ctx)
            row, mode = control.store(self.service, read, readonly=True)
            if self.exchange.status().get("switching"):
                require(recover, "Inspect interrupted switch before recovery.", 409)
                if row["status"] != "applying":
                    # Interruption just before the transaction or after its verified result.
                    self.exchange.status(switching=None)
                    return receipt(row)
            if row["status"] == "applying":
                require(recover, "Inspect interrupted switch before recovery.", 409)
                return self.restore(row)
            if recover or row["status"] not in ("requested", "prepared"):
                return receipt(row)
            if int(self.service.clock()) >= row["expires"]:
                return self.update(row, "refused", reason="expired")
            before = self.observe()
            try:
                commit = self.resolve(row)
            except (Problem, Refused, ValueError, OSError, subprocess.SubprocessError, RuntimeError) as exc:
                reason = "tags-only" if str(exc) == "tags-only" else "unavailable-or-incompatible"
                return self.update(row, "refused", reason=reason)
            if row["status"] == "requested":
                require(not expected, "Prepare before approval.", 409)
                return self.update(row, "prepared", before=before, commit=commit,
                                   schedule=mode["revision"], previous=dict(automatic=mode["automatic"],
                                   pinned=mode.get("pinned")))
            if row["before"] != before or commit != row["commit"]:
                return self.update(row, "refused", reason="selection-changed")
            if expected is None:
                return receipt(row)
            require(expected == commit, "Approval mismatch.", 409)
            state = self.exchange.status()
            backup = {k: state.get(k) for k in ("edition", "inputs", "commit", "knowledges", "aside", "switched", "historical")}
            self.update(row, "applying", backup=backup)
            row = control.store(self.service, lambda ctx, config: ctx.get("release", request), readonly=True)
            try:
                if row["component"] == "code":
                    replace_link(self.link, commit)
                else:
                    self.exchange.switch(commit, historical=True)
                pair = self.observe()
                other = "knowledge" if row["component"] == "code" else "code"
                require(pair[row["component"]] == commit and pair[other] == before[other],
                        "Unverified switch.")
            except Exception:
                return self.restore(row)
            return self.update(row, "completed", after=pair)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--request")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--approved-commit")
    mode.add_argument("--recover", action="store_true")
    args = parser.parse_args()
    if not args.request and (args.approved_commit or args.recover):
        parser.error("Supply a request.")
    os.umask(0o077)
    try:
        result = Host(os.environ["OS_PRIVATE_HOME"], args.root).operate(
            args.request, args.approved_commit, args.recover)
    except Exception:
        sys.exit("Unavailable. Inspect the host and the request before recovery.")
    print(json.dumps(result, sort_keys=True))
    return int(result.get("status") in ("refused", "restored"))


if __name__ == "__main__":
    sys.exit(main())
