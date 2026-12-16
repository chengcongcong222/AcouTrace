"""Interactive offline study client. Capture reads the actual widget canvas after mouse events."""
import argparse
import json
import os
from pathlib import Path
import tempfile

from inventory import ROOT, digest
from publish import KINDS, publish, write
from run_study import CFG, preflight, run

import matplotlib
parser=argparse.ArgumentParser()
parser.add_argument('--capture',action='store_true',help='exercise actual buttons on an offscreen canvas')
args=parser.parse_args()
if args.capture:
    matplotlib.use('Agg')
from matplotlib import pyplot as plt, font_manager
from matplotlib.backend_bases import MouseEvent
from matplotlib.widgets import Button

font=Path(os.environ.get('CJK_FONT','/mnt/c/Windows/Fonts/simhei.ttf'))
font_manager.fontManager.addfont(font)
plt.rcParams.update({'font.family':[font_manager.FontProperties(fname=font).get_name(),'DejaVu Sans'],
                     'axes.unicode_minus':False,'toolbar':'None'})
INK='#153a38'
GREEN='#096953'
GRAY='#496865'
ORANGE='#bd5514'
TINT='#e4f4ec'


class Console:
    def __init__(self, session):
        self.space=session
        self.catalog=session/'catalog'
        self.rows=[]
        self.p=None
        self.report=None
        self.history=[]
        self.fig=plt.figure(figsize=(12.8,7.2),dpi=120,facecolor='#f4f8f6')
        self.fig.canvas.manager.set_window_title('AcouTrace | 离线信道复用')
        self.body=self.fig.add_axes([.035,.14,.93,.73])
        self.fig.text(.04,.924,'AcouTrace   /   静态信道复用',fontsize=19,color=INK,weight='bold')
        self.fig.text(.96,.928,'独立研究工具     ·     BELLHOP 仿真参考',fontsize=11,
                      color=GREEN,ha='right')
        self.buttons=[]
        for i,(title,action) in enumerate([('1   发布到会话目录',self.install),
                                          ('2   绑定指定链路',self.bind),
                                          ('3   运行并对照',self.execute)]):
            a=self.fig.add_axes([.04+.21*i,.044,.195,.067])
            a.spines[:].set_visible(False)
            b=Button(a,title,color=GREEN,hovercolor='#12534a')
            b.label.set(color='white',fontsize=12)
            b.on_clicked(lambda e,fn=action: self.invoke(fn))
            self.buttons.append(b)
        self.status=self.fig.text(.96,.070,'等待发布',ha='right',color=GREEN,fontsize=10)
        self.refresh()

    def install(self):
        self.p=None
        self.report=None
        self.rows=[publish(k,self.catalog) for k in KINDS]
        return '原生检查通过，资源已发布'

    def bind(self):
        if len(self.rows)!=2:
            raise ValueError('请先发布两份资源')
        self.p,_=preflight(CFG,self.catalog)
        self.report=None
        write(self.space/'binding.json',self.p)
        return '配置已绑定，运行前检查通过'

    def execute(self):
        if self.p is None:
            raise ValueError('请先绑定链路')
        self.report=run(self.space/'runs',self.space/'binding.json',self.catalog)
        return f'{len(self.report)} 组对照完成，已复跑'

    def invoke(self,fn):
        try:
            msg=fn()
            self.history.append(dict(command=fn.__name__,result=msg))
            self.status.set(text=msg,color=GREEN)
        except Exception as err:
            self.status.set(text=str(err)[:33],color=ORANGE)
            if args.capture:
                raise
        self.refresh()

    def refresh(self):
        a=self.body
        a.clear()
        a.set(xlim=(0,1),ylim=(0,1))
        a.axis('off')
        def label(x,y,t,size=11,color=INK):
            a.text(x,y,t,fontsize=size,va='center',color=color)
        def strip(y):
            a.axhspan(y-.044,y+.044,color=TINT,zorder=-1)
        label(.005,.952,'资源目录',15)
        label(.18,.952,'仅供当前会话使用，关闭后清除。正式服务与验收数据保持不变。',10,GRAY)
        strip(.839)
        cols=[.017,.205,.33,.47,.605,.745,.88]
        for x,h in zip(cols,['信道','版本','中心频率','有效带宽','首达时延','相对拖尾','加载结果']):
            label(x,.839,h,10,GRAY)
        for i,r in enumerate(self.rows):
            values=['几何响应采样' if i==0 else '正则化反演',str(r['version']),
                    f"{r['fc_hz']/1000:g} kHz",f"{r['bandwidth_hz']/1000:g} kHz",
                    f"{r['first_ns']/1e6:g} ms",f"{r['tail_ns']/1e6:g} ms",r['native']]
            for x,v in zip(cols,values):
                label(x,.735-.092*i,v,11,GREEN if v=='PASS' else INK)
        if not self.rows:
            label(.017,.712,'发布后可检查采样率、时延和复数增益。',11,GRAY)
        a.axhline(.57,color='#c7dfd6',lw=.8)
        if self.p is None:
            label(.005,.465,'发布前检查',14)
            if self.rows:
                for i,r in enumerate(self.rows):
                    label(.017,.345-.099*i,r['asset'],11)
                    label(.34,.345-.099*i,f"复抽头相对误差   {r['relative_l2']:.3g}",11)
                    label(.695,.345-.099*i,f"6 kHz 查询   {r['at_6000_hz']}",11,GREEN)
                label(.017,.086,'参考面为仿真传播路径，噪声在接收端单独加入。',10,GRAY)
            return
        p=self.p
        if self.report is None:
            label(.005,.485,'指定有向链路',14)
            label(.32,.484,'接收端位置固定，反向和其他链路沿用几何模型。',10,GRAY)
            for i,node in enumerate(p['binding']):
                x=.017+i*.39
                label(x,.326,f'N{node}',18,GREEN)
                label(x,.224,str(tuple(p['node_xyz_m'][node]))+' m',11)
            a.annotate('',xy=(.366,.326),xytext=(.099,.326),
                       arrowprops=dict(arrowstyle='-|>',color=ORANGE,lw=2))
            label(.148,.394,'单向替换',10,ORANGE)
            label(.66,.338,f"{p['modem']}   /   {p['baud']} Bd",12)
            label(.66,.233,f"复基带采样率   {p['fs_hz']} Hz",11)
            label(.017,.067,'对照组     原几何信道     /     参考抽头     /     正则化反演',11,GRAY)
        else:
            label(.005,.494,'复跑结果',14)
            label(.29,.496,'本次使用相同业务与种子。误码按目标接收载荷计。',10,GRAY)
            for i,r in enumerate(self.report):
                x=.017+.33*(i//2)
                y=.373-.123*(i%2)
                sub='单链路' if r['scenario']=='single' else '五发一收'
                item={'geometry':'几何','reference':'参考','estimate':'反演'}[r['variant']]
                label(x,y,f"{sub}  ·  {item}    {r['delivered']}/{r['frames']} 交付",10)
            label(.017,.077,'报告与逐包记录已保存到会话目录',10,GREEN)


def capture(client):
    folder=ROOT/'results/console'
    folder.mkdir(parents=True,exist_ok=True)
    canvas=client.fig.canvas
    canvas.draw()
    for b,name in zip(client.buttons,['publication','binding','runs']):
        x,y=b.ax.transAxes.transform((.5,.5))
        for event in ['button_press_event','button_release_event']:
            canvas.callbacks.process(event,MouseEvent(event,canvas,x,y,button=1))
        canvas.draw()
        # Native RGBA pixels of the running client, without rescaling or markup.
        from PIL import Image
        frame=Image.frombuffer('RGBA',canvas.get_width_height(),canvas.buffer_rgba(),'raw','RGBA',0,1)
        frame.save(folder/(name+'.png'))
        client.history[-1].update(width=frame.width,height=frame.height,sha256=digest(folder/(name+'.png')))
    if len(client.history)!=3 or not client.report:
        raise RuntimeError('UI failed')
    for result in client.report:
        path=ROOT/'results/reuse'/(result['scenario']+'-'+result['variant']+'.json')
        if digest(path)!=result['sha256']:
            raise RuntimeError('UI and CLI disagree')
    write(folder/'events.json',dict(backend=matplotlib.get_backend(),buttons=client.history,
                                   config=digest(CFG),output_matches_cli=True))


with tempfile.TemporaryDirectory() as current:
    ui=Console(Path(current))
    if args.capture:
        capture(ui)
    else:
        if matplotlib.get_backend().lower()=='agg':
            raise RuntimeError('Select an interactive Matplotlib backend for desktop use')
        plt.show()
