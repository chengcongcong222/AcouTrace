"""Plot public channel estimates only. Stored trial index carries no paired cycle identity."""
from figures import OUT, GREEN, INK, ORANGE, figure, save
import numpy as np


def plot():
    rows = np.genfromtxt(OUT/'public/green.csv',delimiter=',',names=True,dtype=None,encoding='utf8')
    i = rows['green_index_zero_based']
    if not np.array_equal(i,np.arange(64)) or not (rows['pairing']=='UNPAIRED').all():
        raise ValueError('Expected the unpaired 64-trial Green summary')
    fig,a = figure(2,1,100)
    for ax,metric,name,color,marker in [
        (a[0,0],'rms_spread_ms','时延均方根扩展',GREEN,'o'),
        (a[1,0],'central_90_width_ms','累计功率 5% 至 95% 的时延跨度',ORANGE,'s')]:
        y = rows[metric]
        ax.plot(i,y,marker,ms=3.8,mfc='none',color=color)
        med = np.median(y)
        ax.axhline(med,color=INK,ls='--',lw=.8,label=f'中位数 {med:.2f} ms')
        span = max(float(np.ptp(y)),.01)
        ax.set(title=name,ylabel='时长 / ms',xticks=[0,8,16,24,32,40,48,56,63],
               xlim=(-1,64),ylim=(y.min()-.2*span,y.max()+.45*span))
        ax.legend(loc='upper left')
    a[1,0].set(xlabel='Green 文件内记录序号（从 0 起）')
    save(fig,'green')


if __name__=='__main__':
    plot()
