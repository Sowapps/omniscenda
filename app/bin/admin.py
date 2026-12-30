"""Scoped OS supervisor client. A profile identifies exactly one trusted installation."""
import argparse
import http.client
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from v1_administration import private_text
from v1_api import OPERATIONS
from v1_core import identifier, Problem
from v1_supervision import READ_ACTIONS, CONTROL_ACTIONS


class Refusal(Exception):
    def __init__(self, status):
        super().__init__(str(status))
        self.status = status


class Client:
    def __init__(self, profile):
        self.profile = profile
        origin = urlsplit(profile["origin"])
        if (not origin.hostname or origin.username is not None or origin.path not in ("", "/")
                or origin.query or origin.fragment or origin.scheme not in ("http", "https")
                or origin.scheme == "http" and origin.hostname not in ("127.0.0.1", "::1")):
            raise ValueError("Invalid origin")
        self.origin = origin
        self.instance = identifier(profile["instance"])
        self.domain = identifier(profile["domain"])
        self.reference = identifier(profile["identityRef"])

    def request(self, op, fields, token=None, *, credential="keyFile"):
        if op not in READ_ACTIONS | CONTROL_ACTIONS | {"O01", "O06"}:
            raise Refusal(403)
        if not self.profile.get(credential):
            raise Refusal("missing-key")
        try:
            key = private_text(self.profile[credential])
        except FileNotFoundError:
            raise Refusal("missing-key") from None
        except (OSError, ValueError):
            raise Refusal("unreadable-key") from None
        if not re.fullmatch("[0-9a-f]{64}", key):
            raise Refusal("invalid-key")
        method, path = OPERATIONS[op]["route"].split()
        data = dict(fields, domain=self.domain)
        if op.startswith("H"):
            data["instance"] = self.instance
        for field in re.findall(r"{(\w+)}", path):
            value = identifier(data.pop(field))
            if value in (".", ".."):
                raise ValueError("Invalid path")
            path = path.replace("{" + field + "}", value)
        headers = {"Authorization": "Bearer " + key, "Accept": "application/json",
                   "X-OS-Instance": self.instance}
        body = None
        if method == "POST":
            headers.update({"Idempotency-Key": identifier(token), "Content-Type": "application/json"})
            body = json.dumps(data).encode()
        else:
            path += "?" + urlencode(data)
        transport = http.client.HTTPSConnection if self.origin.scheme == "https" else http.client.HTTPConnection
        conn = transport(self.origin.hostname, self.origin.port, timeout=15)
        try:
            conn.request(method, path, body=body, headers=headers)
            response = conn.getresponse()
            if response.status != 200:
                raise Refusal(response.status)
            value = json.loads(response.read(4 * 1024 * 1024))
            if not isinstance(value, dict):
                raise Refusal("invalid-response")
            return value
        finally:
            conn.close()

    def lookup(self, credential):
        result = self.request("H01", {"identityRef": self.reference}, credential=credential)
        if result.get("instance") != self.instance or result.get("domain") != self.domain:
            raise Refusal("instance-mismatch")
        return result

    def identity(self):
        try:
            me = self.request("O01", {})
        except Refusal as exc:
            result = {"status": "unknown", "authentication": exc.status}
        else:
            if not me.get("supervisor") or me.get("domain") != self.domain:
                raise Refusal("unexpected-actor")
            try:
                status = self.lookup("keyFile")
            except Refusal as exc:
                result = {"status": "unknown", "authentication": "verified", "binding": exc.status,
                          "bound": False, "actions": me["actions"], "ceilings": me["ceilings"]}
            else:
                if status.get("actorId") != me["id"] or status["status"] != "active":
                    raise Refusal("identity-mismatch")
                grants = self.request("O06", {"limit": 100})
                while grants.get("next") is not None:
                    page = self.request("O06", {"limit": 100, "cursor": grants["next"]})
                    if page.get("next") == grants["next"]:
                        raise Refusal("incomplete-grants")
                    grants["items"].extend(page["items"])
                    grants["next"] = page.get("next")
                return dict(status, authentication="verified", bound=True, actions=me["actions"],
                            ceilings=me["ceilings"], grants=grants)
        try:
            return dict(self.lookup("lookupFile"), **{k:v for k,v in result.items() if k != "status"})
        except Refusal as exc:
            return dict(result, lookup=exc.status)

    def inventory(self):
        page = self.perform("H06", {"limit": 100})
        items = page["items"]
        while page.get("next") is not None:
            page = self.request("H06", dict(cursor=page["next"], edition=page["edition"], limit=100))
            items.extend(page["items"])
        if len(items) != page["total"] or len({row["id"] for row in items}) != len(items):
            raise Refusal("partial-inventory")
        return {row["id"]: row for row in items}

    def perform(self, op, fields, token=None):
        identity = self.identity()
        if op == "identity":
            return identity
        if not identity.get("bound") or op not in identity["actions"]:
            raise Refusal("not-granted")
        return self.request(op, fields, token)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("action", choices=["identity", "inventory", "compare", *sorted(READ_ACTIONS | CONTROL_ACTIONS)])
    parser.add_argument("--other", type=Path, help="Second instance profile for comparison")
    parser.add_argument("--request-id")
    parser.add_argument("--input", action="store_true", help="Read operation parameters as JSON from stdin.")
    args = parser.parse_args()
    try:
        client = Client(json.loads(private_text(args.profile.absolute())))
        data = json.load(sys.stdin) if args.input else {}
        if not isinstance(data, dict):
            raise ValueError("Expected object")
        if args.action == "inventory":
            for item in client.inventory().values():
                print(json.dumps(item, ensure_ascii=False))
            return 0
        if args.action == "compare":
            if not args.other:
                parser.error("Supply --other for comparison.")
            other = Client(json.loads(private_text(args.other.absolute())))
            left, right = client.inventory(), other.inventory()
            for key in sorted(left.keys() | right.keys()):
                if left.get(key) != right.get(key):
                    print(json.dumps(dict(id=key, left=left.get(key), right=right.get(key)), ensure_ascii=False))
            return 0 if left == right else 2
        result = client.perform(args.action, data, args.request_id)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0 if args.action != "identity" or result.get("bound") else 1
    except (OSError, ValueError, KeyError, TypeError, Problem, http.client.HTTPException, Refusal) as exc:
        reason = exc.status if isinstance(exc, Refusal) else "unverified"
        print(json.dumps({"status": "unknown", "reason": reason}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
