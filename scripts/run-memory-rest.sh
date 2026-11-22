#!/bin/bash
set -eu
cd "$(dirname "$0")/.."

dir=$(mktemp -d "$PWD/results/memory-run-XXXXXX")
echo "Результаты: $dir"
cp scripts/memory-test.py "$0" "$dir/"
image=docker.io/library/python:3.13-alpine

printf 'engine\tlimit_MiB\trepeat\texit\toom\tcompleted\n' > "$dir/summary.tsv"

for repeat in 2 3; do
    for engine in docker podman; do
        for limit in 256 128; do
            name="$(basename "$dir")-$engine-$limit-$repeat"
            log="$dir/$name.log"
            rc=0

            timeout -k 5s 60s "$engine" run --name "$name" --pull=never \
                --memory "${limit}m" --memory-swap "${limit}m" \
                --user 0:0 --network none --read-only --cap-drop ALL \
                --security-opt no-new-privileges \
                -v "$PWD/scripts:/tests:ro" "$image" \
                python -B -u /tests/memory-test.py "$limit" \
                > "$log" 2>&1 || rc=$?

            if ! "$engine" inspect "$name" > "$dir/$name-inspect.json"; then
                echo "Не удалось проверить контейнер $name. См. $log"
                exit 1
            fi

            state=$("$engine" inspect --format '{{.State.Status}} {{.State.ExitCode}} {{.State.OOMKilled}}' "$name")
            read -r status code oom <<< "$state"
            completed=no
            if grep -qx 'completed=160MiB' "$log"; then completed=yes; fi

            echo "$engine  limit=$limit MiB  repeat=$repeat  $status  exit=$code  oom=$oom  completed=$completed"
            printf '%s\t%s\t%s\t%s\t%s\t%s\n' \
                "$engine" "$limit" "$repeat" "$code" "$oom" "$completed" >> "$dir/summary.tsv"

            if [[ "$status" != exited || "$rc" != "$code" ]] ||
               ! grep -qx "memory.max=$((limit * 1024 * 1024)) memory.swap.max=0" "$log"; then
                echo "Запуск требует проверки: $name. Контейнер и журналы оставлены."
                exit 1
            fi
            if [[ "$limit:$code:$oom:$completed" != "256:0:false:yes" &&
                  "$limit:$code:$oom:$completed" != "128:137:true:no" &&
                  "$limit:$code:$oom:$completed" != "128:137:false:no" ]]; then
                echo "Исход отличается от ожидаемого. См. $log и inspect.json."
                exit 1
            fi
            "$engine" rm "$name" > /dev/null
        done
    done
done

echo "Готово: $dir/summary.tsv"
