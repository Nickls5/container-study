import json
import os
import sys
import time
from pathlib import Path

pid, name, limit = sys.argv[1:]
lines = Path(f"/proc/{pid}/cgroup").read_text().splitlines()
group = next(s[3:] for s in lines if s.startswith("0::"))
if group == "/":
    sys.exit("Получена корневая cgroup")

path = Path("/sys/fs/cgroup") / group.lstrip("/")
quota = (path / "cpu.max").read_text().strip()
amount, period = quota.split()

if limit == "unlimited":
    valid = amount == "max"
else:
    valid = amount != "max" and int(amount) == float(limit) * int(period)

if not valid:
    sys.exit(f"Ожидалась квота {limit}, в cpu.max записано: {quota}")
workers = []
for p in (path / "cgroup.procs").read_text().split():
    args = Path(f"/proc/{p}/cmdline").read_bytes().split(b"\0")
    if b"scripts/cpu-v2.py" in args and b"--worker" in args:
        workers.append(p)

if len(workers) != 2:
    sys.exit(f"Ожидались два рабочих процесса, найдены: {workers}")

def sample():
    t0 = time.monotonic()
    stat = dict(line.split() for line in (path / "cpu.stat").read_text().splitlines())
    ticks = {}
    for p in workers:
        # После имени процесса идут поля начиная с № 3.
        fields = Path(f"/proc/{p}/stat").read_text().rsplit(")", 1)[1].split()
        ticks[p] = int(fields[11]) + int(fields[12])  # utime + stime
    t1 = time.monotonic()
    return {"time": (t0 + t1) / 2, "read_s": t1 - t0,
            "usage_us": int(stat["usage_usec"]), "ticks": ticks, "nr_periods": int(stat["nr_periods"]), "nr_throttled": int(stat["nr_throttled"])}

hz = os.sysconf("SC_CLK_TCK")
a = sample()
time.sleep(20)
b = sample()
elapsed = b["time"] - a["time"]
cpu_group = (b["usage_us"] - a["usage_us"]) / 1_000_000
cpu_workers = sum(b["ticks"][p] - a["ticks"][p] for p in workers) / hz

result = {
    "name": name, "cpu_max": quota, "clock_ticks_per_second": hz,
    "before": a, "after": b, "elapsed_s": elapsed,
    "cgroup_cpu_s": cpu_group, "workers_cpu_s": cpu_workers,
    "cgroup_cores": cpu_group / elapsed, "workers_cores": cpu_workers / elapsed,
}
text = json.dumps(result, indent=2)
Path(f"results/{name}.json").write_text(text + "\n")
print(text)
