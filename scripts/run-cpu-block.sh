#!/bin/bash
set -eu

cd "$(dirname "$0")/.."
dir=$(mktemp -d "$PWD/results/cpu-block-XXXXXX")
echo "Результаты: $dir"

cp scripts/measure-cpu.py scripts/cpu-v2.py scripts/run-cpu-block.sh "$dir/"
printf '%s\n' 'docker unlimited' 'podman unlimited' \
    'docker 0.5' 'podman 0.5' 'docker 1' 'podman 1' |
    shuf > "$dir/order.txt"

image=docker.io/library/python:3.13-alpine
active=

cleanup() {
    if [ -n "$active" ]; then
        timeout -k 3s 15s "$engine" rm -f "$active" >/dev/null 2>&1
    fi
}
trap 'cleanup || true' EXIT

while read -r engine limit; do
    name="$(basename "$dir")-$engine-$limit"
    active="$name"
    opts=()
    if [ "$limit" != unlimited ]; then
        opts=(--cpus "$limit")
    fi

    echo "$(date +%T)  $engine  квота=$limit"

    timeout -k 3s 30s "$engine" run -d --name "$name" --pull=never \
        "${opts[@]}" --memory 256m --user 0:0 \
        --network none --read-only --cap-drop ALL \
        --security-opt no-new-privileges \
        -v "$PWD/scripts:/tests:ro" "$image" sh -c '
            end=$(python -c "import time; print(time.monotonic() + 120)")
            echo "$end" | python -B /tests/cpu-v2.py --worker &
            a=$!
            echo "$end" | python -B /tests/cpu-v2.py --worker &
            b=$!
            wait "$a" && wait "$b"
        ' </dev/null > "$dir/$name.cid" 2> "$dir/$name-start.err" ||
        { echo "Не удалось запустить $name"; cat "$dir/$name-start.err"; exit 1; }

    ready=0
    for i in {1..15}; do
        timeout 5s "$engine" logs "$name" > "$dir/$name.log" 2>&1
        ready=$(grep -cx READY "$dir/$name.log" || true)
        if [ "$ready" -eq 2 ]; then break; fi
        sleep 1
    done
    if [ "$ready" -ne 2 ]; then
        echo "Не получены две строки READY: $name"
        exit 1
    fi

    sleep 2
    pid=$("$engine" inspect "$name" --format '{{.State.Pid}}')
    timeout -k 3s 45s python3 scripts/measure-cpu.py "$pid" "$name" "$limit" \
        > "$dir/$name-output.txt" 2> "$dir/$name-measure.err" ||
        { echo "Ошибка измерения: $name"; cat "$dir/$name-measure.err"; exit 1; }

    mv "results/$name.json" "$dir/"
    python3 - "$dir/$name.json" <<'PY'
import json, sys
with open(sys.argv[1]) as f:
    d = json.load(f)
a, b = d["before"], d["after"]
review = abs(d["elapsed_s"] - 20) > 1 or max(a["read_s"], b["read_s"]) > 0.1
print("  время=%.3f с  cgroup=%.3f ядра  процессы=%.3f ядра  проверка_времени=%s"
      % (d["elapsed_s"], d["cgroup_cores"], d["workers_cores"],
         "нужна" if review else "OK"))
PY

    echo "  Замер сохранён. Жду завершения нагрузки..."
    if ! timeout -k 3s 150s "$engine" wait "$name" </dev/null > "$dir/$name.wait" 2> "$dir/$name-wait.err"; then
        echo "Не удалось дождаться завершения $name"
        cat "$dir/$name-wait.err"
        exit 1
    fi
    if [ "$(cat "$dir/$name.wait")" != 0 ]; then
        echo "Код завершения контейнера: $(cat "$dir/$name.wait")"
        exit 1
    fi
    if ! timeout -k 3s 30s "$engine" rm "$name" </dev/null > "$dir/$name-rm.log" 2>&1; then
        echo "Ошибка удаления $name:"
        cat "$dir/$name-rm.log"
        exit 1
    fi
    active=
done < "$dir/order.txt"

echo "Блок завершён: $dir"
