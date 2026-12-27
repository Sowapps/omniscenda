"""Whether this host and this quota can carry one more writing. Nobody sets a number: it follows what is measured now."""
import os
from pathlib import Path

MEMORY = 900      # MiB that one more writing must leave free.
QUOTA = 5         # Percent of the shortest window kept for each writing at work, more than one costs.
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


def refusal(running, windows=None):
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
    used = max((row["used"] for row in (windows or {}).values()), default=0)
    if 100 - used < QUOTA * (running + 1):
        return f"quota used at {used} %"
    return None
