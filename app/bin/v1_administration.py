"""Operations bound to an installation and its designated supervisor."""
import json
import os
import stat

from storage_path import storage_path
from v1_accounts import account_status
from v1_core import Problem, identifier, require
from v1_supervision import is_supervisor


def private_text(path):
    path = storage_path(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, encoding="utf-8", mode="r") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_mode & 0o077 or info.st_nlink != 1 or info.st_size > 16384):
            raise ValueError("An owner-only private file is required.")
        return stream.read().strip()


def binding(home):
    try:
        config = json.loads(private_text(home / "administration.json"))
        return {key: identifier(config[key]) for key in ("instance", "domain", "identityRef", "observer")}
    except (OSError, KeyError, ValueError, TypeError, Problem) as exc:
        raise Problem(503, "Administration is not configured.") from exc


def handle(ctx, data):
    config = binding(ctx.home)
    require(ctx.domain == config["domain"] and data["instance"] == config["instance"],
            "Unexpected instance or domain.", 409)
    if ctx.op == "H01":
        require(data["identityRef"] == config["identityRef"], "Unexpected reference.", 403)
        if not is_supervisor(ctx.actor):
            require(ctx.actor["kind"] == "service" and ctx.user == config["observer"],
                    "Dedicated lookup authority required.", 403)
    else:
        require(is_supervisor(ctx.actor), "Named supervisor required.", 403)
    status = account_status(ctx, config["identityRef"])
    if is_supervisor(ctx.actor):
        require(status.get("actorId") == ctx.user, "Unexpected supervisor.", 403)
    if ctx.op == "H01":
        return {"instance": config["instance"], "domain": ctx.domain, **status}
    raise Problem(403, "Unknown operation.")
