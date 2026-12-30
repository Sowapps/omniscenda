"""Version intents. Web requests never choose a repository, execute Git or replace code."""
import re

from v1_administration import signal
from v1_core import identifier, new_id, require

COMMIT = re.compile(r"[0-9a-f]{40}")


def receipt(row):
    fields = ("id", "status", "updated", "kind", "reference", "component", "before",
              "commit", "after", "reason", "expires")
    return {k: row[k] for k in fields if k in row}


def request(ctx, data):
    if ctx.op == "H08":
        observed = signal(ctx.home, "versions.json")
        if (observed.get("instance") != data["instance"] or observed.get("evidence") != "served-code-and-edition"
                or not all(isinstance(observed.get(k), str) and COMMIT.fullmatch(observed[k])
                           for k in ("code", "knowledge"))
                or not re.fullmatch("[0-9a-f]{24}", str(observed.get("edition")))):
            observed = {}
        else:
            observed = {k: observed[k] for k in ("instance", "code", "knowledge", "edition", "seen")}
            observed["evidence"] = "served-code-and-edition"
        result = dict(instance=data["instance"], versions=observed,
                      fresh=0 <= ctx.now - observed.get("seen", 0) <= 300)
        if "request" in data:
            row = ctx.get("release", identifier(data["request"]))
            require(row["instance"] == data["instance"], "Wrong instance.", 403)
            result["request"] = receipt(row)
        else:
            import json
            recent = ctx.db.execute("SELECT content FROM records WHERE kind='release' AND domain=? "
                                    "ORDER BY seq DESC LIMIT 20", (ctx.domain,))
            result["requests"] = [receipt(row) for row in (json.loads(value[0]) for value in recent)
                                  if row["instance"] == data["instance"]]
        return result
    kind, ref = data["kind"], data["reference"]
    require(data["component"] in ("code", "knowledge"), "Unknown component.")
    require(kind in ("branch", "tag", "commit"), "Unknown reference type.")
    if kind == "commit":
        require(COMMIT.fullmatch(ref), "Use the full commit ID.")
    else:
        require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._/-]{0,126}", ref)
                and ".." not in ref and all(part and not part.startswith(".")
                and not part.endswith((".", ".lock")) for part in ref.split("/")), "Invalid ref.")
    return receipt(ctx.save("release", new_id("release"), dict(status="requested", instance=data["instance"],
                            component=data["component"], kind=kind, reference=ref, supervisor=ctx.user,
                            expires=ctx.now+3600)))
