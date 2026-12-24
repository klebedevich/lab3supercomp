"""Read the original catalog and placement logs. Run from the project root."""
from pathlib import Path
from collections import Counter
import csv
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

out = Path("report/figures")
out.mkdir(exist_ok=True, parents=True)
navy, green, orange = '#23548a', '#087965', '#ad4c23'
plt.rcParams.update({'font.size': 11, 'text.color': '#163049',
                     'axes.spines.top': False, 'axes.spines.right': False,
                     'axes.spines.left': False, 'axes.spines.bottom': False,
                     'xtick.color': '#163049', 'ytick.color': '#163049',
                     'axes.labelcolor': '#163049'})
def style(ax, direction):
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    ax.grid(axis=direction, color='#d9dfe6', lw=.7)
    for axis in (ax.xaxis, ax.yaxis):
        axis.set_major_formatter(FuncFormatter(lambda v, _: f'{v:g}'.replace('.', ',')))

def save(fig, name):
    fig.savefig(out / (name+'.png'), dpi=220, bbox_inches='tight', pad_inches=.1)
    plt.close(fig)

counts = Counter()
x = np.empty((855954, 3))
n = 0
with open('data/dataset.csv', newline='') as f:
    reader = csv.reader(f)
    header = next(reader)
    cls, a, e, i = [header.index(key) for key in ('class','a','e','i')]
    for row in reader:
        key = row[cls].strip()
        counts[key] += 1
        if key == 'MBA':
            x[n] = row[a], row[e], row[i]
            n += 1
total = sum(counts.values())
assert total == 958524 and n == len(x) and np.isfinite(x).all()
print(counts, np.median(x, axis=0))
fig, (left, right) = plt.subplots(1, 2, figsize=(10, 3.1), layout='constrained')
left.pie([n, total-n], colors=[navy,orange], startangle=90,
         wedgeprops={'width':.24, 'edgecolor':'white'})
left.text(0, 0, f'MBA\n{100*n/total:.2f} %'.replace('.',','), ha='center',
          va='center', color=navy, fontsize=16, weight='bold')
left.set_title('Весь каталог · 958 524 записи')
rest = counts.copy()
del rest['MBA']
popular = rest.most_common(5)
popular.append(('Прочие', total-n-sum(v for _, v in popular)))
style(right,'x')
for j, (name, value) in enumerate(popular):
    right.barh(j,value/1000,height=.6,color=orange)
    right.text(value/1000+.7,j,f'{value:,}'.replace(',',' '),va='center')
right.set_yticks(range(len(popular)),[t[0] for t in popular])
right.invert_yaxis()
right.set_xlim(0,popular[0][1]/1000*1.26)
right.set_title('Вне MBA · 102 570 записей')
right.set_xlabel('Тысяч объектов')
save(fig,'classes')

fig, axes = plt.subplots(1,3, figsize=(10,3.45),layout='constrained')
for ax, values, title, bins in zip(axes,x.T,['Большая полуось, а.е.', 'Эксцентриситет', 'Наклон, °'],
                                  [np.linspace(2,3.2,49),np.linspace(0,.48,49),np.arange(0,32)]):
    style(ax,'y')
    freq, _ = np.histogram(values,bins)
    if ax == axes[2]:
        freq[-1] += (values > bins[-1]).sum()
        ax.set_xticks([0,10,20,30],['0','10','20','30+'])
        print('i >= 30', (values >= 30).sum())
    elif ax == axes[0]:
        ax.set_xticks([2,2.3,2.6,2.9,3.2])
    assert freq.sum() == n
    ax.bar(bins[:-1],freq/1000,width=np.diff(bins)*.95,align='edge',color=green)
    ax.axvline(np.median(values),color=orange, lw=1.8,ls='--')
    ax.set_xlabel(title)
axes[0].set_ylabel('Тысяч объектов')
save(fig, 'histograms')

blocks = {}
for line in Path('results/comparison/placement.log').read_text().splitlines():
    if line.startswith('round '):
        _, run, mode = line.split()
    elif mode in ('mpi3x1','hybrid3x2') and line.startswith('rank='):
        info = dict(v.split('=') for v in line.split())
        blocks.setdefault((run, mode), {})[info['host']] = (int(info['rows']), int(info['mba']))
assert len(blocks) == 12 and all(v == blocks['0','mpi3x1'] for v in blocks.values())
nodes = sorted(blocks['0','mpi3x1'].items())
assert [sum(v[j] for _,v in nodes) for j in (0,1)] == [total,n]
fig, ax = plt.subplots(figsize=(9,2.55),layout='constrained')
style(ax, 'x')
for j,(node,(rows,mba)) in enumerate(nodes):
    ax.barh(j,mba/1000,.55,color=navy,label='Объекты MBA' if j==0 else None)
    ax.barh(j,(rows-mba)/1000,.55,left=mba/1000,color='#e39850',label='Исключённые строки' if j==0 else None)
    ax.text(mba/1000-5,j,f'{mba:,}'.replace(',',' '),color='white',va='center',ha='right')
    ax.text(rows/1000+4,j,f'{rows:,}'.replace(',',' '),va='center')
ax.set_yticks(range(3),[t[0] for t in nodes])
ax.set_xlim(0,370)
ax.invert_yaxis()
ax.legend(frameon=False,ncol=2,loc='lower center',bbox_to_anchor=(.5,1))
ax.set_xlabel('Тысяч строк')
save(fig, 'balance')
