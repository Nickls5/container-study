#!/usr/bin/env bash
set -x
for e in docker podman; do
 $e run --rm --pull=never alpine:3.22 sh -c 'echo $$; readlink /proc/self/ns/pid; readlink /proc/self/ns/user; sha256sum /bin/busybox'
 $e run --rm --pull=never python:3.13-alpine sh -c 'python -V; sha256sum /usr/local/bin/python /usr/local/lib/libpython3.13.so.1.0; python -c "import ssl;print(ssl.OPENSSL_VERSION)"'
done
