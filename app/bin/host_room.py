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


def assess(running, windows=None):
    """One measurement for both admission and its evidence, in decision order."""
    load, cores = os.getloadavg()[0], processors()
    free, disk = memory(), waiting()
    used = max((row["used"] for row in (windows or {}).values()), default=None)
    limit = cores * SHARE if running else cores
    reserve = QUOTA * (running + 1)
    reasons = {}
    if load >= limit:
        reasons["cpu"] = f"load {load:.1f} for {cores:.0f} processors"
    if running and free < MEMORY:
        reasons["memory"] = f"{free} MiB free"
    if running and disk is not None and disk > WAITS:
        reasons["disk"] = f"disk busy {disk:.0f} % of the time"
    if running and used is not None and 100 - used < reserve:
        reasons["quota"] = f"quota used at {used} %"
    return reasons, dict(load=load, cpuLimit=limit, freeMiB=free, minMiB=MEMORY,
                         disk=disk, diskLimit=WAITS, quotaUsed=used, reserve=reserve)


def refusal(running, windows=None):
    return next(iter(assess(running, windows)[0].values()), None)


def spacing(sample, pulse, fallback):
    """Try the next pulse only with clear headroom. Unknown pressure keeps the old spacing."""
    if (sample and sample["disk"] is not None and sample["disk"] < WAITS / 2
            and sample["freeMiB"] >= 2 * MEMORY and sample["load"] < sample["cpuLimit"] * .75
            and sample["quotaUsed"] is not None and 100 - sample["quotaUsed"] >= 2 * sample["reserve"]):
        return pulse
    return fallback
