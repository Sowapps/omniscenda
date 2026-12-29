"""Whether this host and this quota can carry one more writing. It follows what is measured now. The only number that a person sets is the quota kept near its end."""
import json
import os
from pathlib import Path

MEMORY = 900      # MiB that one more writing must leave free.
KEPT = 4          # Percent of a quota under which one text at a time is written, so that its end cuts no several texts. `pace.json` of the instance changes it.
MOST = 50         # The largest setting: beyond it, half of a quota would go one text at a time.
SHARE = 0.5       # Part of the processors that the load may reach. The rest belongs to the other projects of the host.
WAITS = 25        # Percent of the last ten seconds lost waiting for the disk, beyond which nothing is added.


def number(path):
    try:
        text = Path(path).read_text().strip()
        return None if text == "max" else int(text)
    except (OSError, ValueError):
        return None


def memory():
    """MiB still free, for the host and for the container when it has its own limit."""
    rows = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
    free = [int(rows["MemAvailable"].split()[0]) // 1024]
    limit, used = number("/sys/fs/cgroup/memory.max"), number("/sys/fs/cgroup/memory.current")
    if limit is not None and used is not None:
        free.append((limit - used) // (1 << 20))
    return min(free)


def waiting():
    """How long the host waits for its disk, in percent. None when the host does not say it."""
    try:
        return float(Path("/proc/pressure/io").read_text().split("avg10=", 1)[1].split()[0])
    except (OSError, IndexError, ValueError):
        return None


def processors():
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()
        return max(1.0, int(quota) / int(period))
    except (OSError, ValueError):
        return float(os.cpu_count() or 1)


def kept(home):
    """The setting of this instance. An absent or unusable one gives the ordinary number, and never stops a writing."""
    try:
        value = json.loads((Path(home) / "pace.json").read_bytes())["quotaKept"]
        return value if type(value) in (int, float) and 0 <= value <= MOST else KEPT
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return KEPT


def refusal(running, windows=None, kept=KEPT):
    """Why no other writing should start beside those at work, or None. The first one only waits for a host that is not saturated."""
    load, cores = os.getloadavg()[0], processors()
    if not running:
        return f"load {load:.1f} for {cores:.0f} processors" if load >= cores else None
    free, disk = memory(), waiting()
    if load >= cores * SHARE:
        return f"load {load:.1f} for {cores:.0f} processors"
    if free < MEMORY:
        return f"{free} MiB free"
    if disk is not None and disk > WAITS:
        return f"disk busy {disk:.0f} % of the time"
    used = max((row.get("exact", row["used"]) for row in (windows or {}).values()), default=0)
    if round(100 - used, 6) < kept:
        return f"quota used at {used} %"
    return None
