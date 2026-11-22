#!/usr/bin/env python3
"""Linux cgroup v2 CPU probe. Two independent workers, no shared loop locks."""
import argparse
import json
import selectors
import signal
import subprocess
import sys
import time
from pathlib import Path

CGROUP = Path('/sys/fs/cgroup')


def worker():
    print('READY', flush=True)
    deadline = float(sys.stdin.readline())
    value = 1
    while time.monotonic() < deadline:
        for _ in range(10000):
            value = (value * 1664525 + 1013904223) & 0xffffffff


def sample():
    begin = time.monotonic()
    text = (CGROUP / 'cpu.stat').read_text()
    end = time.monotonic()
    stat = {key: int(value) for key, value in
            (line.split() for line in text.splitlines())}
    return (begin + end) / 2, end - begin, stat


def watchdog(signum, frame):
    raise TimeoutError('CPU probe exceeded its time limit')


def measure(seconds, warmup, limit):
    cpu_max = (CGROUP / 'cpu.max').read_text().strip()
    quota, period = cpu_max.split()
    if limit == 'unlimited':
        if quota != 'max':
            raise RuntimeError('Expected unlimited cpu.max, got ' + cpu_max)
    elif quota == 'max' or abs(int(quota) / int(period) - float(limit)) > 1e-6:
        raise RuntimeError('Unexpected cpu.max: ' + cpu_max)

    processes = []
    selector = selectors.DefaultSelector()
    signal.signal(signal.SIGALRM, watchdog)
    signal.alarm(60)
    try:
        for _ in range(2):
            p = subprocess.Popen(
                [sys.executable, '-B', '-u', __file__, '--worker'],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            processes.append(p)
            selector.register(p.stdout, selectors.EVENT_READ)

        ready_deadline = time.monotonic() + 10
        while selector.get_map():
            remaining = ready_deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('Worker startup timeout')
            events = selector.select(remaining)
            for key, _ in events:
                if key.fileobj.readline().strip() != 'READY':
                    raise RuntimeError('Worker failed to start')
                selector.unregister(key.fileobj)

        # Workers remain busy beyond the final sample, even if the parent is delayed.
        deadline = time.monotonic() + 55
        for p in processes:
            p.stdin.write(str(deadline) + '\n')
            p.stdin.close()

        time.sleep(warmup)
        if any(p.poll() is not None for p in processes):
            raise RuntimeError('Worker stopped during warmup')

        t0, read0, before = sample()
        time.sleep(seconds)
        t1, read1, after = sample()

        if any(p.poll() is not None for p in processes):
            raise RuntimeError('Worker stopped before final sample')

        elapsed = t1 - t0
        delta = {key: after[key] - before[key] for key in before if key in after}
        cpu_seconds = delta['usage_usec'] / 1_000_000
        result = {
            'method': 'cpu-v2', 'workers': 2, 'requested_limit': limit,
            'cpu_max': cpu_max, 'target_seconds': seconds,
            'warmup_seconds': warmup, 'elapsed_seconds': elapsed,
            'cpu_seconds': cpu_seconds, 'average_cores': cpu_seconds / elapsed,
            'sample_read_seconds': [read0, read1],
            'stat_before': before, 'stat_after': after, 'stat_delta': delta,
        }
        # These flags describe measurement quality, not whether the quota passed.
        result['timing_review_needed'] = (
            abs(elapsed - seconds) > 1 or max(read0, read1) > 0.1)
        return result
    finally:
        signal.alarm(0)
        cleanup_begin = time.monotonic()
        for p in processes:
            if p.poll() is None:
                p.terminate()
        for p in processes:
            try:
                p.wait(timeout=2)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait(timeout=3)
            if p.stdin and not p.stdin.closed:
                p.stdin.close()
            p.stdout.close()
        selector.close()
        print('cleanup_seconds=%.3f' % (time.monotonic() - cleanup_begin),
              file=sys.stderr)


if __name__ == '__main__':
    if '--worker' in sys.argv:
        worker()
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument('--seconds', type=float, default=20)
        parser.add_argument('--warmup', type=float, default=2)
        parser.add_argument('--limit', choices=['unlimited', '0.5', '1'], required=True)
        args = parser.parse_args()
        if not (0 < args.seconds <= 20 and 0 <= args.warmup <= 3):
            parser.error('seconds: (0,20], warmup: [0,3]')
        print(json.dumps(measure(args.seconds, args.warmup, args.limit), indent=2))
