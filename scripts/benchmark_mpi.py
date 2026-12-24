"""Запускать на client из ~/courseworksupercomp. Только стандартная библиотека."""
import csv
import hashlib
import math
import os
from pathlib import Path
import subprocess
import time

ROOT = Path.cwd()
OUT = ROOT / "results/mpi"
CONFIGS = {"seq": ["cn01"], "mpi1x2": ["cn01", "cn01"],
           "mpi2x1": ["cn01", "cn02"], "mpi3x1": ["cn01", "cn02", "cn03"]}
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


def trial(mode):
    hosts = CONFIGS[mode]
    folder = "build/trial_" + mode
    args = ["data/dataset.csv", folder, "5"]
    if mode == "seq":
        cmd = SSH + ["cd ~/courseworksupercomp && ./build/sequential " + " ".join(args)]
    else:
        spec = "cn01:2" if mode == "mpi1x2" else ",".join(hosts)
        # Для двух локальных процессов достаточно общей памяти Open MPI 5.
        transport = ["--mca", "btl", "self,sm"] if mode == "mpi1x2" else []
        cmd = ["mpirun", *transport, "-np", str(len(hosts)), "--host", spec,
               "--map-by", "slot", "--bind-to", "none", "-x", "OMP_NUM_THREADS",
               "--wdir", str(ROOT), "./build/mpi", *args]
    start = time.monotonic()
    p = run(cmd)
    wall = time.monotonic() - start
    if mode != "seq":
        for rank, host in enumerate(hosts):
            if f"rank={rank} host={host} OMP_NUM_THREADS=1" not in p.stderr:
                raise ValueError(p.stderr)
    row, = csv.DictReader(p.stdout.splitlines())
    digest, table = run(SSH + [f"cd ~/courseworksupercomp/{folder} && "
                               "sha256sum assignments.csv && cat clusters.csv"]).stdout.split("\n",1)
    return row, wall, digest.split()[0], table, p.stderr


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    os.environ["OMP_NUM_THREADS"] = "1"
    modes = list(CONFIGS)
    with (OUT/"times.csv").open("w") as times, (OUT/"checks.csv").open("w") as checks:
        print("round,mode,assignments_sha256,clusters_sha256", file=checks)
        for r in range(6):
            shift = r % len(modes)
            for mode in modes[shift:]+modes[:shift]:
                print("round", r, mode, flush=True)
                row, wall, digest, table, log = trial(mode)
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
                    (OUT/f"{mode}_clusters.csv").write_text(table)

    print("DONE")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        print(e.stderr, flush=True)
        raise
