"""Read-only cgroup v2 sampler for the designated Linux container PID."""
import json
import os
from pathlib import Path
import sys
import time

pid = int(sys.argv[1])
proc = Path("/proc") / str(pid)
def identity():
    # /proc/PID/stat field 22, accounting for spaces in the process name.
    return (proc / "stat").read_text().rsplit(")", 1)[1].split()[19]

birth = identity()
entry = [x.split(":", 2)[2] for x in (proc / "cgroup").read_text().splitlines()
         if x.startswith("0::")]
if len(entry) != 1:
    raise RuntimeError("Unified cgroup v2 required")
root = Path("/sys/fs/cgroup").resolve()
cg = (root / entry[0].lstrip("/")).resolve()
if cg == root or not cg.is_relative_to(root):
    raise RuntimeError("Refusing non-container cgroup")
for line in sys.stdin:
    if line.strip() == "quit":
        break
    if line.strip() != "sample":
        raise RuntimeError("Unexpected sampler command")
    if identity() != birth:
        raise RuntimeError("Container PID identity changed")
    cpu = dict(x.split() for x in (cg / "cpu.stat").read_text().splitlines())
    mem = int((cg / "memory.current").read_text())
    print(json.dumps(dict(source_time_ns=time.monotonic_ns(),
                          cpu_ns=int(cpu["usage_usec"])*1000, memory_bytes=mem,
                          pid=pid, cgroup=str(cg))), flush=True)
