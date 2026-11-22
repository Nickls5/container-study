#!/bin/bash
set -eu

cd "$(dirname "$0")/.."
run=$(date +%Y%m%d-%H%M%S)
dir="results/network-local-$run"
mkdir -p "$dir"

for engine in docker podman; do
    ip=$("$engine" inspect course-http \
        --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}')

    if [ -z "$ip" ]; then
        echo "$engine: server address not found"
        exit 1
    fi

    "$engine" network inspect course-net > "$dir/$engine-network.json"

    for mode in allowed none control; do
        network=course-net
        if [ "$mode" = none ]; then
            network=none
        fi

        name="$engine-$mode"
        log="$dir/$name.txt"
        url="http://$ip:8080/check.txt?run=$run-$name"

        echo "$name" > "$log"
        echo "$url" >> "$log"

        status=0
        "$engine" run --rm --pull=never \
            --user 0:0 \
            --read-only \
            --cap-drop ALL \
            --security-opt no-new-privileges \
            --network "$network" \
            docker.io/library/alpine:3.22 \
            env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin \
            wget -T 5 -O - "$url" >> "$log" 2>&1 || status=$?

        echo "exit=$status" >> "$log"
        cat "$log"
        echo

        "$engine" logs course-http > "$dir/$engine-server.log" 2>&1

        if [ "$mode" != none ] && [ "$status" -ne 0 ]; then
            echo "Control request failed. Check $log"
            exit 1
        fi
    done
done

echo "Results: $dir"
