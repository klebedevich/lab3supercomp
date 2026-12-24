"""Запускать на client из ~/courseworksupercomp. Только стандартная библиотека."""
import argparse
import csv
import hashlib
import math
import os
from pathlib import Path
import subprocess
import time
import statistics

ROOT = Path.cwd()
CONFIGS = {"seq": ["cn01"], "mpi1x2": ["cn01", "cn01"],
           "mpi2x1": ["cn01", "cn02"], "mpi3x1": ["cn01", "cn02", "cn03"]}
EXTRA = {"omp1": ["cn01"], "omp2": ["cn01"],
         "hybrid2x2": ["cn01", "cn02"], "hybrid3x2": ["cn01", "cn02", "cn03"]}
SSH = ["ssh", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes", "cn01"]


def run(cmd):
    return subprocess.run(cmd, text=True, capture_output=True, timeout=600, check=True)


def check_numbers(row, expected):
    if row.keys() != expected.keys():
        raise ValueError("Different CSV columns")
    for key, value in row.items():
        other = expected[key]
        if value == other or key.endswith("_s"):
            continue
        if key in ("rows", "mba", "k", "iterations", "cluster", "count", "diameter_n", "albedo_n"):
            raise ValueError(f"Different {key}: {value} vs {other}")
        if not math.isclose(float(value), float(other), rel_tol=1e-9, abs_tol=1e-9):
            raise ValueError(f"Different {key}: {value} vs {other}")


def trial(mode, hosts, prefix):
    folder = "build/" + prefix + "_" + mode
    hybrid = mode.startswith("hybrid")
    threads = 2 if hybrid or mode == "omp2" else 1
    os.environ["OMP_NUM_THREADS"] = str(threads)
    args = ["data/dataset.csv", folder, "5"]
    if mode.startswith("omp"):
        cmd = SSH + [f"cd ~/courseworksupercomp && OMP_NUM_THREADS={threads} "
                     "OMP_DYNAMIC=FALSE ./build/openmp " + " ".join(args)]
    elif mode == "seq":
        cmd = SSH + ["cd ~/courseworksupercomp && ./build/sequential " + " ".join(args)]
    else:
        spec = "cn01:2" if mode == "mpi1x2" else ",".join(hosts)
        # Для двух локальных процессов достаточно общей памяти Open MPI 5.
        transport = ["--mca", "btl", "self,sm"] if mode == "mpi1x2" else []
        mapping = "ppr:1:node" if hybrid else "slot"
        binary = "./build/hybrid" if hybrid else "./build/mpi"
        cmd = ["mpirun", *transport, "-np", str(len(hosts)), "--host", spec,
               "--map-by", mapping, "--bind-to", "none", "-x", "OMP_NUM_THREADS",
               "--wdir", str(ROOT), binary, *args]
    start = time.monotonic()
    p = run(cmd)
    wall = time.monotonic() - start
    row, = csv.DictReader(p.stdout.splitlines())
    if mode.startswith("omp"):
        if f"threads={threads}" not in p.stderr.splitlines():
            raise ValueError(p.stderr)
    elif mode != "seq":
        reports = [dict(field.split("=",1) for field in line.split())
                   for line in p.stderr.splitlines() if line.startswith("rank=")]
        reports.sort(key=lambda item: int(item["rank"]))
        if len(reports) != len(hosts):
            raise ValueError(p.stderr)
        for rank, (host, info) in enumerate(zip(hosts, reports)):
            if (int(info["rank"]) != rank or info["host"] != host
                    or int(info["OMP_NUM_THREADS"]) != threads or int(info["team"]) != threads):
                raise ValueError(p.stderr)
        for key in ("rows","mba"):
            if sum(int(info[key]) for info in reports) != int(row[key]):
                raise ValueError(f"Wrong partition size for {key}")
    digest, table = run(SSH + [f"cd ~/courseworksupercomp/{folder} && "
                               "sha256sum assignments.csv && cat clusters.csv"]).stdout.split("\n",1)
    return row, wall, digest.split()[0], table, p.stderr


def summary(out, configs):
    with (out/"times.csv").open() as src:
        data = list(csv.DictReader(src))
    with (out/"summary.csv").open("w") as dest:
        writer = csv.writer(dest, lineterminator="\n")
        writer.writerow(["mode","workers","mean_s","speedup","efficiency_pct",
                         "mean_wall_s","wall_speedup","wall_efficiency_pct"])
        for mode, hosts in configs.items():
            runs = [r for r in data if r["mode"] == mode]
            workers = len(hosts)*(2 if mode.startswith("hybrid") or mode == "omp2" else 1)
            avg, wall = (statistics.mean(float(r[k]) for r in runs) for k in ("total_s","wall_s"))
            if mode == "seq":
                baseline, outer = avg, wall
            writer.writerow([mode, workers, *(f"{v:.6f}" for v in (
                avg, baseline/avg, 100*baseline/avg/workers, wall, outer/wall, 100*outer/wall/workers))])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true", help="Include OpenMP and hybrid runs")
    args = parser.parse_args()
    out = ROOT / ("results/comparison" if args.all else "results/mpi")
    prefix = "comparison" if args.all else "trial"
    out.mkdir(parents=True, exist_ok=True)
    configs = {**CONFIGS, **EXTRA} if args.all else CONFIGS
    modes = list(configs)
    with (out/"times.csv").open("w") as times, (out/"checks.csv").open("w") as checks:
        print("round,mode,assignments_sha256,clusters_sha256", file=checks)
        for r in range(6):
            shift = r % len(modes)
            for mode in modes[shift:]+modes[:shift]:
                print("round", r, mode, flush=True)
                row, wall, digest, table, log = trial(mode, configs[mode], prefix)
                clusters = list(csv.DictReader(table.splitlines()))
                if r == 0 and mode == "seq":
                    ref, ref_hash, ref_clusters = row, digest, clusters
                    writer = csv.writer(times, lineterminator="\n")
                    writer.writerow(["round","mode",*ref,"wall_s"])
                if digest != ref_hash or len(clusters) != 5:
                    raise ValueError("Different assignments or cluster count")
                check_numbers(row, ref)
                for a, b in zip(clusters, ref_clusters):
                    check_numbers(a, b)
                print(r,mode,digest,hashlib.sha256(table.encode()).hexdigest(),
                      sep=",",file=checks,flush=True)
                if r:
                    writer.writerow([r,mode,*row.values(),f"{wall:.6f}"])
                    times.flush()
                if log:
                    print(log, end="", flush=True)
                if r == 5:
                    (out/f"{mode}_clusters.csv").write_text(table)

    summary(out, configs)
    print("DONE")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        print(e.stderr, flush=True)
        raise
