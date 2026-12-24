"""Repeat the actual C implementation with different seeds, without editing src."""
import csv
import subprocess
import itertools
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
work = ROOT / "build/k_check"
out = ROOT / "results/analysis"
work.mkdir(parents=True, exist_ok=True)
out.mkdir(parents=True, exist_ok=True)
src = (ROOT / "src/kmeans.c").read_text()
token = "uint32_t seed = 42;"
if src.count(token) != 1:
    raise ValueError("Check the initialization in kmeans.c")
def pairs(counts):
    return sum(n * (n - 1) // 2 for n in counts)


def ari(x, y):
    if len(x) != len(y) or len(x) < 2:
        raise ValueError("Invalid assignment sizes")
    shared = pairs(Counter(zip(x, y)).values())
    a = pairs(Counter(x).values())
    b = pairs(Counter(y).values())
    expected = float(a * b) / (len(x) * (len(x) - 1) / 2)
    denominator = (a + b) / 2 - expected
    return (shared - expected) / denominator if denominator else 1.0


labels = {3:{},5:{}}
with (out/'seeds.csv').open('w') as f:
    w = csv.writer(f,lineterminator='\n')
    w.writerow(['k','seed','iterations','sse','min_count','max_count'])
    for seed in [42,7,19,73,101]:
        (work/'kmeans.c').write_text(src.replace(token, f"uint32_t seed = {seed};"))
        subprocess.run(['cc','-O3','-std=c11','-ffp-contract=off','-Isrc','src/sequential.c',
                        'src/dataset.c','src/results.c',str(work/'kmeans.c'),'-lm','-o',str(work/'seq')],cwd=ROOT,check=True)
        for k in range(2,11):
            run=subprocess.run([work/'seq',ROOT/'data/dataset.csv',work/'run',str(k)],
                               capture_output=True,text=True,timeout=600)
            if run.returncode:
                if "No convergence" not in run.stderr: raise RuntimeError(run.stderr)
                w.writerow([k,seed,'>300','','',''])
                print(k,seed,run.stderr,flush=True)
                continue
            r,=csv.DictReader(run.stdout.splitlines())
            with (work/'run/clusters.csv').open() as table:
                sizes=[int(v['count']) for v in csv.DictReader(table)]
            if sum(sizes)!=855954 or len(sizes)!=k: raise ValueError(sizes)
            w.writerow([k,seed,r['iterations'],r['sse'],min(sizes),max(sizes)])
            f.flush()
            if k in labels:
                import shutil
                shutil.copyfile(work/'run/clusters.csv',out/f'k{k}_seed{seed}.csv')
                with (work/'run/assignments.csv').open() as assignments:
                    rows = csv.reader(assignments)
                    next(rows)
                    labels[k][seed] = bytes(int(row[1]) for row in rows)
        print('Finished seed',seed,flush=True)
with (out/'stability.csv').open('w') as f:
    w=csv.writer(f,lineterminator='\n')
    w.writerow(['k','seed1','seed2','adjusted_rand_index'])
    for k, group in labels.items():
        for a,b in itertools.combinations(group,2):
            w.writerow([k,a,b,ari(group[a],group[b])])
