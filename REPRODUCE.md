# Как повторить восемь режимов из таблицы 12

Все команды выполняются в Bash на **client** от обычного пользователя. При первой ошибке дальнейшие шаги откладываются до устранения причины. Для полной серии достаточно шагов 1, 2 и 6. Шаги 3–5 описывают одиночные запуски с отдельными каталогами результатов.

## 1. Подготовка

- Стенд в отчёте — Debian 13 ARM64, GCC 14.2 и Open MPI 5.0.7. На `client` нужны GCC с поддержкой C11 и OpenMP, Make, Open MPI 5 с `mpicc` и `mpirun`, Python 3.9+, SSH и SCP. Математические функции подключаются через системную библиотеку `libm` (флаг `-lm`). Все скрипты используют только стандартную библиотеку Python. Git нужен только для клонирования.
- На cn01, cn02 и cn03 по два vCPU и 1,5 ГиБ ОЗУ. Нужны совместимые архитектура и библиотеки, среда Open MPI 5, libgomp, SSH, sha256sum и cmp. Компилятор нужен только на client.
- Для запуска нужны разрешение имён узлов, доступ по SSH без пароля с проверенными ключами хостов и одинаковый абсолютный путь к домашнему каталогу на всех машинах. Ожидаемый вывод `hostname` на вычислительных узлах — `cn01`, `cn02` и `cn03` соответственно.

### Копия проекта

Для архива достаточно распаковки в домашний каталог на `client`. Скрипт ожидает путь `~/courseworksupercomp/Makefile` без дополнительной вложенности. В архиве нет каталога Git и исходного CSV. Для распакованной копии следующий блок с Git пропускается.

Вариант получения проекта из GitHub при отсутствии распакованной копии

```bash
cd ~
git clone https://github.com/klebedevich/coursework-supercomputers.git courseworksupercomp
```

### Проверка стенда

```bash
cd ~/courseworksupercomp
command -v gcc make mpicc mpirun python3
mpirun --version
for h in cn01 cn02 cn03; do
  ssh -o BatchMode=yes "$h" 'hostname; nproc; echo "$HOME"'
done
```

Источник данных — [Asteroid Dataset на Kaggle](https://www.kaggle.com/datasets/sakhawat18/asteroid-dataset). При наличии `curl` и `unzip` следующий блок скачивает архив, извлекает CSV и проверяет его контрольную сумму. При ручной загрузке достаточно поместить файл в `data/dataset.csv` и выполнить последнюю команду блока.

```bash
mkdir -p data
url=https://www.kaggle.com/api/v1/datasets/download
curl -fLsS "$url/sakhawat18/asteroid-dataset" -o data/asteroids.zip
unzip -n data/asteroids.zip dataset.csv -d data
head -n 1 results/checksums.sha256 | sha256sum -c -
```

Ожидаемый результат — `data/dataset.csv: OK`. Размер файла составляет 456 576 403 байта. При несовпадении контрольной суммы возможна другая версия CSV. Команда `unzip -n` сохраняет уже существующий файл.

## 2. Сборка и копирование

Команды заменяют одноимённые файлы на узлах. Если на всех узлах уже есть проверенная копия CSV, строку `scp data/dataset.csv` можно пропустить. При успешной проверке появляются три сообщения `OK`, затем имена всех трёх узлов в произвольном порядке.

```bash
cd ~/courseworksupercomp
make build/sequential build/openmp build/mpi build/hybrid
for h in cn01 cn02 cn03; do
  ssh "$h" "mkdir -p '$PWD/build' '$PWD/data'" || break
  scp data/dataset.csv "$h:$PWD/data/" || break
  scp build/mpi build/hybrid "$h:$PWD/build/" || break
  head -n 1 results/checksums.sha256 |
    ssh "$h" "cd '$PWD' && sha256sum -c -" || break
done
scp build/sequential build/openmp "cn01:$PWD/build/"
mpirun -np 3 --host cn01,cn02,cn03 --map-by ppr:1:node \
  --bind-to none hostname
```

## 3. seq, omp1, omp2

На cn01 запускаются последовательно эталон и два режима OpenMP с одним и двумя потоками. В каждом примере последний аргумент 5 задаёт число групп. Начальное значение генератора 42 зафиксировано в src/kmeans.c.

```bash
ssh cn01 'cd ~/courseworksupercomp &&
  ./build/sequential data/dataset.csv build/demo_seq 5'
ssh cn01 'cd ~/courseworksupercomp &&
  OMP_NUM_THREADS=1 OMP_DYNAMIC=FALSE ./build/openmp \
  data/dataset.csv build/demo_omp1 5'
ssh cn01 'cd ~/courseworksupercomp &&
  OMP_NUM_THREADS=2 OMP_DYNAMIC=FALSE ./build/openmp \
  data/dataset.csv build/demo_omp2 5'
```

## 4. mpi1x2, mpi2x1, mpi3x1

Во всех трёх режимах действует `OMP_NUM_THREADS=1`. Первая команда `mpirun` запускает два процесса на `cn01`, вторая — по одному на двух узлах, третья — по одному на трёх. Транспорт `sm` рассчитан на Open MPI 5.

```bash
export OMP_NUM_THREADS=1
mpirun --mca btl self,sm -np 2 --host cn01:2 --map-by slot \
  --bind-to none -x OMP_NUM_THREADS --wdir "$PWD" \
  ./build/mpi data/dataset.csv build/demo_mpi1x2 5

mpirun -np 2 --host cn01,cn02 --map-by slot \
  --bind-to none -x OMP_NUM_THREADS --wdir "$PWD" \
  ./build/mpi data/dataset.csv build/demo_mpi2x1 5

mpirun -np 3 --host cn01,cn02,cn03 --map-by slot \
  --bind-to none -x OMP_NUM_THREADS --wdir "$PWD" \
  ./build/mpi data/dataset.csv build/demo_mpi3x1 5
```

## 5. hybrid2x2, hybrid3x2

На каждом из двух или трёх узлов работает один процесс с двумя потоками. В диагностике каждому процессу соответствуют отдельные значения `host` и `rank`, у всех процессов ожидается `team=2`.

```bash
export OMP_NUM_THREADS=2
mpirun -np 2 --host cn01,cn02 --map-by ppr:1:node \
  --bind-to none -x OMP_NUM_THREADS --wdir "$PWD" \
  ./build/hybrid data/dataset.csv build/demo_hybrid2x2 5

mpirun -np 3 --host cn01,cn02,cn03 --map-by ppr:1:node \
  --bind-to none -x OMP_NUM_THREADS --wdir "$PWD" \
  ./build/hybrid data/dataset.csv build/demo_hybrid3x2 5
```

После восьми одиночных запусков команда `cmp` сверяет назначения каждого астероида с эталоном. При полном совпадении появляются семь строк с `OK`. Файлы `assignments.csv` и `clusters.csv` находятся на `cn01` в каталоге `build/demo_<режим>/`.

```bash
ssh cn01 'cd ~/courseworksupercomp/build || exit 1
  for m in omp1 omp2 mpi1x2 mpi2x1 mpi3x1 hybrid2x2 hybrid3x2; do
    cmp demo_seq/assignments.csv "demo_$m/assignments.csv" || exit 1
    echo "$m OK"
  done'
```

## 6. Полная серия и проверка

После шагов 1 и 2 серия запускается на `client`. Скрипт перезаписывает `results/comparison/` на `client` и `build/comparison_*` на `cn01`. Перед запуском Python команда `cp` сохраняет исходные результаты. Признак успешного копирования — вывод пути к резервной копии. Флаг `--all` включает восемь режимов, без него запускаются четыре.

```bash
cd ~/courseworksupercomp
out=results/comparison
backup=$(mktemp -d build/reference.XXXXXX)
cp -R "$out" "$backup/" && echo "$backup/comparison"
python3 scripts/benchmark_mpi.py --all > "$out/placement.log" 2>&1
tail -n 5 "$out/placement.log"
cat "$out/summary.csv"
```

Строка `DONE` в конце `placement.log` подтверждает завершение серии. При ошибке причина отражается в журнале, а `summary.csv` может содержать результаты предыдущей серии. Каждый режим выполняется шесть раз, раунд 0 служит прогревом. Следующий блок использует переменную `out` из того же терминала.

```bash
wc -l "$out/times.csv" "$out/checks.csv" "$out/summary.csv"
tail -n +2 "$out/checks.csv" | cut -d, -f3 | sort -u
head -n 1 results/cn01/assignments.sha256
cat "$out/hybrid3x2_clusters.csv"
```

- С заголовками ожидается 41, 49 и 9 строк соответственно. У всех 48 запусков должна быть одна контрольная сумма назначений, совпадающая с первым полем results/cn01/assignments.sha256.
- Для каждого запуска ожидаются 958 524 записи, 855 954 объекта MBA, 5 групп, 69 итераций и SSE около 985 198,030. Скрипт проверяет размещение, метки и численности, для вещественных результатов допуск 1e-9.
- Строки `summary.csv` сопоставляются с таблицей 12 по полю `mode`. Первые три показателя — `mean_s`, `speedup`, `efficiency_pct`. Следующие три — `mean_wall_s`, `wall_speedup`, `wall_efficiency_pct`. В отчёте время округлено до трёх знаков после запятой, ускорение и эффективность — до двух. Внешнее время включает запуск SSH или MPI и зависит от стенда и нагрузки.

## 7. Проверка сохранённых результатов без кластера

Для проверки нужна чистая копия проекта с исходным `data/dataset.csv` и сохранёнными результатами, а также Make, компилятор C и Python 3.9+. Команда `make verify` запускает эталон и проверяет метки, центры и SSE по исходному CSV. Квартили для рисунка 12 рассчитываются в `build/seq/quartiles.csv`. Полная проверка включает этот шаг и сверку квартилей с сохранёнными значениями. Она также сверяет журналы, контрольные суммы, таблицы групп и расчёт времени.

```bash
python3 scripts/audit.py
```

При успешной проверке последняя строка начинается с `PASS`. Скрипт обновляет `results/analysis/timing.csv`.

## 8. Дополнительная проверка числа групп

Для исследования устойчивости из раздела 5 достаточно компилятора C и Python 3.9+. Скрипт выполняет 45 запусков последовательной программы с разными значениями K и начальными значениями генератора. Результаты обновляются в `results/analysis/`. Файл `seeds.csv` содержит 45 измерений SSE, а `stability.csv` — 20 попарных значений ARI для K = 3 и K = 5. В общую серию измерений эти запуски не входят.

```bash
python3 scripts/check_k.py
```
