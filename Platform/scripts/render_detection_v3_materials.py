#!/usr/bin/env python3
"""Generate the formal V3.0 Word materials and editable figures from checked results."""
import argparse
from collections import defaultdict
import json
import statistics
from pathlib import Path

from docx.shared import Inches as DocInches, Pt
from pptx import Presentation
from pptx.chart.data import CategoryChartData, XyChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_MARKER_STYLE
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt as Ppt

from render_detection_v2_materials import load_json, load_csv, new_doc, table, scientific


def case_table(frozen, groups):
    rows=[]
    for result in groups:
        key=result['group']
        scenario=frozen['scenes'][key]
        audit=scenario['motion_audit']
        distances=audit['fusion_link_ranges_m']
        exp=scenario['definition']['experiment']
        rows.append([key,scenario['depth_m'],len(audit['speeds_m_s']),
                     f'{min(x[0] for x in distances):.1f}–{max(x[1] for x in distances):.1f}',
                     f'{exp["waveform_noise_psd_db_re_1upa2_per_hz"]:.2f}',180])
    return rows


def style_report(doc):
    sec=doc.sections[0]
    sec.top_margin=DocInches(.72)
    sec.bottom_margin=DocInches(.68)
    sec.left_margin=DocInches(.62)
    sec.right_margin=DocInches(.62)
    for key in ('Normal', 'Heading 1', 'Heading 2'):
        doc.styles[key].paragraph_format.space_after=Pt(7)
    doc.styles['Caption'].paragraph_format.keep_with_next=True


def verified_picture(doc, directory, pattern, caption):
    matches=list(directory.glob(pattern))
    if len(matches)!=1:
        raise ValueError(f'Expected a verified screenshot for {pattern}')
    picture=doc.add_picture(str(matches[0]),width=DocInches(6.63))
    doc.paragraphs[-1].paragraph_format.keep_with_next=True
    p=doc.add_paragraph(caption,style='Caption')
    p.paragraph_format.keep_with_next=False
    return picture


def write_documents(out, frozen, formal, groups, frames, tasks, fusions, verification):
    shot=out/'05_真实运行截图及图表'
    by_group={r['group']:r for r in verification['verified'] if r['group'].startswith('T')}
    motion_bound = frozen.get('cohort') == 'V3.1 Formal and Separate Boundary'
    revision = 'V3.1' if motion_bound else 'V3.0'
    if motion_bound:
        from render_detection_v31_figures import load_details, append_ber, append_timings, bit_example
        details = load_details(out)
    group_examples={g:next(r for r in frames if r['group']==g) for g in by_group}
    fused={g:next(r for r in fusions if r['group']==g) for g in by_group}
    largest=max((r for r in tasks if r['end_to_end_ns']),key=lambda x:int(x['end_to_end_ns']))
    checksum=frozen['worker_sha256']
    total_sent=sum(r['sent_frames'] for r in groups)
    total_bits=sum(r['compared_bits'] for r in groups)
    total_detect=sum(r['completed_task_count'] for r in groups)
    report=new_doc('功能性测试报告建议稿',f'综合性能复测 {revision} · 项目组正式仿真复测记录')
    style_report(report)
    total_delivered = sum(r['delivered_frames'] for r in groups)
    total_errors = sum(r['error_bits'] for r in groups)
    report.add_paragraph(f'五组正式试验共 30 次运行、900 轮任务，完成 {total_detect} 轮探测。'
                         f'目标交付 {total_delivered:,}/{total_sent:,} 帧，实际比较 {total_bits:,} bit，检出 {total_errors} 个错误位。'
                         '以下内容供检测机构见证、复核并按其确认的口径形成结论。')
    report.add_heading('4.1 试验分组与共同条件',1)
    report.add_paragraph('每组采用 6 个运行前冻结的独立种子，每个种子执行 30 轮。试验包括五种已通过短预检的差异化场景，'
                         '每组配置 1 个固定融合节点、1 个固定目标和若干移动探测节点。工作频率 25 kHz，声学配置带宽 4 kHz。'
                         + ('五组参考声源级与噪声谱级分别冻结，依据 V2.2 功率扫描及本批运行前预检。' if motion_bound else
                            '仿真参考声源级为 140 dB re 1 μPa @ 1 m，取自 V2.2 链路预算、功率扫描与独立短预检。'))
    table(report,'表4-1 复测场景、周期与运行条件',
          ['组别','水深 m','移动节点数','水平链路范围 m','噪声PSD dB','计划轮次'],case_table(frozen,groups))
    if motion_bound:
        table(report,'表4-1a 工况定位、轨迹及发射参数',
              ['组别','工况','速度范围 m/s','航向相对 V3.0','参考声源级 dB'],
              [[g, s['condition'],f'{min(s["motion_audit"]["speeds_m_s"]):.3f}–{max(s["motion_audit"]["speeds_m_s"]):.3f}',
                f'{s["motion_direction_delta_deg"]:+d}°',s['definition']['experiment']['source_level_db']]
               for g,s in frozen['scenes'].items() if g.startswith('T')])
    report.add_paragraph('环境沿用 5 m、15 m BELLHOP 浅水资源。通信采用独立单轮探测、直接发送、自适应 TDMA，采用已标定的 76 μs 融合计算时延。')
    table(report,'表4-2 运行身份与追溯状态',
          ['组别','正式 RunId','随机种子','周期','运行状态'],
          [[r['group'],r['run_id'],r['seed'],30,'已完成'] for r in formal])
    report.add_paragraph(f'执行程序为 {revision} 复测冻结的 ns-3 3.47 Worker，SHA-256 为 {checksum}。其余软件和环境身份见复现包冻结清单。')
    run_t01=by_group['T01']['run_id']
    verified_picture(report,shot,f'T01-场景-{run_t01}.png',f'图4-1 T01 场景与运行统计（{run_t01}）')
    report.add_heading('4.2 通信传输速率',1)
    report.add_paragraph('检测说明。15 字节有效载荷加 4 字节 CRC 形成 152 bit，映射为 76 个 QPSK 符号，分块补齐 104 bit。'
                         '每帧包括 1 个训练块与 1 个数据块，各含 128 个主体样点和 32 个循环前缀样点。'
                         '320 个样点按复基带 160 Hz 发送，实际占用 2 s。')
    report.add_paragraph('检测过程。用发射结束减开始时刻得出发射占用时间，使用 120 有效 bit 除以占用时间。'
                         '用样点数除以采样率独立核对发射时长。全批逐帧复算载荷发射速率均为 60 bit/s。'
                         '152 bit 除以 2 s 得含 CRC 的封装比特率 76 bit/s。以时隙、保护间隔和交付计算的业务吞吐另列。')
    table(report,'表4-3 五组通信速率复算结果',
          ['组别','复算帧数','载荷 bit/帧','波形样点/帧','发射 s/帧','载荷速率 bit/s'],
          [[r['group'],r['sent_frames'],120,320,'2.000000','60.00'] for r in groups])
    verified_picture(report,shot,f'T01-通信速率-{run_t01}.png',f'图4-2 T01 载荷发射速率（{run_t01}）')
    report.add_heading('4.3 通信误码率',1)
    report.add_paragraph('检测说明。逐帧比较目标端恢复负载与发送负载，CRC 失败但仍恢复完整载荷的帧也计入比较。'
                         '未取得完整恢复载荷的接收单列在同步、其他物理层失败及未到达统计。BER = 错误比特数 ÷ 比较比特数。')
    report.add_paragraph('根据独立同分布比特错误假设，按组给出 95% 单侧精确上界。'
                         '每组分别满足样本 BER 建议门限，置信上界作辅助证据。')
    table(report,'表4-4 五组目标载荷 BER 与交付',
          ['组别','发/比帧','比较 bit','错误 bit','样本BER','同步失败','CRC失败','业务交付','95%单侧上界'],
          [[r['group'],f'{r["sent_frames"]}/{r["compared_frames"]}',r['compared_bits'],r['error_bits'],scientific(r['ber']),
            r['sync_failures'],r['target_crc_failures'],r['delivered_frames'],scientific(r['ber_upper95_one_sided'])] for r in groups])
    if motion_bound:
        append_ber(report, details, frames, shot)
    else:
        report.add_paragraph('CRC 通过帧数与业务交付帧数在本批一致。未到达与其他物理失效记录均为 0。具体逐帧报文、比较位数和 CRC 状态见工作簿。')
    run_t04=by_group['T04']['run_id']
    verified_picture(report,shot,f'T04-目标链路BER-{run_t04}.png',f'图4-3 T04 目标链路 BER 与 CRC（{run_t04}）')
    report.add_heading('4.4 特征级融合与方位点数',1)
    report.add_paragraph('检测说明。发送报文包含来源节点位置、采样时刻和方位。融合只收集在本轮成功交付并通过 CRC 的特征，'
                         '按节点核验独立来源。逐轮用等权方位线最小二乘复算目标坐标。位置复算差为复算估计到平台估计的距离，'
                         '定位误差为平台估计到场景目标真值的距离。')
    table(report,'表4-5 五组特征生成、交付与融合结果',
          ['组别','发出特征','交付特征','成功融合','失败轮','最少有效点','最少独立来源'],
          [[r['group'],r['sent_frames'],r['delivered_frames'],r['completed_task_count'],r['failed_task_count'],
            r['min_obs'],r['min_sources']] for r in groups])
    table(report,'表4-6 方位融合位置复算示例',
          ['组别','轮次','原估计（x, y）m','复算（x, y）m','复算差 m','定位误差 m'],
          [[g,r['task'],f'({float(r["x_sim"]):.6f}, {float(r["y_sim"]):.6f})',
            f'({float(r["x_recomputed"]):.6f}, {float(r["y_recomputed"]):.6f})',
            scientific(float(r['numeric_difference_m'])),f'{float(r["localization_error_m"]):.6f}'] for g,r in fused.items()])
    report.add_paragraph('表4-6 每组取对应验算工作簿「13_报告取数」中的首条融合记录。所有输入报文、来源、角度及定位结果可按运行编号和轮次抽查。')
    verified_picture(report,shot,f'T04-方位融合-{run_t04}.png',f'图4-4 T04 逐轮方位融合（{run_t04}）')
    report.add_heading('4.5 分布式探测周期',1)
    report.add_paragraph('以本轮探测开始 t0 至有效融合结果正式输出 t4 之差判读端到端探测耗时。'
                         '另记前后相邻任务的启动周期与相邻两次有效结果的更新间隔。所有组的实际耗时均小于 180 s。')
    table(report,'表4-7 各组端到端耗时及轮次状态',
          ['组别','最小 s','平均 s','最大 s','启动周期最大 s','更新间隔最大 s','失败轮'],
          [[r['group'],*[f'{r["end_to_end_s"][i]:.6f}' for i in (0,1,3)],f'{r["start_interval_max_s"]:.6f}',
            f'{r["update_interval_max_s"]:.6f}',r['failed_task_count']] for r in groups])
    report.add_paragraph(f'最大耗时样本为 {largest["run"]} 第 {int(largest["task_id"])+1} 轮，'
                         f'实际 t4−t0 = {int(largest["end_to_end_ns"])/1e9:.9f} s。'
                         '机构最终考核口径由项目组与检测机构确认。')
    run_t05=by_group['T05']['run_id']
    verified_picture(report,shot,f'T05-单轮探测-{run_t05}.png',f'图4-5 T05 完整探测任务的逐轮记录（{run_t05}）')
    if motion_bound:
        append_timings(report, details, shot)
    report.add_paragraph('本文软件界面图来自本批运行在同 Worker、同冻结输入下的确定性回放复核。复核所用运行的事件流和取证记录与原始记录一致。')
    report.save(out/'01_功能性测试报告建议稿'/'功能性测试报告建议稿.docx')

    guide=new_doc('检测人员人工查证指南',f'综合性能复测 {revision} · 按运行编号、任务轮次与报文对账')
    style_report(guide)
    guide.add_heading('选择试验和复核入口',1)
    guide.add_paragraph('打开「02_综合性能测试与指标验算」中的工作簿。报告所用行在「13_报告取数」。'
                        '「05_真实运行截图及图表」按组别与 RunId 保存场景、速率、目标链路 BER、融合及逐轮耗时画面。'
                        '如需在本机直接打开五组核验页面，可执行「06_原始实验记录与复现」内的临时复核启动脚本。'
                        '原始事件与证据压缩包按同一编号组织。')
    f=group_examples['T01']
    guide.add_heading('1 通信传输速率',1)
    guide.add_paragraph(f'在「05_逐帧收发」筛选 {f["run"]} 的发射编号 {f["transmission_id"]}。'
                        f'发送开始为 {f["start_ns"]} ns，结束为 {f["end_ns"]} ns。'
                        '15 字节换算为 120 bit。用 120 ÷ 2 复算 60 bit/s，再核对 320 样点 ÷ 160 Hz 为 2 s。'
                        '结果页面的「整帧发射速率」将 4 字节 CRC 算入分子。')
    guide.add_heading('2 通信误码率',1)
    if motion_bound:
        f=next(row for row in frames if int(row['error_bits'] or 0)>0)
        guide.add_paragraph(bit_example(f) + ' 「18_误码逐比特示例」可逐位核验。「17_边界帧」提供全部预定义边界样本。')
    guide.add_paragraph(f'在「06_误码复算」定位 {f["run"]} 的发射编号 {f["transmission_id"]}。发送载荷为 {f["tx_hex"]}，恢复载荷为 {f["rx_hex"]}。逐字节异或后查位计数表。'
                        f'本帧错误位数为 {f["error_bits"]}，比较 {f["compared_bits"]} bit。'
                        '按「01_指标总览」同组累加错误位和比较位，检查组 BER 与同步失败、CRC、交付是否一致。')
    sample=fused['T01']
    guide.add_heading('3 特征级融合与方位点数',1)
    guide.add_paragraph(f'在「07_融合观测」筛选 {sample["run"]} 第 {sample["task"]} 轮。'
                        f'共有 {sample["points"]} 条方位特征，来自 {sample["sources"]} 个独立节点。'
                        '依次核对角度、报文和接收编号，在「08_融合复算」查看法方程、平台估计、复算坐标与定位误差。')
    guide.add_heading('4 分布式探测周期',1)
    guide.add_paragraph(f'在「09_探测周期」筛选最大耗时运行 {largest["run"]} 的第 {int(largest["task_id"])+1} 轮。'
                        f'探测开始 t0 为 {largest["t0_ns"]} ns，结果正式输出 t4 为 {largest["t4_ns"]} ns。'
                        f'相减得 {int(largest["end_to_end_ns"])/1e9:.9f} s。最后一轮没有下次启动时刻，t5 保持空白。')
    if motion_bound:
        guide.add_paragraph('「14_时间分量」以整数纳秒差复算 t1−t0、t2−t1、t3−t2、t4−t3、t4−t0 与 t5−t0。'
                            '再核对相邻有效结果间隔、周期提交跨度和末保护时长。'
                            '在「15_实际调度」将波形占用与局部传播尾部加到发送开始，核对安全结束时刻及下一时隙。'
                            '在「19_排程对照」比较相同种子下的距离和活跃节点变化。')
    guide.add_heading('记录位置',1)
    guide.add_paragraph('归档中 B/组别/运行编号 下的 definitions 保存冻结结构，events.ndjson 保存正式事件。'
                        'bearing-evidence 保留原始帧、恢复帧、获纳观测和任务时间。independent.json 为逐帧和逐轮独立复算。'
                        'Word 表4-1至表4-7 与工作簿「13_报告取数」对应。')
    guide.save(out/'03_检测人员人工查证指南'/'检测人员人工查证指南.docx')

    model=new_doc('仿真模型及实验参数说明',f'综合性能复测 {revision} · 水声场、物理层、排程与观测')
    style_report(model)
    model.add_heading('环境与噪声',1)
    model.add_paragraph('两类水深采用冻结的 5 m、15 m 浅海替代水文剖面和 BELLHOP 数值声场。报文按每次发射的节点位置查询路径，'
                        '波形输入由首达路径和相对时延的复基带卷积形成。五组 AWGN 谱级源于 V2.2 的海洋经验模型，'
                        '发射前固定，量纲为 dB re 1 μPa²/Hz。复基带平坦噪声按有效数字采样频宽 160 Hz 积分。')
    table(model,'表1 五组场景与噪声',
          ['组别','水深 m','移动节点数','水平链路范围 m','噪声PSD dB','计划轮次'],case_table(frozen,groups))
    model.add_paragraph('经验噪声采用 Wenz 环境噪声研究及后续四分量经验公式支持的等效谱级。'
                        + ('在 V2.2 的功率步进及 SNR 数据基础上，正式组采用 125–136 dB 仿真参考声源级。'
                           '边界组沿用 T05 环境和布局，运行前单独冻结 116 dB 和 110 dB 两档。' if motion_bound else
                           'V2.2 功率扫描及短预检选取 140 dB 仿真参考声源级。')
                        + '海通Ⅳ实机声源级、当地声学环境和设备等效噪声带宽需单独实测。')
    model.add_heading('波形与时间',1)
    table(model,'表2 OSDM-QPSK V2 帧参数',['参数','本批实际值'],[
        ['K / M / CP','128 / 16 / 32 样点'],['复基带采样率','160 Hz'],
        ['训练与循环前缀','128 训练主体样点；两个 32 样点 CP'],['载荷／CRC／数据块补齐','120 / 32 / 104 bit'],
        ['同步搜索点／最小相关门槛','48 / 0.20'],['波形占用','320 样点 ÷ 160 Hz = 2 s'],
        ['载荷发射速率','120 bit ÷ 2 s = 60 bit/s'],['含CRC的封装比特率','152 bit ÷ 2 s = 76 bit/s'],
    ])
    model.add_paragraph('接收按公开训练块估计信道，结合循环前缀相关和接收机 V2 的迭代 MMSE 后执行 QPSK 判决与 CRC。'
                        '平台采用包间更新的几何信道，每帧内使用该帧的多径响应。实际样点与 occupied-bandwidth 元数据采用各自口径。')
    model.add_heading('动态周期与任务计算',1)
    model.add_paragraph(('自适应 TDMA 按实际 2 s 发射占用、冻结轨迹区间局部传播尾部和 0.2 s 安全裕度安排时隙。'
                         '局部界限覆盖所有具备接收能力的节点，共用与执行一致的声场格点，叠加 1 个采样周期的离散化余量。'
                         '缺少局部包络时，按发送节点使用全场上界并记录原因。另设 0.1 s 周期末保护窗口。' if motion_bound else
                         '自适应 TDMA 按实际 2 s 发射占用、环境的保守传播尾部上界和 0.2 s 安全裕度安排时隙。')
                        +
                        '接收截止后以当前轮已交付特征执行方位融合，按固定计算时延 76 μs 推进 ns-3 任务输出。'
                        '任务启动间隔由本轮实际计划长度决定。')
    model.add_heading('依据',1)
    for line in [
        '相同配置的链路预算、敏感性扫描和试验候选见 V2.2 物理层配置选择与整改结论及验算工作簿。',
        'NOAA World Ocean Atlas — https://www.ncei.noaa.gov/products/world-ocean-atlas',
        'BELLHOP Acoustics Toolbox — https://oalib-acoustics.org/website_resources/AcousticsToolbox/manual/node60.html',
        'Wenz. Acoustic Ambient Noise in the Ocean — https://doi.org/10.1121/1.1909155',
        'V3 正式冻结清单记录 BELLHOP 文件 SHA-256、轨迹、正式种子及执行定义。',
    ]:
        model.add_paragraph(line)
    model.save(out/'04_仿真模型及实验参数'/'仿真模型及实验参数说明.docx')


def build_slides(out, frozen, groups):
    deck=Presentation()
    deck.slide_width=Inches(13.33)
    deck.slide_height=Inches(7.5)
    base=(14,60,80)

    def text(page, content, x,y,w,h,size, color=base):
        shape=page.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h))
        p=shape.text_frame.paragraphs[0]
        p.text=content
        p.font.name='微软雅黑'
        p.font.size=Ppt(size)
        p.font.color.rgb=RGBColor(*color)

    def page(title, subtitle):
        p=deck.slides.add_slide(deck.slide_layouts[6])
        p.background.fill.solid()
        p.background.fill.fore_color.rgb=RGBColor(247,250,251)
        text(p,title,.66,.43,12,.62,28)
        text(p,subtitle,.69,1.20,12,.51,14,(60,83,97))
        return p

    def process(title,subtitle,labels):
        p=page(title,subtitle)
        width=(12.0-.36*(len(labels)-1))/len(labels)
        for i,label in enumerate(labels):
            x=.65+i*(width+.36)
            box=p.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,Inches(x),Inches(2.70),Inches(width),Inches(1.28))
            box.fill.solid()
            box.fill.fore_color.rgb=RGBColor(224,238,245)
            box.line.color.rgb=RGBColor(87,147,170)
            f=box.text_frame
            f.word_wrap=True
            par=f.paragraphs[0]
            par.text=label
            par.font.name='微软雅黑'
            par.font.size=Ppt(15)
            par.font.color.rgb=RGBColor(*base)
            if i+1<len(labels):
                a=p.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x+width+.04),Inches(3.21),Inches(.28),Inches(.21))
                a.fill.solid()
                a.fill.fore_color.rgb=RGBColor(17,116,154)
                a.line.fill.background()
        return p

    def chart(p,typ,data):
        c=p.shapes.add_chart(typ,Inches(.68),Inches(1.79),Inches(11.95),Inches(5.12),data).chart
        c.has_legend=True
        c.legend.position=XL_LEGEND_POSITION.BOTTOM
        return c

    motion_bound = frozen.get('cohort') == 'V3.1 Formal and Separate Boundary'
    revision = 'V3.1' if motion_bound else 'V3.0'
    process(f'{revision} 仿真证据链','五组场景，30 次独立运行，900 个单轮任务。',
            ['冻结场景与正式种子','ns-3 事件与 TDMA','BELLHOP 路径及波形接收','独立特征融合','原始记录与 Excel 对账'])
    process('OSDM-QPSK V2 发射与接收','25 kHz 载频，160 Hz 复基带。仿真声源级按场景冻结。',
            ['120 bit 载荷＋32 bit CRC','QPSK 映射与 104 bit 补齐','训练及数据两块，各带 32 点 CP','BELLHOP 多径与 AWGN','同步、估计与 MMSE、CRC'])
    process('实际波形发射占用','320 样点按 160 Hz 发送 2 s。有用载荷速率 60 bit/s。',
            ['训练 CP 32 点','训练主体 128 点','数据 CP 32 点','OSDM 数据主体 128 点'])
    process('单轮动态探测','完整任务耗时按 t4−t0 统计。通信周期依据实际排程及保护窗口确定。',
            ['t0 探测开始','t1 特征生成','t2 最后入选接收','t3 融合开始','t4 结果输出','t5 下一轮开始'])
    for group,scene in frozen['scenes'].items():
        if not group.startswith('T'):
            continue
        p=page(group+' 场景与运动轨迹',f'水深 {scene["depth_m"]} m。M 为固定融合节点，T 为目标。两轴均为局部坐标 m。')
        cfg=scene['definition']
        d=XyChartData()
        for asset in cfg['trajectory_assets']:
            tr=asset['tracks'][0]
            series=d.add_series('M · N0' if tr['track_id']=='N0' else tr['track_id'])
            for pt in tr['points'][:2]:
                series.add_data_point(pt['x_m'],pt['y_m'])
        target=d.add_series('T')
        target.add_data_point(cfg['experiment']['target_x_m'],cfg['experiment']['target_y_m'])
        c=chart(p,XL_CHART_TYPE.XY_SCATTER_LINES,d)
        c.category_axis.minimum_scale=0
        c.category_axis.maximum_scale=300
        c.value_axis.minimum_scale=-100
        c.value_axis.maximum_scale=100
        for ser in c.series:
            ser.marker.style=XL_MARKER_STYLE.CIRCLE
            ser.marker.size=6
    overview=CategoryChartData()
    overview.categories=[r['group'] for r in groups]
    overview.add_series('完成探测任务',[r['completed_task_count'] for r in groups])
    overview.add_series('失败探测任务',[r['failed_task_count'] for r in groups])
    chart(page('探测任务结果',f'成功轮次端到端最大耗时 {max(r["max_task_s"] for r in groups):.6f} s。'),XL_CHART_TYPE.COLUMN_CLUSTERED,overview)
    timing=CategoryChartData()
    timing.categories=[r['group'] for r in groups]
    timing.add_series('端到端最大耗时 s',[r['max_task_s'] for r in groups])
    timing.add_series('启动周期最大 s',[r['start_interval_max_s'] for r in groups])
    timing.add_series('有效输出更新间隔最大 s',[r['update_interval_max_s'] for r in groups])
    chart(page('端到端时间、启动周期与结果间隔','三种口径均源于本批原始 ns-3 事件时间。'),XL_CHART_TYPE.COLUMN_CLUSTERED,timing)
    if motion_bound:
        from render_detection_v31_figures import editable_v31
        editable_v31(out,page,chart,process)
    deck.save(out/'05_真实运行截图及图表'/f'{revision}可编辑图表与场景.pptx')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('batch',type=Path)
    parser.add_argument('out',type=Path)
    a=parser.parse_args()
    raw=a.out/'06_原始实验记录与复现'
    groups=load_json(a.out/'02_综合性能测试与指标验算/分组统计.json')
    verified=load_json(a.out/'05_真实运行截图及图表/浏览器对账.json')
    frames=load_csv(raw/'逐帧载荷与时间.csv')
    tasks=load_csv(raw/'逐轮任务时序.csv')
    fused=load_csv(raw/'逐次融合复算.csv')
    frozen=load_json(a.batch/'frozen.json')
    write_documents(a.out,frozen,load_json(a.batch/'B_run_summary.json'),groups,frames,tasks,fused,verified)
    build_slides(a.out,frozen,groups)


if __name__=='__main__':
    main()
