"""Draw only reconciled Worker measurements. Values at zero remain visible."""
import numpy as np
from plot_base import read,figure,save,ink,green,orange
from common import P

cfg=P['worker']
data=read('matrix/groups.csv')
labels=['几何声场','参考响应','反演响应','反演 + 26 dB 损耗']
palette=[ink,'#599289',green,orange]
x=np.arange(3)
fig,ax=figure(2,2,108)
for a,key,title,unit,limit in zip(ax.flat,['n1_mean_snr_db','errors','deliveries','fusions'],
        ['指定链路 · 平均接收信噪比','目标链路 · 载荷错误','目标链路 · 成功交付','应用层 · 融合输出'],
        ['dB','bit / 4 800 bit','帧 / 40 帧','次 / 8 轮'],[None,None,40,8]):
    for i,variant in enumerate(cfg['variants']):
        y=np.array([float(r[key]) for r in data if r['variant']==variant])
        pos=x+(i-1.5)*.19
        a.bar(pos,y,width=.17,color=palette[i],label=labels[i],zorder=3)
        if key=='errors':
            a.scatter(pos,y,marker='_',s=16,color=palette[i],zorder=4)
            a.set_yscale('symlog',linthresh=1)
            a.set(ylim=(-.15,3200),yticks=[0,1,10,100,1000],yticklabels=['0','1','10','100','1000'])
        elif limit:
            a.set_ylim(0,limit*1.13)
        else:
            a.axhline(0,color=ink,lw=.6)
    a.set(xticks=x,xticklabels=['37.61','54','64'],ylabel=unit,title=title)
    a.grid(False,axis='x')
fig.supxlabel('噪声谱级 / dB re 1 μPa²/Hz',fontsize=9)
fig.legend(*ax[0,0].get_legend_handles_labels(),loc='outside upper center',ncols=4,
           handlelength=1.1,columnspacing=1.5)
save(fig,'matrix')

fig,a=figure(2,1,95)
rows=read('matrix/cycles.csv')
for panel,variant in zip(a,['estimate','estimate_loss_26dB']):
    group=[r for r in rows if int(r['seed'])==612161 and r['noise_psd_db']=='37.61' and r['variant']==variant]
    for r in group:
        stop=int(r['commit_ns'])/1e9
        panel.bar(stop-7,int(r['accepted']),width=9,color=green,alpha=.87)
        panel.text(stop-7,1.5,r['accepted']+' 条',ha='center',va='center',color='white',fontsize=9)
        if r['fusion']:
            start=stop-float(r['window_s'])
            panel.annotate('',(stop,6.5),(start,6.5),
                           arrowprops=dict(arrowstyle='<->',color=orange,lw=1.3))
            panel.text((start+stop)/2,7.0,f"{int(stop-start)} s · {r['observations_at_commit']} 条 / {r['distinct_sources']} 源",
                       va='bottom',ha='center',color=ink,fontsize=8)
            panel.scatter([stop],[6.5],color=orange,s=14)
    label='原增益' if variant=='estimate' else '附加 26 dB 损耗'
    panel.set(xlim=(-1,57),ylim=(0,9),xticks=[0,14,28,42,56],yticks=[0,2,4,5],ylabel='本轮采纳 / 条',
              title='N1 → N0 反演响应 · '+label)
a[-1].set_xlabel('仿真时间 / s')
save(fig,'accumulation')
