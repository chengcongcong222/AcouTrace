"""Print figures from committed records. No screenshot processing."""
import csv
import os
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt, font_manager
from inventory import ROOT

OUT = ROOT/'results'
D = OUT/'known'
FONT = Path(os.environ.get('CJK_FONT','/mnt/c/Windows/Fonts/simhei.ttf'))
if not FONT.is_file():
    raise RuntimeError('Set CJK_FONT to a CJK-capable TTF')
font_manager.fontManager.addfont(FONT)
plt.rcParams.update({'font.family':[font_manager.FontProperties(fname=FONT).get_name(),'DejaVu Sans'],
    'font.size':9,'axes.labelsize':9,'xtick.labelsize':8,'ytick.labelsize':8,'legend.fontsize':8,
    'axes.titlesize':10,'axes.unicode_minus':False,'axes.edgecolor':'#247554','axes.linewidth':.8,
    'axes.grid':True,'grid.alpha':.22,'legend.frameon':False,'axes.axisbelow':True,
    'svg.hashsalt':'channel-identification','axes.titlepad':6,'lines.linewidth':1.05})
INK, GREEN, ORANGE = '#193245','#157354','#bd5514'


def figure(rows,cols,h):
    return plt.subplots(rows,cols,figsize=(168/25.4,h/25.4),layout='constrained',squeeze=False)


def save(fig,name):
    folder=OUT/'figures'
    folder.mkdir(exist_ok=True)
    fig.savefig(folder/(name+'.svg'),metadata={'Date':None})
    fig.savefig(folder/(name+'.png'),dpi=900,facecolor='white')
    plt.close(fig)


def read(name):
    data=np.genfromtxt(D/(name+'.csv'),names=True,delimiter=',')
    return {key[:-2]:data[key]+1j*data[key[:-2]+'_q'] for key in data.dtype.names if key.endswith('_i')}


def db(a):
    return 20*np.log10(np.maximum(abs(a),1e-12))


def lines(ax,x,a,b):
    ax.plot(x,a,color=INK,label='仿真参考')
    ax.plot(x,b,'--',color=ORANGE,label='正则化估计')
    ax.legend()


def known_figures():
    train=read('train')
    fig,a=figure(3,2,142)
    for ax,data,title in zip(a,[train,read('down'),read('bfsk')],['训练上扫频','留出下扫频','留出 BFSK']):
        t=np.arange(len(data['tx']))/8
        length=np.argmax(np.flip(abs(data['tx']))>0)
        ax[0].plot(t,abs(data['tx']),color=GREEN)
        ax[0].set(title=title+' · 发射包络',ylabel='相对幅度',xlabel='时间 / ms',ylim=(-.06,1.2))
        ax[0].axvline(t[-length-1],ls=':',color=INK)
        ax[0].text(.18,.14,f"{len(t)} 个接收采样点",transform=ax[0].transAxes,fontsize=8)
        select=(t>=20)&(t<=30)
        if 'rx' in data:
            ax[1].plot(t[select],data['rx'][select].real,color=INK,label='加噪训练接收')
            ax[1].legend()
        else:
            lines(ax[1],t[select],data['reference'][select].real,data['prediction'][select].real)
        ax[1].margins(y=.39)
        ax[1].legend(loc='upper center',ncol=2,handlelength=1,columnspacing=.7)
        ax[1].set(title=title+' · 接收片段',ylabel='同相分量',xlabel='时间 / ms')
    save(fig,'waveforms')
    fig,a=figure(2,2,111)
    h=read('cir')
    x,y=h['reference'],h['estimate']
    t=np.arange(len(x))/8
    lines(a[0,0],t,x.real,y.real)
    a[0,0].set(xlabel='相对时延 / ms',ylabel='实部',title='复基带冲激响应')
    lines(a[0,1],t,db(x),db(y))
    a[0,1].set(xlabel='相对时延 / ms',ylabel='功率 / dB',title='时延功率谱',ylim=(-110,-25))
    f=np.fft.fftshift(np.fft.fftfreq(8192,1/8000))
    keep=abs(f)<=2000
    X,Y=[np.fft.fftshift(np.fft.fft(z,8192))[keep] for z in (x,y)]
    for ax,func,title,unit in zip(a[1],(db,lambda z:np.unwrap(np.angle(z))),('带内幅频响应','带内相频响应'),('幅度 / dB','展开相位 / rad')):
        lines(ax,f[keep]/1000,func(X),func(Y))
        ax.set(title=title,ylabel=unit,xlabel='基带频率 / kHz')
    save(fig,'response')
    fig,a=figure(2,2,111)
    with (D/'metrics.csv').open() as fp:
        rows=list(csv.DictReader(fp))
    for ax,metric,title in zip(a.flat,('h','inband','down','bfsk'),('抽头误差','带内复频响误差','留出下扫频预测误差','留出 BFSK 预测误差')):
        for i,(m,label,style,c) in enumerate(zip(('mf','ls','ridge'),('匹配滤波','普通 LS','正则化 LS'),('o-','^:','s--'),(INK,ORANGE,GREEN))):
            xs=np.array([0,5,10,20,30])
            v=np.array([[float(r[metric+'_nmse_db']) for r in rows if r['method']==m and int(r['snr_db'])==s] for s in xs])
            ax.plot(xs,np.median(v,axis=1),style,c=c,ms=3,label=label)
            ax.scatter((xs[:,None]+np.linspace(-.46,.46,5)).ravel(),v.ravel(),marker=style[0],s=6,alpha=.6,color=c)
        ax.set(title=title,xlabel='训练信噪比 / dB',ylabel='NMSE / dB',xticks=xs)
        ax.margins(y=.24)
    fig.legend(*a[0,0].get_legend_handles_labels(),loc='outside lower center',ncol=3)
    save(fig,'sweep')
    fig,a=figure(2,1,87)
    for ax,name in zip(a.flat,['down','bfsk']):
        z=read(name)
        error=abs(z['prediction']-z['reference'])
        ax.plot(np.arange(len(error))/8,error,color=GREEN,lw=.6)
        ax.set(xlabel='时间 / ms',ylabel='绝对残差',title=('下扫频' if name=='down' else 'BFSK')+' 独立预测残差')
    save(fig,'prediction')


if __name__=='__main__':
    known_figures()
