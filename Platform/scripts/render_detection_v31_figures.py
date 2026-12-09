"""Render V3.1 timing and link evidence from immutable per-run exports."""
from collections import defaultdict
from statistics import fmean
from pathlib import Path
import argparse

from docx.shared import Inches
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE

from render_detection_v2_materials import load_json, load_csv, scientific, table


def load_details(out):
    raw = out/'06_原始实验记录与复现'
    output = load_json(out/'02_综合性能测试与指标验算'/'V3.1工况与时序摘要.json')
    output['tasks'] = load_csv(raw/'逐轮任务时序.csv')
    output['controls'] = load_csv(raw/'排程对照逐轮记录.csv')
    output['boundary'] = load_csv(raw/'边界试验逐帧载荷.csv')
    return output


def bit_example(row):
    a,b = (''.join(f'{x:08b}' for x in bytes.fromhex(row[key])) for key in ('tx_hex','rx_hex'))
    changes = [(i,x,y) for i,(x,y) in enumerate(zip(a,b,strict=True),1) if x!=y]
    flips = '、'.join(f'第 {i} 位 {x}→{y}' for i,x,y in changes)
    return f'{row["group"]} 运行 {row["run"]} 的帧 {row["transmission_id"]}，按字节高位在前，{flips}。该帧 {len(changes)}/120 bit。'


def append_ber(report, details, frames, shot):
    rows = details['summaries']
    table(report,'表4-4a 冻结工况与实际接收信噪比',
        ['组别','参考声源级 dB','噪声PSD dB','SNR P05 dB','SNR 中位 dB','错误/比较 bit','样本 BER','交付率'],
        [[r['group'],r['power_db'],f'{r["noise_psd_db"]:.2f}',f'{r["snr_p05"]:.2f}',f'{r["snr_median"]:.2f}',
          f'{r["error_bits"]}/{r["compared_bits"]}',scientific(r['ber']),f'{r["delivered_frames"]/r["sent_frames"]:.2%}']
         for r in rows])
    report.add_paragraph('D01、D02 是在执行前单列的边界试验。两组沿用 T05 的布局、噪声和波形，仅调整仿真参考声源级。'
                         '边界试验的失锁、CRC 失败与探测失败均单列保留。')
    table(report,'表4-4b 边界试验失败记录',
        ['组别','发送帧','可比较帧','同步失败','CRC失败','业务交付','成功探测','未完成探测'],
        [[r[k] for k in ('group','sent_frames','compared_frames','sync_failures','target_crc_failures','delivered_frames',
                         'completed_task_count','failed_task_count')] for r in rows if r['group'].startswith('D')])
    formal = next(r for r in frames if int(r['error_bits'] or 0)>0)
    edge = next(r for r in details['boundary'] if int(r['errors'])>0)
    report.add_paragraph(bit_example(formal))
    report.add_paragraph(bit_example(edge))
    report.add_paragraph('原始发送与恢复十六进制、逐位异或和 CRC 状态见「06_误码复算」「17_边界帧」及「18_误码逐比特示例」。')
    report.add_picture(str(shot/'图4-6_通信工况与波形误码.png'),width=Inches(6.5))
    report.add_paragraph('图4-6 各工况接收信噪比及载荷 BER',style='Caption')


def append_timings(report, details, shot):
    rows = [r for r in details['summaries'] if r['group'].startswith('T')]
    table(report,'表4-7a 探测耗时与提交跨度统计',
        ['组别','耗时最小 s','平均 s','最大 s','标准差 s','提交跨度范围 s','实际不同周期数'],
        [[r['group'],*[f'{r[k]:.6f}' for k in ('end_to_end_min_s','end_to_end_mean_s','end_to_end_max_s',
            'end_to_end_sd_s')],f'{r["cycle_min_s"]:.6f}–{r["cycle_max_s"]:.6f}',r['distinct_span_count']] for r in rows])
    controls = defaultdict(list)
    for row in details['controls']:
        controls[row['group']].append(row)
    table(report,'表4-7b 相同种子与声学条件的计划对照',
        ['设置','发送节点','平均传播尾部和 s','平均周期 s','回退槽数'],
        [[label,rs[0]['active_senders'],f'{fmean(int(r["local_tail_total_ns"]) for r in rs)/1e9:.6f}',
          f'{fmean(int(r["cycle_span_ns"]) for r in rs)/1e9:.6f}',
          sum(int(r['fallback_senders']) for r in rs)]
         for key,label in [('T04','原 T04'),('C-RANGE','相对距离缩至 65%'),('C-LOAD','关闭一名发送者的任务')]
         if (rs:=controls[key])])
    report.add_paragraph('T04 距离对照保持发送节点数，负载对照保持声场和几何，停发节点仍可接收。'
                         '周期变化来自预测包络、BELLHOP 传播预算和载荷空口时间。'
                         '正式组逐槽记录可查发射起点、上界、实际安全结束、保护余量及回退原因。')
    report.add_paragraph('t1−t0 为瞬时特征生成，用时 0。t2−t1 为信息汇聚，t3−t2 为融合等待，t4−t3 固定为 76 μs。'
                         '融合占用 0.1 s 周期末保护窗口的前段，t4 后仍保留 99.924 ms。'
                         '最后一轮无下一次启动，t5 留空，使用实际周期提交跨度核对该轮。')
    for name, caption in [('图4-7_五组逐轮探测耗时与任务周期.png','图4-7 五组代表性运行的实际逐轮耗时和提交跨度'),
                          ('图4-8_探测通信融合与保护时序.png','图4-8 T04 实际任务时序及周期末窗口局部放大')]:
        report.add_picture(str(shot/name),width=Inches(6.5))
        report.add_paragraph(caption,style='Caption')


def series_by_group(out, details):
    browser = load_json(out/'05_真实运行截图及图表'/'浏览器对账.json')
    chosen = {r['group']:r['run_id'] for r in browser['verified'] if r['group'].startswith('T')}
    grouped = defaultdict(list)
    for row in details['tasks']:
        if row['run']==chosen.get(row['group']):
            grouped[row['group']].append(row)
    return chosen, grouped


def editable_v31(out, page, chart, process):
    details=load_details(out)
    chosen, groups = series_by_group(out, details)
    for group, rows in sorted(groups.items()):
        d=CategoryChartData()
        d.categories=[str(int(row['task_id'])+1) for row in rows]
        d.add_series('t4−t0 端到端耗时',[int(row['end_to_end_ns'])/1e9 for row in rows])
        d.add_series('提交跨度',[int(row['cycle_span_ns'])/1e9 for row in rows])
        axes=chart(page(group+' 逐轮任务时间',f'{chosen[group]} · 单位 s。末轮以实际提交跨度记录。'),
                   XL_CHART_TYPE.LINE_MARKERS,d)
        values=[int(row[k])/1e9 for row in rows for k in ('end_to_end_ns','cycle_span_ns')]
        axes.value_axis.minimum_scale=min(values)-.02
        axes.value_axis.maximum_scale=max(values)+.02
    process('T04 任务末窗口','完整时序以逐轮纳秒值为准。末保护期间保持通信窗口关闭。',
            ['t0 / t1 探测和特征','TDMA 发射与实际接收','t2 最后入选接收','t3 末保护开始','t4 结果输出','t5 保护结束后启动'])


def figures(out):
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib import font_manager, pyplot as plt
    from matplotlib.ticker import FormatStrFormatter

    msyh=Path('/mnt/c/Windows/Fonts/msyh.ttc')
    if msyh.is_file():
        font_manager.fontManager.addfont(msyh)
        plt.rcParams['font.family']=font_manager.FontProperties(fname=msyh).get_name()
    plt.rcParams.update({'axes.unicode_minus':False,'figure.facecolor':'white','axes.spines.top':False,
                          'axes.spines.right':False,'font.size':10})
    shot = out/'05_真实运行截图及图表'
    details=load_details(out)
    rows = details['summaries']
    fig,axes = plt.subplots(1,2,figsize=(11,4.1),layout='constrained')
    labels=[r['group'] for r in rows]
    colors=['#1c7092']*5+['#cc6939']*2
    axes[0].bar(labels,[r['snr_median'] for r in rows],color=colors,alpha=.85,label='中位数')
    axes[0].scatter(labels,[r['snr_p05'] for r in rows],c='#142e40',label='第 5 百分位',zorder=3)
    axes[0].set(ylabel='接收信噪比 / dB',title='A 目标端复基带输入信噪比')
    axes[0].legend(frameon=False)
    axes[1].axhline(1e-4,ls='--',color='#555555',label='正式门限')
    for i,r in enumerate(rows):
        if r['ber']:
            axes[1].scatter(i,r['ber'],color=colors[i],s=46,zorder=3)
        else:
            axes[1].scatter(i,2e-7,marker='v',facecolors='none',edgecolors=colors[i])
    axes[1].set(yscale='log',ylim=(1e-7,.2),xticks=range(len(labels)),xticklabels=labels,
                ylabel='样本 BER',title='B 解调载荷逐位比较')
    axes[1].text(.02,.02,'空心三角：样本未检出误码（置于绘图区下沿）',transform=axes[1].transAxes,fontsize=8)
    axes[1].legend(frameon=False,loc='upper left')
    for ax in axes:
        ax.axvline(4.5,color='#bfc9cf',lw=1)
        ax.grid(axis='y',alpha=.2)
    fig.savefig(shot/'图4-6_通信工况与波形误码.png',dpi=200)
    plt.close(fig)

    chosen, selected=series_by_group(out,details)
    fig, axs=plt.subplots(3,2,figsize=(11,7.6),layout='constrained')
    for ax,(group,rs) in zip(axs.flat,sorted(selected.items())):
        x=[int(r['task_id'])+1 for r in rs]
        ax.plot(x,[int(r['end_to_end_ns'])/1e9 for r in rs],label='端到端耗时',color='#126f94')
        ax.plot(x,[int(r['cycle_span_ns'])/1e9 for r in rs],label='周期提交跨度',color='#bd6443')
        ax.set(title=f'{group}  {chosen[group]}',xlabel='轮次',ylabel='时间 / s',xticks=[1,10,20,30])
        ax.yaxis.set_major_formatter(FormatStrFormatter('%.2f'))
        ax.grid(alpha=.2)
    axs.flat[-1].axis('off')
    axs.flat[-1].legend(*axs.flat[0].get_legend_handles_labels(),loc='center',frameon=False)
    fig.savefig(shot/'图4-7_五组逐轮探测耗时与任务周期.png',dpi=190)
    plt.close(fig)

    sample=selected['T04'][0]
    begin=int(sample['t0_ns'])
    times={key:(int(sample[key])-begin)/1e9 for key in ('t0_ns','t1_ns','t2_ns','t3_ns','t4_ns','t5_ns')}
    fig,axes=plt.subplots(2,1,figsize=(11,4.1),layout='constrained')
    ax=axes[0]
    ax.broken_barh([(0,times['t2_ns'])],(.2,.46),facecolors='#1c7899')
    ax.broken_barh([(times['t2_ns'],times['t3_ns']-times['t2_ns'])],(.2,.46),facecolors='#bf9a58')
    ax.broken_barh([(times['t3_ns'],times['t5_ns']-times['t3_ns'])],(.2,.46),facecolors='#329274')
    ax.set(xlim=(-.1,times['t5_ns']+.2),ylim=(0,1.2),yticks=[],xlabel='相对 t0 时间 / s',
           title=f'A {sample["run"]} 第 1 轮（全段）')
    ax.annotate('t0 / t1  探测与特征生成', (0,.67), xytext=(.02,.90), textcoords='axes fraction',
                arrowprops=dict(arrowstyle='-',color='#4a6473'))
    ax.text(times['t2_ns']*.48,.33,'自适应 TDMA 与实际信息汇聚',color='white',ha='center')
    ax=axes[1]
    ref = times['t3_ns']
    rx = (times['t2_ns']-ref)*1000
    final = (times['t5_ns']-ref)*1000
    calc = (times['t4_ns']-ref)*1000
    ax.broken_barh([(rx,-rx)],(.20,.48),facecolors='#bf9a58')
    ax.broken_barh([(0,final)],(.20,.48),facecolors='#329274')
    ax.set(xlim=(rx-15,final+15),ylim=(0,1.45),yticks=[],xlabel='相对 t3 时间 / ms',
        title='B 周期末放大（t3 至 t4 的 76 μs 以标注区分）')
    for x,label,y,align in [(rx,'t2 最后入选接收',1.02,'left'),(0,'t3 开始融合 / 保护开始',1.18,'right'),
        (calc,'t4 结果输出',.87,'left'),(final,'t5 下一轮开始',1.02,'right')]:
        ax.annotate(label,(x,.69),xytext=(x,y),ha=align,arrowprops=dict(arrowstyle='-',color='#4a6473'),fontsize=9)
    fig.savefig(shot/'图4-8_探测通信融合与保护时序.png',dpi=200)
    plt.close(fig)


if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('output',type=Path)
    figures(a.parse_args().output)
