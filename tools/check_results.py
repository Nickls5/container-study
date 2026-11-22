"""Проверка сохранённых журналов. Контейнеры не запускает."""

import csv
import re
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "evidence"
engines = ("docker", "podman")


def need(ok, source, message):
    if not ok:
        raise ValueError(f"{source}: {message}")


def batches(section, count):
    result = sorted(p for p in (root / section).iterdir() if p.is_dir())
    need(len(result) == count, section, "неожиданное число серий")
    return result


def check_files(section):
    n = 0
    for folder in batches(section, 3):
        for engine in engines:
            for mode in ("rw", "ro"):
                path = folder / f"{engine}-{mode}.txt"
                log = path.read_text().splitlines()
                need("container_exit=0" in log, path, "скрипт не завершился штатно")
                if section == "files":
                    expected = ["read=0", "output=0", "result matches", "original"]
                    if mode == "rw":
                        expected += ["write=0", "delete=0", "changed", "delete.txt missing"]
                    else:
                        expected += ["write=1", "delete=1", "delete.txt exists"]
                        need("changed" not in log, path, "исходный файл изменён")
                else:
                    expected = ["output_write=0", "host: result matches"]
                    expected += ["rootfs_write=0", "rootfs test"] if mode == "rw" else ["rootfs_write=1", "probe.txt missing"]
                for line in expected:
                    need(line in log, path, f"нет строки {line}")
                if mode == "ro":
                    need(any("Read-only file system" in line for line in log), path, "нет отказа файловой системы")
                n += 1
    return n


def check_network():
    n = 0
    for folder in batches("network", 3):
        run = folder.name.removeprefix("network-local-")
        for engine in engines:
            server = (folder / f"{engine}-server.log").read_text().splitlines()
            for mode in ("allowed", "none", "control"):
                path = folder / f"{engine}-{mode}.txt"
                tag = f"{run}-{engine}-{mode}"
                log = path.read_text().splitlines()
                need(any("?run=" + tag in line for line in log), path, "не совпала метка клиента")
                hits = [line for line in server if f"?run={tag} " in line]
                if mode == "none":
                    need("exit=1" in log and any("Network unreachable" in line for line in log) and not hits,
                         path, "нет ожидаемого отказа или сервер получил запрос")
                else:
                    need("exit=0" in log and "network test" in log and len(hits) == 1 and ' 200 ' in hits[0],
                         path, "нет файла у клиента либо HTTP 200 на сервере")
                n += 1
    return n


def rows(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def check_memory():
    seen, discrepancies = set(), []
    for folder in batches("memory", 2):
        kernel = (folder / "kernel-oom.log").read_text().splitlines()
        key = lambda r: (r["engine"], r["limit_MiB"], r["repeat"])
        states = {key(r): r for r in rows(folder / "states.tsv")}
        for summary in rows(folder / "summary.tsv"):
            case = key(summary)
            need(case not in seen, folder, f"повтор строки {case}")
            seen.add(case)
            engine, limit, repeat = case
            state = states.pop(case)
            path = folder / f"{folder.name}-{engine}-{limit}-{repeat}.log"
            log = path.read_text().splitlines()
            need(f"memory.max={int(limit)*1024**2} memory.swap.max=0" in log, path, "параметры памяти не совпали")
            need(state["Status"] == "exited" and state["ExitCode"] == summary["exit"]
                 and state["OOMKilled"] == summary["oom"], path, "сводка расходится с inspect")
            done = "completed=160MiB" in log
            need(done == (summary["completed"] == "yes") == (limit == "256"), path, "не совпал результат нагрузки")
            need(state["ExitCode"] == ("0" if done else "137"), path, "неожиданный код завершения")
            if not done:
                ident = state["Id"]
                prefix = "docker-" if engine == "docker" else "libpod-"
                events = [line for line in kernel if "constraint=CONSTRAINT_MEMCG" in line
                          and re.search(r"oom_memcg=[^,]*/" + prefix + ident + r"[.]scope,", line)]
                need(len(events) == 1, path, "нет однозначной записи OOM по полному ID")
                pid = re.search(r"task=python,pid=(\d+),", events[0]).group(1)
                when = events[0].split(" kernel:", 1)[0]
                need(any(line.startswith(when + " kernel:") and f"Killed process {pid} (python)" in line
                         for line in kernel), path, "нет сообщения об остановке процесса с тем же PID")
                if state["OOMKilled"] == "false":
                    discrepancies.append(f"{engine}, {limit} МиБ, повтор {repeat}")
        need(not states, folder, "лишние записи inspect")
    expected = {(e,q,n) for e in engines for q in ("128","256") for n in ("1","2","3")}
    need(seen == expected, "memory", "набор повторов неполон")
    return len(seen), discrepancies


if __name__ == "__main__":
    try:
        a, b = check_files("files"), check_files("rootfs")
        c = check_network()
        d, mismatches = check_memory()
        print(f"Входной каталог: {a}; корневая ФС: {b}; сеть: {c}; память: {d}.")
        print(f"Всего проверено запусков: {a+b+c+d}.")
        for case in mismatches:
            print(f"OOM в ядре при OOMKilled=false: {case}.")
    except (OSError, ValueError, KeyError, AttributeError) as error:
        raise SystemExit(f"Проверка не пройдена: {error}")
