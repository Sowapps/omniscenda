"""Which subscription client performs live model turns on this worker."""
import os

LIVE = ("codex", "claude")


def live_provider():
    value = os.environ.get("OS_MODEL_PROVIDER") or "codex"
    if value not in LIVE:
        raise ValueError("model_provider_invalid")
    return value
