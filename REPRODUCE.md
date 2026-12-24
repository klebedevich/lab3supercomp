# Как повторить восемь режимов из таблицы 12

Все команды выполняются в Bash на **client** от обычного пользователя. Остановитесь при первой ошибке. Для полного эксперимента достаточно шагов 1, 2 и 6. Шаги 3–5 показывают отдельные запуски и сохраняют их отдельно от измерительной серии.

## 1. Подготовка

- Стенд в отчёте — Debian 13 ARM64, GCC 14.2 и Open MPI 5.0.7. На client нужны Git, GCC с OpenMP, Make, mpicc, mpirun, Python 3 (стандартная библиотека), SSH и SCP.
- На cn01, cn02 и cn03 по два vCPU и 1,5 ГиБ ОЗУ. Нужны совместимые архитектура и библиотеки, среда Open MPI 5, libgomp, SSH, sha256sum и cmp. Компилятор нужен только на client.
- Проверьте разрешение имён, SSH по ключу между участниками запуска без запроса пароля, известные ключи хостов и одинаковый абсолютный путь домашнего каталога. Имена из hostname должны точно совпадать с cn01, cn02 и cn03.
- Для новой копии клонируйте проект именно под именем courseworksupercomp. Если каталог уже подготовлен, пропустите git clone и перейдите в корень проекта.

```bash
cd ~
git clone https://github.com/klebedevich/lab3supercomp.git \
  courseworksupercomp
cd ~/courseworksupercomp
git rev-parse HEAD
command -v gcc make mpicc mpirun python3
mpirun --version
for h in cn01 cn02 cn03; do
  ssh -o BatchMode=yes "$h" 'hostname; nproc; echo "$HOME"'
done
```

Скачайте [Asteroid Dataset](https://www.kaggle.com/datasets/sakhawat18/asteroid-dataset). При ручной загрузке положите dataset.csv в data и выполните последнюю команду проверки. При наличии curl и unzip выполните весь блок.

```bash
mkdir -p data
url=https://www.kaggle.com/api/v1/datasets/download
curl -fLsS "$url/sakhawat18/asteroid-dataset" -o data/asteroids.zip
unzip -n data/asteroids.zip dataset.csv -d data
head -n 1 results/checksums.sha256 | sha256sum -c -
```

Ожидается `data/dataset.csv: OK`, размер 456 576 403 байта. CSV не входит в Git. Если проверка не прошла, сравните версию и имя файла. unzip -n сохраняет уже существующий файл.

## 2. Сборка и копирование

Команды заменяют одноимённые файлы на узлах. При наличии проверенного CSV на всех узлах можно пропустить строку scp для данных. Убедитесь, что есть три сообщения OK, затем по одному имени каждого узла в любом порядке.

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

Задайте OMP_NUM_THREADS=1 перед запуском любого из трёх примеров. В порядке следования команд идут два процесса на cn01, по одному на двух узлах, затем по одному на трёх. Транспорт sm рассчитан на Open MPI 5.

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

По одному процессу с двумя потоками на каждом из двух или трёх узлов. В диагностике проверьте host, rank и team=2.

```bash
export OMP_NUM_THREADS=2
mpirun -np 2 --host cn01,cn02 --map-by ppr:1:node \
  --bind-to none -x OMP_NUM_THREADS --wdir "$PWD" \
  ./build/hybrid data/dataset.csv build/demo_hybrid2x2 5

mpirun -np 3 --host cn01,cn02,cn03 --map-by ppr:1:node \
  --bind-to none -x OMP_NUM_THREADS --wdir "$PWD" \
  ./build/hybrid data/dataset.csv build/demo_hybrid3x2 5
```

После всех одиночных запусков сравните с эталоном назначения каждого астероида. Ожидаются семь строк с OK. На cn01 в build/demo_ИМЯ находятся assignments.csv и clusters.csv.

```bash
ssh cn01 'cd ~/courseworksupercomp/build || exit 1
  for m in omp1 omp2 mpi1x2 mpi2x1 mpi3x1 hybrid2x2 hybrid3x2; do
    cmp demo_seq/assignments.csv "demo_$m/assignments.csv" || exit 1
    echo "$m OK"
  done'
```

## 6. Полная серия и проверка

Сохраните исходные результаты на client. Проверьте путь резервной копии перед запуском Python. Скрипт перезаписывает results/comparison на client и build/comparison_* на cn01. Для повторений нужны те же шаги 1 и 2, без ручных прогонов. Без флага --all запускаются лишь четыре режима.

```bash
cd ~/courseworksupercomp
out=results/comparison
backup=$(mktemp -d build/reference.XXXXXX)
cp -R "$out" "$backup/" && echo "$backup/comparison"
python3 scripts/benchmark_mpi.py --all > "$out/placement.log" 2>&1
tail -n 5 "$out/placement.log"
cat "$out/summary.csv"
```

Дождитесь DONE в конце журнала. При ошибке проверьте placement.log, не используйте предыдущую сводку. Каждый режим выполняется шесть раз, раунд 0 служит прогревом. Выполните проверку в том же терминале, где задали переменную out.

```bash
wc -l "$out/times.csv" "$out/checks.csv" "$out/summary.csv"
tail -n +2 "$out/checks.csv" | cut -d, -f3 | sort -u
head -n 1 results/cn01/assignments.sha256
cat "$out/hybrid3x2_clusters.csv"
```

- С заголовками ожидается 41, 49 и 9 строк соответственно. У всех 48 запусков должна быть одна контрольная сумма назначений, совпадающая с первым полем results/cn01/assignments.sha256.
- Для каждого запуска ожидаются 958 524 записи, 855 954 объекта MBA, 5 групп, 69 итераций и SSE около 985 198,030. Скрипт проверяет размещение, метки и численности, для вещественных результатов допуск 1e-9.
- В summary.csv сопоставьте строки по mode. Первые три показателя таблицы — mean_s, speedup, efficiency_pct. Следующие три — mean_wall_s, wall_speedup, wall_efficiency_pct. Для таблицы округлите время до трёх знаков, ускорение и эффективность до двух. Внешнее время включает запуск SSH или MPI. Точное время зависит от стенда и его нагрузки.
- Для проверки опубликованных измерений без запуска кластера используйте отдельную чистую копию с исходным CSV и сохранёнными результатами. Выполните `python3 scripts/prepare.py`, затем `python3 scripts/audit.py`. Потребуются Make, компилятор C и Python 3.9+. Это повторит эталон и проверит журналы, метки, итоговые таблицы и расчёт времени.
