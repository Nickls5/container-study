#!/bin/bash
set -eu

cd "$(dirname "$0")/.."
root="$PWD"
run=$(date +%Y%m%d-%H%M%S)

mkdir -p "results/$run"

for engine in docker podman; do
    for mode in rw ro; do
        name="${engine}-${mode}"
        dir="$root/data/$run/$name"
        log="$root/results/$run/$name.txt"

        mkdir -p "$dir/input" "$dir/output"

        printf 'test data\n' > "$dir/input/read.txt"
        printf 'original\n' > "$dir/input/edit.txt"
        printf 'keep\n' > "$dir/input/delete.txt"

        echo "$name" > "$log"

        if "$engine" run --rm --pull=never \
            --user 0:0 \
            --read-only \
            --network none \
            --cap-drop ALL \
            --security-opt no-new-privileges \
            -v "$root/scripts:/tests:ro" \
            -v "$dir/input:/input:$mode" \
            -v "$dir/output:/output:rw" \
            docker.io/library/alpine:3.22 \
            sh /tests/files.sh >> "$log" 2>&1
        then
            echo "container_exit=0" >> "$log"
        else
            status=$?
            echo "container_exit=$status" >> "$log"
        fi

        {
            echo "host check:"
            cat "$dir/input/edit.txt"

            if [ -f "$dir/input/delete.txt" ]; then
                echo "delete.txt exists"
            else
                echo "delete.txt missing"
            fi

            if cmp -s "$dir/input/read.txt" "$dir/output/result.txt"; then
                echo "result matches"
            else
                echo "result missing or different"
            fi
        } >> "$log"

        cat "$log"
        echo
    done
done
