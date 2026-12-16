"""Generate the verification and ns-3 comparison figures from CSV records."""
import csv
import json
import numpy as np
from figures import OUT, INK, GREEN, ORANGE, figure, save
from inventory import ROOT


def data(name):
    with (OUT/name).open() as f:
        return list(csv.DictReader(f))


def checks():
    native=data('publication/native.csv')
    fig,a=figure(1,3,72)
    labels=['参考','估计']
    for k,d in enumerate(native):
        x=.2+k*.6
        a[0,0].bar(x,-float(d['grid_nmse_db']),width=.38,color=(INK,GREEN)[k])
        a[0,0].text(x,-float(d['grid_nmse_db'])+5,f"{-float(d['grid_nmse_db']):.1f}",ha='center')
        t=float(d['first_ns'])/1e6
        u=float(d['tail_ns'])/1e6
        a[0,1].bar(x,t,width=.38,color=GREEN,label='首达' if not k else None)
        a[0,1].bar(x,u,width=.38,bottom=t,color=ORANGE,hatch='//',label='拖尾' if not k else None)
        a[0,1].text(x,t+u+1.3,f'{t+u:.3f}',ha='center',fontsize=8)
        a[0,2].bar(x,1e15*float(d['relative_l2']),width=.38,color=(INK,GREEN)[k])
        a[0,2].text(x,1e15*float(d['relative_l2'])+.1,f"{float(d['relative_l2'])*1e15:.3f}",ha='center')
    for ax in a.flat:
        ax.set_xticks([.2,.8],labels)
        ax.set_xlim(-.16,1.16)
    a[0,0].set(title='物理时延网格细化',ylabel='负 NMSE / dB',ylim=(0,335),xlabel='8 至 16 kHz')
    a[0,1].set(title='首达与拖尾时长',ylabel='时间 / ms',ylim=(0,75),xlabel='发射结束至接收结束')
    a[0,1].legend(loc='upper center',ncol=2,handlelength=1)
    a[0,2].set(title='复数抽头原生往返',ylabel='相对二范数误差 / 1e-15',ylim=(0,7.5),xlabel='含相位与增益')
    save(fig,'consistency')


def reuse():
    p=json.loads((ROOT/'configs/binding.json').read_text())
    rows=data('reuse/attempts.csv')
    targets=[r for r in rows if r['receiver']=='0']
    fig,a=figure(2,2,119)
    x=np.arange(3)
    styles=[('geometry','几何',INK,'o-'),('reference','参考',ORANGE,'s:'),('estimate','估计',GREEN,'^--')]
    get=lambda r,f:float(r[f])
    single=[r for r in targets if r['scenario']=='single']
    for ax,metric,title,unit in [(a[0,0],'tail_ns','单链路接收拖尾','时延 / ms'),(a[0,1],'paths','单链路响应分量','路径或非零抽头数')]:
        y=[get(r,metric)/(1e6 if metric=='tail_ns' else 1) for r in single]
        bars=ax.bar(x,y,width=.55,color=[s[2] for s in styles])
        ax.set_xticks(x,[s[1] for s in styles])
        ax.set(title=title,ylabel=unit,ylim=(0,max(y)*1.3))
        ax.bar_label(bars,fmt='%.3f' if metric=='tail_ns' else '%.0f',padding=2)
    mult=[r for r in targets if r['scenario']=='mixed']
    for m,label,col,style in styles:
        z=[r for r in mult if r['variant']==m]
        t=[get(r,'complete_ns')/1e9 for r in z]
        delivered=np.cumsum([r['disposition']=='3' for r in z])
        a[1,0].step([0]+t+[10],[0]+list(delivered)+[delivered[-1]],where='post',color=col,
                    label=label,linestyle=style[1:])
        a[1,0].plot(t,delivered,style[0],ms=4,mfc='none',color=col)
    a[1,0].set(xlabel='仿真时间 / s',ylabel='累计交付 / 帧',title='五发一收交付记录（曲线接近）',ylim=(-.25,6.6))
    a[1,0].legend(loc='upper left',ncol=3,handlelength=1,columnspacing=.7)
    nodes=np.array(p['node_xyz_m'])
    ax=a[1,1]
    for i,(x,y,_) in enumerate(nodes[1:],start=1):
        ax.annotate('',xy=(0,0),xytext=(x,y),arrowprops=dict(arrowstyle='->',lw=1.2,
                 color=ORANGE if i==1 else INK,linestyle='-' if i==1 else ':'))
        ax.plot(x,y,'o',color=ORANGE if i==1 else GREEN,ms=4)
        ax.text(x+4,y+2,f'N{i}',fontsize=8)
    ax.scatter([0],[0],marker='s',c=INK,s=18)
    ax.text(-19,-12,'N0',fontsize=8)
    ax.set(xlabel='场景 X / m',ylabel='场景 Y / m',title='混合场景（实线为指定方向）',
           xlim=(-110,110),ylim=(-100,100),aspect='equal')
    save(fig,'reuse')


if __name__=='__main__':
    checks()
    reuse()
