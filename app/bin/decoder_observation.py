"""Record the decoder health check from a trusted process with access to the IPC socket."""
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import media_transport
from knowledge_exchange import write
from storage_path import instance_path
from v1_core import Problem


def observe(home):
    path = media_transport.endpoint()
    if not path:
        return "unknown"
    try:
        media_transport.request(path, "health", None, b"", time.monotonic() + 35)
        healthy = True
    except (OSError, Problem):
        healthy = False
    from v1_administration import binding
    identity = binding(home)["instance"] if (home / "administration.json").exists() else None
    write(home / "decoder-health.json", json.dumps(dict(seen=int(time.time()), instance=identity, healthy=healthy)).encode())
    return "healthy" if healthy else "failed"


if __name__ == "__main__":
    os.umask(0o077)
    result = observe(instance_path(os.environ.get("OS_PRIVATE_HOME")))
    print(result)
    sys.exit(0 if result == "healthy" else 1)
