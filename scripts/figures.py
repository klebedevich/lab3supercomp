"""Rebuild the report graphs from measurements and assignment files."""
from pathlib import Path
import csv
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

out=Path('report/figures')
out.mkdir(exist_ok=True,parents=True)
p=Path('results/analysis')
def read(path):
    with open(path) as f: return list(csv.DictReader(f))
def save(fig,name):
    fig.savefig(out/(name+'.png'),dpi=220,bbox_inches='tight',pad_inches=.12)
    plt.close(fig)
def number(x,d=2):return f'{x:.{d}f}'.replace('.',',')
def style(ax,axis='x'):
    ax.grid(axis=axis,color='#d9dfe6',linewidth=.7)
    ax.set_axisbelow(True)
    ax.tick_params(length=0,pad=5)
    getattr(ax,axis+'axis').set_major_formatter(FuncFormatter(lambda x,pos:f'{x:g}'.replace('.',',')))
plt.rcParams.update({'font.size':11,'axes.spines.top':False,'axes.spines.right':False,
                     'axes.spines.left':False,'axes.spines.bottom':False,'axes.labelcolor':'#163049',
                     'xtick.color':'#163049','ytick.color':'#163049','text.color':'#163049'})
blue,teal,orange='#23548a','#087965','#bf502e'
colors=[blue,teal,orange,'#745496','#a77009']
x=np.loadtxt('data/mba.csv',delimiter=',',skiprows=1,usecols=(1,2,3))
group=np.loadtxt('build/seq/assignments.csv',delimiter=',',skiprows=1,usecols=1,dtype=int)
means=np.array([x[group==i].mean(0) for i in range(1,6)])
with (p/'quartiles.csv').open('w') as f:
    w=csv.writer(f,lineterminator='\n')
    w.writerow(['cluster','feature','q25','median','q75','mean'])
    for i in range(5):
        for j,key in enumerate(['a','e','i']):
            vals=x[group==i+1,j]
            w.writerow([i+1,key,*np.quantile(vals,[.25,.5,.75]),vals.mean()])
fig,axes=plt.subplots(1,3,figsize=(10,3.35),layout='constrained')
for j,ax in enumerate(axes):
    style(ax)
    for c in range(5):
        q,m,r=np.quantile(x[group==c+1,j],[.25,.5,.75])
        ax.plot([q,r],[c,c],color=colors[c],lw=5,solid_capstyle='round')
        ax.plot(m,c,'o',mec='white',ms=9,color=colors[c])
    ax.set_yticks(range(5),[f'К{i}' for i in range(1,6)] if j==0 else ['']*5)
    ax.set_ylim(4.5,-.5)
    ax.set_title(['Большая полуось, а.е.','Эксцентриситет','Наклон, °'][j],fontsize=12)
    ax.set_xlim([(2.1,3.2),(0,.32),(0,23)][j])
save(fig,'quartiles')
fig,axes=plt.subplots(1,2,figsize=(10,4),layout='constrained')
sample=np.random.default_rng(42).choice(len(x),30000,replace=False)
for j,ax in enumerate(axes,1):
    style(ax)
    ax.scatter(x[sample,0],x[sample,j],s=1.4,c=np.array(colors)[group[sample]-1],alpha=.55,linewidths=0)
    for c,(a,e,i) in enumerate(means):
        ax.text(a,[e,i][j-1],str(c+1),color='white',ha='center',va='center',weight='bold',
                bbox=dict(boxstyle='circle,pad=.23',fc=colors[c],ec='white'))
    ax.set_xlabel('Большая полуось, а.е.')
    ax.set_ylabel(['Эксцентриситет','Наклон, °'][j-1])
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x,p:f'{x:g}'.replace('.',',')))
save(fig,'orbits')
names=['Эталон','OpenMP, 1 поток','OpenMP, 2 потока','MPI, 1 узел × 2','MPI, 2 узла × 1','MPI, 3 узла × 1','Гибрид, 2 × 2','Гибрид, 3 × 2']
order=['seq','omp1','omp2','mpi1x2','mpi2x1','mpi3x1','hybrid2x2','hybrid3x2']
s={r['mode']:r for r in read('results/comparison/summary.csv')}
t={r['mode']:r for r in read(p/'timing.csv')}
y=np.arange(8)
fig,ax=plt.subplots(figsize=(9,4.1))
style(ax)
a=np.array([float(s[k]['mean_s']) for k in order])
wall=np.array([float(s[k]['mean_wall_s']) for k in order])
ax.barh(y,a,.58,color=blue,label='Программа')
ax.barh(y,wall-a,.58,left=a,color='#e39850',label='Дополнительное время запуска')
for i,v in enumerate(wall):
    ax.text(v+.05,i,number(v,3),va='center')
ax.set_yticks(y,names);ax.invert_yaxis();ax.set_xlim(0,3.32)
ax.set_xlabel('Время, с');ax.legend(loc='lower right',frameon=False,fontsize=10)
save(fig,'times')
fig,axes=plt.subplots(1,2,figsize=(10,4),layout='constrained')
for j,ax in enumerate(axes):
    style(ax)
    for h,key in enumerate(['speedup','wall_speedup'] if j==0 else ['efficiency_pct','wall_efficiency_pct']):
        vals=[float(s[k][key]) for k in order]
        ax.plot(vals,y+(.11 if h else -.11),'o' if h else 's',ms=7,color=[blue,orange][h],label=['В программе','С запуском'][h])
    ax.set_yticks(y,names if not j else ['']*8);ax.set_ylim(7.6,-.6)
    ax.set_xlim(0,5.1 if not j else 110)
    ax.set_xlabel(['Ускорение, раз','Эффективность, %'][j])
axes[0].legend(frameon=False,loc='upper right')
save(fig,'speed')
seeds=read(p/'seeds.csv')
fig,ax=plt.subplots(figsize=(8.6,3.6))
style(ax,'y')
ks=np.arange(2,11)
for seed in sorted({r['seed'] for r in seeds}):
    vals=[float(r['sse'])/1e6 if r['sse'] else np.nan for r in seeds if r['seed']==seed]
    ax.plot(ks,vals,'o-',lw=1.4,ms=5,color=blue if seed=='42' else '#85b5a4',
            zorder=3 if seed=='42' else 1,label={'42':'Старт 42','7':'Другие старты'}.get(seed))
ax.set_xticks(ks);ax.set_xlabel('Число групп K');ax.set_ylabel('SSE, млн');ax.legend(frameon=False)
save(fig,'k')
