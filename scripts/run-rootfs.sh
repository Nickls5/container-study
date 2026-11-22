#!/bin/bash
set -eu

cd "$(dirname "$0")/.."
root="$PWD"
run=$(date +%Y%m%d-%H%M%S)

mkdir -p "results/rootfs-$run"

for engine in docker podman; do
    for mode in rw ro; do
        dir="$root/data/rootfs-$run/$engine-$mode"
        log="$root/results/rootfs-$run/$engine-$mode.txt"

        mkdir -p "$dir/output"

        options=()
        if [ "$mode" = ro ]; then
            options+=(--read-only)
        fi

        echo "$engine rootfs=$mode" > "$log"

        if "$engine" run --rm --pull=never \
            --user 0:0 \
            --network none \
            --cap-drop ALL \
            --security-opt no-new-privileges \
            "${options[@]}" \
            -v "$dir/output:/output:rw" \
            docker.io/library/alpine:3.22 \
            sh -c '
                printf "rootfs test\n" > /root/probe.txt
                echo "rootfs_write=$?"

                if [ -f /root/probe.txt ]; then
                    cat /root/probe.txt
                else
                    echo "probe.txt missing"
                fi

                printf "result\n" > /output/result.txt
                echo "output_write=$?"
            ' >> "$log" 2>&1
        then
            echo "container_exit=0" >> "$log"
        else
            status=$?
            echo "container_exit=$status" >> "$log"
        fi

        if printf 'result\n' | cmp -s - "$dir/output/result.txt"; then
            echo "host: result matches" >> "$log"
        else
            echo "host: result missing or different" >> "$log"
        fi

        cat "$log"
        echo
    done
done
