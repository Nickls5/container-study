import os
import sys
from pathlib import Path

cg = Path("/sys/fs/cgroup")
limit = int(sys.argv[1]) * 1024 * 1024
page = os.sysconf("SC_PAGE_SIZE")

actual = (cg / "memory.max").read_text().strip()
swap = (cg / "memory.swap.max").read_text().strip()
print(f"memory.max={actual} memory.swap.max={swap}", flush=True)
if actual != str(limit) or swap != "0":
    sys.exit("Настройки отличаются от заданных")

blocks = []
for n in range(1, 21):
    block = bytearray(8 * 1024 * 1024)
    for i in range(0, len(block), page):
        block[i] = n
    blocks.append(block)
    current = (cg / "memory.current").read_text().strip()
    print(f"filled_MiB={8*n} memory.current={current}", flush=True)

print("completed=160MiB", flush=True)
