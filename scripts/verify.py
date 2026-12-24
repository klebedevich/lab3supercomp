"""Check the C output independently against the original asteroid catalogue."""
import csv
import math
import statistics
from array import array
import sys
from itertools import zip_longest
from pathlib import Path


def check(condition, message):
    if not condition:
        raise ValueError(message)


def verify(reference, output):
    keys = ("a", "e", "i", "diameter", "albedo")
    with open(output / "clusters.csv") as f:
        clusters = list(csv.DictReader(f))
    with open(Path(__file__).resolve().parents[1] / "results/mba_stats.csv") as f:
        stats = {r["column"]: r for r in csv.DictReader(f)}
    sd = [float(stats[key]["std_population"]) for key in keys[:3]]
    centers = [tuple(float(row[key]) for key in keys[:3]) for row in clusters]
    totals = [[0.0]*5 for _ in clusters]
    counts = [[0]*5 for _ in clusters]
    sse = [0.0]*len(clusters)
    features = [[array("d") for _ in keys[:3]] for _ in clusters]
    n = 0
    with open(reference, encoding="utf-8-sig", newline="") as src, open(output / "assignments.csv") as labels:
        records = (row for row in csv.DictReader(src) if row["class"].strip() == "MBA")
        for row, label in zip_longest(records, csv.DictReader(labels)):
            if row is not None:
                row = {key: row[key].strip() for key in ("id", *keys)}
            check(row and label and row["id"] == label["id"], f"ID mismatch at record {n+1}")
            c = int(label["cluster"])-1
            check(0 <= c < len(clusters), "Invalid label")
            a, e, i = (float(row[k]) for k in keys[:3])
            for column, value in zip(features[c], (a, e, i)):
                column.append(value)
            distances = [((a-x)/sd[0])**2 + ((e-y)/sd[1])**2 + ((i-z)/sd[2])**2
                         for x, y, z in centers]
            check(distances[c] <= min(distances)+1e-10, f"Wrong cluster for {row['id']}")
            sse[c] += distances[c]
            for j, key in enumerate(keys):
                if row[key]:
                    totals[c][j] += float(row[key])
                    counts[c][j] += 1
            n += 1
    check(n == int(stats["a"]["valid"]), "Unexpected number of records")
    for c, cluster in enumerate(clusters):
        check(int(cluster["cluster"]) == c+1, "Wrong group ID")
        check(math.isclose(sse[c], float(cluster["sse"]), rel_tol=1e-9), "SSE mismatch")
        check(abs(float(cluster["percent"])-100*counts[c][0]/n) < 1e-7, "Share mismatch")
        for j, key in enumerate(keys):
            count = counts[c][j]
            check(count == int(cluster["count" if j < 3 else key+"_n"]), "Count mismatch")
            value = cluster[key if j < 3 else key+"_mean"]
            if count:
                check(math.isclose(totals[c][j]/count, float(value), rel_tol=1e-9),
                      f"Mean mismatch: cluster {c+1}, {key}")
            else:
                check(not value, "Missing mean must be blank")
    with (output / "quartiles.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["cluster", "feature", "q25", "median", "q75", "mean"])
        for group, columns in enumerate(features, 1):
            for name, values in zip(keys, columns):
                quartiles = statistics.quantiles(values, method="inclusive")
                writer.writerow([group, name, *quartiles, statistics.fmean(values)])
    print(f"Verified {n} IDs, nearest centers, counts, means and SSE for {len(clusters)} clusters")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
