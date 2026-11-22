# Повторный запуск

Команды выполнял из корня проекта в Bash. На ВМ уже были настроены rootless Docker и Podman. Новые журналы пишутся в `results/`, старые лежат отдельно в `evidence/`.

### Подготовка

Сначала проверяю режим обоих движков. Контейнеры запускаются из локальных образов с `--pull=never`.

```sh
mkdir -p results
docker --version
podman --version
docker info --format '{{.SecurityOptions}} {{.CgroupVersion}}'
podman info --format '{{.Host.Security.Rootless}} {{.Host.CgroupsVersion}}'
```

Если образов ещё нет, можно скачать их в Docker и передать в Podman:

```sh
set -o pipefail
for image in docker.io/library/alpine:3.22 docker.io/library/python:3.13-alpine; do
    docker pull "$image" &&
        docker save "$image" | podman load || break
done
```

### Файлы

```sh
bash scripts/run-files.sh
bash scripts/run-rootfs.sh
```

Каждый сценарий проходит оба движка и оба режима один раз. Для трёх повторов запустите пару команд трижды по очереди. Сценарии создают рабочие каталоги под `data/` и журналы под `results/`. В первом тесте сравните строки `write`, `delete` и блок `host check`, во втором сравните `rootfs_write` с `output_write`.

### Локальная сеть

Сценарий ожидает в каждом движке сеть `course-net` и работающий сервер `course-http`. Ниже команды для чистого стенда, где эти имена свободны. У серверов одинаковые имена, но разные сети и отдельное состояние в каждом движке. Файл [check.txt](../fixtures/http/check.txt) содержит строку `network test` с переводом строки.

```sh
for engine in docker podman; do
    "$engine" network create course-net || break
    "$engine" run -d --name course-http --pull=never --network course-net \
        --read-only --cap-drop ALL --security-opt no-new-privileges \
        -v "$PWD/fixtures/http:/srv:ro" docker.io/library/python:3.13-alpine \
        python -u -m http.server 8080 --bind 0.0.0.0 --directory /srv || break
done
docker logs course-http
podman logs course-http
```

Когда оба сервера запущены, выполните `bash scripts/run-network-local.sh`. Для трёх повторов серверы можно оставить работающими и запустить сценарий ещё два раза. В каждом повторе клиент обращается по IP: из общей сети, с отключённой сетью и снова из общей сети. Журнал сервера накапливается; запросы разных повторов различаются по метке в URL.

### Память

```sh
bash scripts/run-memory.sh
```

Сценарий рассчитан на три повтора. Если код завершения или поле OOM отличается от ожидаемого, он останавливается и оставляет журнал. На учебном стенде все четыре варианта первого повтора успели выполниться; остановка произошла после Podman при 128 МиБ из-за `OOMKilled=false`. Причину установили по полному ID группы в журнале ядра. Затем для повторов 2 и 3 использовали `bash scripts/run-memory-rest.sh`. Этот второй сценарий сохраняет оба значения поля OOM при коде 137. Если первый сценарий прошёл все три повтора, второй не нужен. При другой ошибке сначала проверьте текущий журнал.

Файл `summary.tsv` хранит итог каждого запуска. Сама программа перед выделением памяти печатает `memory.max` и `memory.swap.max`. Для разбора нового аварийного завершения возьмите полный ID из сохранённого файла `*-inspect.json` и по нему найдите `oom_memcg` в журнале ядра за время опыта.

### Процессор

Для диагностического блока использовалась команда `bash scripts/run-cpu-block.sh`. Сценарий меняет порядок шести условий, сохраняет его в `order.txt` и измеряет два рабочих процесса из Debian. Для нативного контроля те же рабочие процессы запускались в пользовательской области systemd с `CPUQuota=100%`, без Docker и Podman; данные читал [measure-native.py](../scripts/measure-native.py).

При номинальном интервале 20 с два нативных опыта дали интервалы 20,006 и 41,357 с и оценки 1,76050 и 1,72705 ядра соответственно. Единичный результат или незаконченный блок на этой ВМ не доказывает, что один движок быстрее другого.
