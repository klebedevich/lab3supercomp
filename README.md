# Параллельная кластеризация астероидов главного пояса

Курсовая работа сравнивает четыре реализации K-means на C в восьми режимах запуска. Программа распределяет 855 954 астероида по пяти группам на основе большой полуоси, эксцентриситета и наклонения орбиты.

[Воспроизведение эксперимента](REPRODUCE.md) · [Отчёт в PDF](report/report.pdf) · [Результаты восьми режимов](results/comparison/summary.csv)

## Структура репозитория

### Программы и сборка

| Файл | Назначение |
|---|---|
| [Makefile](Makefile) | Сборка четырёх программ и проверка эталона |
| [src/sequential.c](src/sequential.c) | Точка входа для последовательной версии и OpenMP |
| [src/mpi.c](src/mpi.c) | Точка входа для MPI и MPI + OpenMP, обмен данными между процессами |
| [src/dataset.c](src/dataset.c) | Чтение CSV по участкам и отбор объектов класса MBA |
| [src/kmeans.c](src/kmeans.c) | Стандартизация, выбор центров K-means++ и итерации K-means |
| [src/results.c](src/results.c) | Расчёт статистики групп и запись результатов |
| [src/asteroids.h](src/asteroids.h) | Типы данных и объявления основных функций |
| [src/distributed.h](src/distributed.h) | Функции чтения участка, выбора центров и объединения результатов |
| [src/results.h](src/results.h) | Структуры и функции для итоговой статистики |

### Скрипты

| Файл в [scripts/](scripts/) | Назначение |
|---|---|
| [benchmark_mpi.py](scripts/benchmark_mpi.py) | Измерения на кластере, проверка результатов и сводка по режимам |
| [verify.py](scripts/verify.py) | Независимая проверка меток, центров и суммы квадратов ошибок |
| [audit.py](scripts/audit.py) | Сверка сохранённых измерений, размещения процессов и итоговых таблиц |
| [check_k.py](scripts/check_k.py) | Проверка влияния числа групп и выбора начальных центров |

### Результаты и отчёт

| Путь | Содержимое |
|---|---|
| [results/comparison/summary.csv](results/comparison/summary.csv) | Время, ускорение и эффективность из таблицы 12 на с. 22 |
| [results/comparison/times.csv](results/comparison/times.csv) | 40 измерений без прогревов |
| [results/comparison/checks.csv](results/comparison/checks.csv), [placement.log](results/comparison/placement.log) | Контрольные суммы и журнал размещения для всех 48 запусков |
| [results/comparison/](results/comparison/) | Описание серии и файлы `*_clusters.csv` со статистикой групп по режимам |
| [results/checksums.sha256](results/checksums.sha256), [results/mba_stats.csv](results/mba_stats.csv) | Контрольная сумма исходного CSV и статистика выборки MBA |
| [results/analysis/](results/analysis/) | Устойчивость групп и время по этапам |
| [results/local/](results/local/), [results/cn01/](results/cn01/), [results/mpi/](results/mpi/) | Предварительные и отдельные серии измерений |
| [report/report.pdf](report/report.pdf) | Отчёт с блок-схемами, результатами и командами запуска |

Каталоги `data/` с исходными данными и `build/` с исполняемыми файлами и результатами запусков создаются локально и не входят в Git.
