#!/usr/bin/env bash
set -x
uname -r
for e in docker podman; do
$e --version
$e images
for f in "" "--cap-drop=ALL --security-opt=no-new-privileges"; do
$e run --rm --pull=never $f alpine:3.22 sh -c 'cat /proc/self/uid_map; grep -E "CapEff|NoNewPrivs|Seccomp:" /proc/self/status; chown 123 /etc/alpine-release; echo rc=$?'
done
for c in 0.5 1; do
$e run --rm --pull=never --cpus=$c --memory=96m alpine:3.22 sh -c 'cd /sys/fs/cgroup; cat cpu.max memory.max; for i in 1 2 3; do time dd if=/dev/zero bs=1M count=128 2>/dev/null | sha256sum; done; cat cpu.stat'
done
done
