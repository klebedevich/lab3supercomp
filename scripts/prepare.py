"""Prepare the MBA sample on the host using only the Python standard library."""
import csv
import hashlib
import math
from pathlib import Path
from statistics import fmean, pstdev

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/dataset.csv"
TARGET = ROOT / "data/mba.csv"
FEATURES = ("a", "e", "i")
OPTIONAL = ("diameter", "albedo")
COLUMNS = ("id", *FEATURES, *OPTIONAL)


def prepare():
    values = {key: [] for key in FEATURES + OPTIONAL}
    ids = set()
    total = 0
    tmp = TARGET.with_suffix(".tmp")
    with SOURCE.open(encoding="utf-8-sig", newline="") as src, tmp.open("w", newline="") as out:
        reader = csv.reader(src)
        header = next(reader)
        index = {key: header.index(key) for key in (*COLUMNS, "class")}
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(COLUMNS)
        for row in reader:
            total += 1
            if len(row) != len(header):
                raise ValueError(f"Unexpected column count on line {reader.line_num}")
            if row[index["class"]].strip() != "MBA":
                continue
            item = {key: row[index[key]].strip() for key in COLUMNS}
            if not item["id"] or item["id"] in ids:
                raise ValueError(f"Missing or duplicate id on line {reader.line_num}")
            ids.add(item["id"])
            for key in values:
                if not item[key] and key in OPTIONAL:
                    continue
                number = float(item[key])
                if not math.isfinite(number):
                    raise ValueError(f"Non-finite {key} on line {reader.line_num}")
                values[key].append(number)
            if not (values["a"][-1] > 0 and 0 <= values["e"][-1] < 1
                    and 0 <= values["i"][-1] <= 180):
                raise ValueError(f"Unexpected orbital elements on line {reader.line_num}")
            writer.writerow(item[key] for key in COLUMNS)
    if not ids:
        raise ValueError("Empty MBA sample")
    tmp.replace(TARGET)
    print(f"Rows: {total}, MBA: {len(ids)} ({len(ids)/total:.2%}), excluded: {total-len(ids)}")
    results = ROOT / "results"
    results.mkdir(exist_ok=True)
    with (results / "mba_stats.csv").open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["column", "valid", "missing", "min", "max", "mean", "std_population"])
        for key, x in values.items():
            stats = [min(x), max(x), fmean(x), pstdev(x)] if x else [""] * 4
            writer.writerow([key, len(x), len(ids)-len(x), *stats])
    with (results / "checksums.sha256").open("w") as out:
        for path in (SOURCE, TARGET):
            digest = hashlib.sha256()
            with path.open("rb") as f:
                for block in iter(lambda: f.read(1024*1024), b""):
                    digest.update(block)
            print(digest.hexdigest(), path.relative_to(ROOT), sep="  ", file=out)


if __name__ == "__main__":
    prepare()
