"""Independent checks of stored results. Run from the repository root."""
from pathlib import Path
import csv
import hashlib
import math
import statistics
import subprocess

p = Path("results/comparison")
out = Path("results/analysis")
out.mkdir(exist_ok=True)
def require(valid, reason):
    if not valid:
        raise ValueError(reason)

def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))

def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1048576),b""):
            h.update(block)
    return h.hexdigest()

def close(x,y):
    return math.isclose(float(x),float(y),rel_tol=1e-9,abs_tol=1e-9)

for record in Path("results/checksums.sha256").read_text().splitlines():
    sha,name=record.split()
    require(digest(Path(name))==sha,name)
subprocess.run(["make","verify"],check=True)
sha=digest(Path("build/seq/assignments.csv"))
require(sha==Path("results/cn01/assignments.sha256").read_text().split()[0],"assignment hash")
quartiles = read(Path("build/seq/quartiles.csv"))
saved = read(out/"quartiles.csv")
require(len(quartiles) == len(saved) == 15, "quartile rows")
for actual, reference in zip(quartiles, saved):
    require((actual["cluster"], actual["feature"]) == (reference["cluster"], reference["feature"]), "quartile order")
    for field in ("q25", "median", "q75", "mean"):
        require(close(actual[field], reference[field]), (actual["cluster"], actual["feature"], field))
runs=read(p/"times.csv")
checks=read(p/"checks.csv")
summary=read(p/"summary.csv")
ref=read(Path("build/seq/clusters.csv"))
require(len(ref)==5 and sum(int(c["count"]) for c in ref)==855954,"reference")
workers=dict(seq=1,omp1=1,omp2=2,mpi1x2=2,mpi2x1=2,mpi3x1=3,hybrid2x2=4,hybrid3x2=6)
require(len(runs)==40 and len(checks)==48 and len(summary)==8,"run counts")
require({r['mode'] for r in summary}==set(workers),"modes")
for records, first in ((checks, 0), (runs, 1)):
    expected = {(str(n), mode) for n in range(first, 6) for mode in workers}
    require({(r["round"], r["mode"]) for r in records} == expected, "rounds and modes")
require(all(c["assignments_sha256"]==sha for c in checks),"different labels")
for r in runs:
    require([int(r[k]) for k in ("rows","mba","k","iterations")]==[958524,855954,5,69],r)
    require(close(r["sse"],sum(float(c["sse"]) for c in ref)),r)
    require(float(r['wall_s'])>=float(r['total_s'])>0,r)
logs={}
for line in (p/'placement.log').read_text().splitlines():
    if line.startswith('round '):
        _,n,m=line.split()
        block=logs[(n,m)]=[]
    elif line.startswith(('rank=','threads=')):
        block.append(dict(item.split('=') for item in line.split()))
for c in checks:
    mode=c['mode']
    block=logs[(c['round'],mode)]
    if mode.startswith('omp'):
        require(block==[dict(threads=mode[-1])],block)
    if mode.startswith(('mpi','hybrid')):
        threads=2 if mode.startswith('hybrid') else 1
        hosts=['cn01','cn01'] if mode=='mpi1x2' else ['cn01','cn02','cn03'][:workers[mode]//threads]
        require(sorted((int(r['rank']),r['host']) for r in block)==list(enumerate(hosts)),block)
        require(all(int(r['OMP_NUM_THREADS'])==int(r['team'])==threads for r in block),block)
        require(sum(int(r['rows']) for r in block)==958524 and sum(int(r['mba']) for r in block)==855954,block)
def avg(mode,key):
    return statistics.mean(float(r[key]) for r in runs if r['mode']==mode)
with (out/'timing.csv').open('w') as f:
    w=csv.writer(f,lineterminator='\n')
    cols=['load_s','normalize_s','kmeans_s','stats_s','save_s','total_s','wall_s']
    w.writerow(['mode',*cols,'wall_min','wall_max','wall_sd','overhead_s'])
    for r in summary:
        mode=r['mode']
        values=[float(t['wall_s']) for t in runs if t['mode']==mode]
        require(sorted(int(t['round']) for t in runs if t['mode']==mode)==list(range(1,6)),mode)
        cs=[c for c in checks if c['mode']==mode]
        require([int(c['round']) for c in cs]==list(range(6)),mode)
        table=p/(mode+'_clusters.csv')
        require(digest(table)==cs[-1]['clusters_sha256'],mode)
        rows=read(table)
        require(len(rows)==5,mode)
        for a,b in zip(rows,ref):
            for k in b:
                require(close(a[k],b[k]),(mode,k))
        require(int(r['workers'])==workers[mode],mode)
        for key,mean,speed,eff in [('total_s','mean_s','speedup','efficiency_pct'),('wall_s','mean_wall_s','wall_speedup','wall_efficiency_pct')]:
            t=avg(mode,key)
            ratio=avg('seq',key)/t
            for field,v in [(mean,t),(speed,ratio),(eff,100*ratio/workers[mode])]:
                require(abs(float(r[field])-v)<5.1e-7,(mode,field))
        w.writerow([mode,*[f'{v:.6f}' for v in [*[avg(mode,k) for k in cols],min(values),max(values),statistics.stdev(values),avg(mode,'wall_s')-avg(mode,'total_s')]]])
print("PASS: input hash, assignments, 48 runs, placement, 40 timing records, 8 summaries, quartiles and final cluster tables")
