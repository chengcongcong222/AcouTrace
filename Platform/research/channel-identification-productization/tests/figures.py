"""Rebuild the two print panels from the archived CSVs. Set CJK_FONT on other hosts."""
import csv, os
from pathlib import Path
import numpy as np
import matplotlib as mpl
mpl.use("Agg")
from matplotlib import pyplot as plt, font_manager
from PIL import Image
font=os.environ.get('CJK_FONT','/mnt/c/Windows/Fonts/msyh.ttc')
font_manager.fontManager.addfont(font)
teal,ink,orange,blue='#087658','#153646','#c35415','#336691'
plt.rcParams.update({'font.family':[font_manager.FontProperties(fname=font).get_name(),'DejaVu Sans'],'font.size':9,'axes.titlesize':10,'xtick.labelsize':8,'ytick.labelsize':8,'legend.fontsize':8,'axes.unicode_minus':False,'axes.edgecolor':teal,'axes.labelcolor':ink,'text.color':ink,'xtick.color':ink,'ytick.color':ink,'legend.frameon':False,'svg.hashsalt':'acoutrace-rc-g9','svg.fonttype':'path','axes.axisbelow':True})
root=Path(os.environ['SHOTS'])
def read(name):
    with (root/(name+'.csv')).open() as f:
        return list(csv.DictReader(f))
def save(fig,name):
    fig.savefig(root/(name+'.svg'),metadata={'Date':None})
    svg=root/(name+'.svg')
    svg.write_text(''.join(line.rstrip()+'\n' for line in svg.read_text().splitlines()))
    fig.savefig(root/(name+'.png'),dpi=900)
    with Image.open(root/(name+'.png')) as image:
        assert image.width in (5952,5953) and abs(image.info['dpi'][0]-900)<.01
    plt.close(fig)
labels=['基础声场','参考响应','辨识响应','辨识 +26 dB']
rows=read('groups')
assert [r['variant'] for r in rows]==['geometry','reference','estimate','estimate_loss_26dB']
fig,(left,right)=plt.subplots(1,2,figsize=(5953/900,3.05))
fig.subplots_adjust(left=.085,right=.98,top=.82,bottom=.23,wspace=.28)
fig.suptitle('指定链路 N1 → N0 的接收与应用结果',y=.98,fontsize=11)
for ax in (left,right):
    ax.set_xticks(range(4),labels,rotation=20,ha='right')
    ax.grid(axis='y',alpha=.18)
snr=[float(r['n1_mean_snr_db']) for r in rows]
left.bar(range(4),snr,color=[blue,blue,teal,orange],width=.65)
left.axhline(0,color=ink,linewidth=.65)
left.set(ylabel='指定链路平均 SNR / dB',ylim=(-15,21))
for i,s in enumerate(snr):
    left.text(i,s+(1 if s>=0 else -1),format(s,'.2f'),va='bottom' if s>=0 else 'top',ha='center',fontsize=8)
for j,(key,c,label) in enumerate([('deliveries',teal,'目标交付次数'),('fusions',orange,'融合次数')]):
    y=[int(r[key]) for r in rows]
    x=np.arange(4)+.19*(2*j-1)
    bars=right.bar(x,y,color=c,width=.36,label=label)
    right.bar_label(bars,padding=2,fontsize=8)
right.set(ylim=(0,26),ylabel='全网计数 / 次',yticks=[0,5,10,15,20])
right.legend(ncol=2,loc='upper center',handlelength=1,columnspacing=1)
save(fig,'delivery')
fig,(left,right)=plt.subplots(1,2,figsize=(5953/900,3.08))
fig.subplots_adjust(left=.082,right=.98,top=.77,bottom=.20,wspace=.34)
fig.suptitle('附加损耗与融合窗口变化',y=.97,fontsize=11)
cycles=read('cycles')
for i,(ax,entry) in enumerate(zip((left,right),rows[-2:])):
    data=[r for r in cycles if r['variant']==entry['variant']]
    x=[int(r['commit_ns'])/1e9 for r in data]
    ax.set(xlim=(5,65),ylim=(0,10.3),xticks=x,yticks=list(range(0,11,2)),xlabel='通信周期结束时刻 / s',ylabel='累计观测条数及独立来源数')
    ax.set_title(['辨识响应 · 0 dB','辨识响应 · 附加 26 dB'][i])
    ax.grid(axis='y',alpha=.18)
    for j,(k,col) in enumerate([('observations_at_commit',teal),('distinct_sources',blue)]):
        bars=ax.bar(np.array(x)+2.5*(2*j-1),[int(r[k]) for r in data],color=col,width=4.8,label=['观测','来源'][j])
        ax.bar_label(bars,fontsize=8,padding=1)
    for t,r in zip(x,data):
        if r['window_s']:
            ax.text(t,9.1,f"{int(float(r['window_s']))} s",color=orange,ha='center',fontsize=8)
fig.legend(*left.get_legend_handles_labels(),loc='lower center',ncol=2,bbox_to_anchor=(.28,-.01),handlelength=1)
fig.text(.53,.029,'橙色数字为当次有效融合窗口时长',color=orange,fontsize=8)
save(fig,'fusion-windows')
