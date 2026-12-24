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
