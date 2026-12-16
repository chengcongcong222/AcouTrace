import csv
import os
import numpy as np
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt,font_manager
from common import ROOT,OUT
font=os.environ.get('CJK_FONT','/mnt/c/Windows/Fonts/simhei.ttf')
font_manager.fontManager.addfont(font)
green,ink,orange='#147250','#193740','#bd5017'
plt.rcParams.update({'font.family':[font_manager.FontProperties(fname=font).get_name(),'DejaVu Sans'],
    'font.size':9,'xtick.labelsize':8,'ytick.labelsize':8,'axes.titlesize':10,'legend.fontsize':8,
    'axes.unicode_minus':False,'axes.edgecolor':green,'axes.grid':True,'grid.alpha':.22,
    'legend.frameon':False,'svg.hashsalt':'g6','lines.linewidth':1.05})


def read(file):
    with (OUT/file).open() as stream:
        return list(csv.DictReader(stream))


def figure(r,c,h):
    return plt.subplots(r,c,figsize=(168/25.4,h/25.4),layout='constrained')


def save(fig,name):
    (ROOT/'figures').mkdir(exist_ok=True)
    fig.savefig(ROOT/f'figures/{name}.svg',metadata={'Date':None})
    svg=ROOT/f"figures/{name}.svg"
    svg.write_text("\n".join(line.rstrip() for line in svg.read_text().splitlines())+"\n")
    fig.savefig(ROOT/f'figures/{name}.png',dpi=900,facecolor='white')
    plt.close(fig)


if __name__=='__main__':
    fig,a=figure(2,2,112)
    for col,(mode,color,title) in enumerate([('snapshot',green,'固定快照'),('time_varying',orange,'时变回放')]):
        v=[r for r in read('green/metrics.csv') if r['mode']==mode]
        for i,trial in enumerate((0,31,63)):
            z=[r for r in v if int(r['trial'])==trial]
            a[0,col].plot([4,24,44],[float(r['prediction_nmse_db']) for r in z],['o-','s--','^:'][i],
                            color=[ink,green,orange][i],ms=4,label=str(trial))
        a[0,col].set(title=title+' · 留出下扫频',xticks=[4,24,44],xlabel='训练起点 / s',ylabel='预测 NMSE / dB')
        a[0,col].margins(y=.35)
        a[0,col].legend(ncol=3,loc='upper center',handlelength=1.4,columnspacing=.8)
        t,y,z=np.loadtxt(OUT/f'green/{mode}_excerpt.csv',delimiter=',',skiprows=1).T
        a[1,col].plot(t/36,y,color=color,label='回放',lw=.6)
        a[1,col].plot(t/36,z-y,'--',color=ink,label='预测残差',lw=.7)
        a[1,col].margins(y=.38)
        a[1,col].set(title=title+' · 记录 0，起点 4 s',xlim=(20,25),xlabel='留出波形时间 / ms',ylabel='相对幅度')
        a[1,col].legend(ncol=2,loc='upper center')
    save(fig,'green-replay')
