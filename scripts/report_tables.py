"""Regenerate the LaTeX measurement tables from checked CSV files."""
from pathlib import Path
import csv

def read(path):
    with Path('results',path+'.csv').open() as f:
        return list(csv.DictReader(f))

def write(name, rows, digits):
    with Path('report', name+'.tex').open('w') as out:
        for mode in 'seq omp1 omp2 mpi1x2 mpi2x1 mpi3x1 hybrid2x2 hybrid3x2'.split():
            values=rows[mode]
            assert len(values)==len(digits)
            fields=[f'{float(v):.{d}f}'.replace('.',',') for v,d in zip(values,digits)]
            print(' & '.join([mode]+fields)+r'\\',file=out)

summary=read('comparison/summary')
timing=read('analysis/timing')
times=read('comparison/times')
write('summary',{r['mode']:[r[k] for k in ('mean_s','speedup','efficiency_pct','mean_wall_s','wall_speedup','wall_efficiency_pct')] for r in summary}, [3,2,2]*2)
write('stages',{r['mode']:[r[k+'_s'] for k in ('load','normalize','kmeans','stats','save')] for r in timing}, [4]*5)
write('rounds',{r['mode']:[x['wall_s'] for x in sorted(times,key=lambda x:int(x['round'])) if x['mode']==r['mode']]+[r['wall_sd']] for r in timing}, [4]*6)

def write_checks():
    checks = read('comparison/checks')
    ref = next(c['assignments_sha256'] for c in checks if c['mode']=='seq')
    with Path('report/checks.tex').open('w') as out:
        for mode in 'seq omp1 omp2 mpi1x2 mpi2x1 mpi3x1 hybrid2x2 hybrid3x2'.split():
            runs = [r for r in times if r['mode']==mode]
            hashes = [c['assignments_sha256'] for c in checks if c['mode']==mode]
            values = {(int(r['mba']), int(r['iterations']),round(float(r['sse']),3)) for r in runs}
            if len(values)!=1 or len(runs)!=5 or len(hashes)!=6 or hashes.count(ref)!=6:
                raise ValueError(mode)
            n, iters, sse = values.pop()
            amount = f'{n:,}'.replace(',',r'\,')
            error = f'{sse:,.3f}'.replace(',',r'\,').replace('.',',')
            print(f'{mode} & {amount} & {iters} & {error} & {hashes.count(ref)} из {len(hashes)}'+r'\\',file=out)

write_checks()
write('internal',{r['mode']:[x['total_s'] for x in sorted(times,key=lambda x:int(x['round'])) if x['mode']==r['mode']] for r in timing}, [4]*5)
