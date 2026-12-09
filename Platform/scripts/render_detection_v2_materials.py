#!/usr/bin/env python3
"""Render the acceptance-review draft, field guide, calibration note, and editable figures."""
import argparse
import csv
import json
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches as DocInches, Pt
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from pptx import Presentation
from pptx.chart.data import CategoryChartData, XyChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_MARKER_STYLE
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt as Ppt


def load_json(path):
    return json.loads(path.read_bytes())


def load_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        return list(csv.DictReader(handle))


def new_doc(title, intro):
    doc = Document()
    for key, family, size in [('Normal', '宋体', 12), ('Title', '黑体', 21), ('Heading 1', '黑体', 15),
                              ('Heading 2', '黑体', 12), ('Caption', '黑体', 10.5)]:
        style = doc.styles[key]
        style.font.name = 'Times New Roman'
        style._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'), family)
        style.font.size = Pt(size)
    doc.add_heading(title, 0)
    doc.add_paragraph(intro)
    return doc


def table(doc, caption, headers, rows):
    doc.add_paragraph(caption, style='Caption')
    tab = doc.add_table(rows=1, cols=len(headers))
    tab.autofit = True
    for i, value in enumerate(headers):
        tab.rows[0].cells[i].text = str(value)
    header = OxmlElement('w:tblHeader')
    tab.rows[0]._tr.get_or_add_trPr().append(header)
    settings = OxmlElement('w:tblBorders')
    for edge in ('top', 'bottom'):
        node = OxmlElement('w:' + edge)
        node.set(qn('w:val'), 'single')
        node.set(qn('w:sz'), '6')
        settings.append(node)
    tab._tbl.tblPr.append(settings)
    for row in rows:
        cells = tab.add_row().cells
        for pos, value in enumerate(row):
            cells[pos].text = str(value)
    for row in tab.rows:
        row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(10.5)
    return tab


def scientific(value):
    return f'{value:.2E}' if value else '0'


def write_reports(out, frozen, groups, frames, fused, tasks, controls):
    report = new_doc('功能性测试报告建议稿', '项目组内部 V2.0 复测。试验使用 ns-3 软件仿真。T02–T05 的样本 BER 超过 10⁻⁴，当前结果进入整改复核。')
    report.add_heading('4.1 试验分组与共同条件', 1)
    report.add_paragraph('每组设置一个固定融合节点、一个固定目标和若干移动探测节点。每组 6 个预冻结种子，每个种子 30 轮。所有场景均采用直接发送、模式 B BFSK、等权方位线最小二乘和闭合单轮动态 TDMA。')
    specs = []
    for key, scene in frozen['scenes'].items():
        audit = scene['motion_audit']
        speeds = audit['speeds_m_s']
        ranges = audit['fusion_link_ranges_m']
        exp = scene['definition']['experiment']
        specs.append([key, scene['depth_m'], len(speeds),
                      f'{min(r[0] for r in ranges):.1f}–{max(r[1] for r in ranges):.1f}',
                      f'{min(speeds):.2f}–{max(speeds):.2f}', f'{exp["waveform_noise_psd_db_re_1upa2_per_hz"]:.2f}', 180])
    table(report, '表4-1 五组场景及主要参数', ['组别', '水深 m', '探测节点', '链路 m', '速度 m/s', 'PSD dB', '轮次'], specs)
    report.add_paragraph('声学条件统一采用 25 kHz 载频、4 kHz 配置带宽和 110 dB re 1 μPa @ 1 m 的仿真声源级。轨迹、节点坐标、环境版本及种子见验算工作簿。')
    report.add_heading('4.2 通信传输速率', 1)
    report.add_paragraph('以每次发射的有效载荷位数除以该帧的物理层发送占用时间。每帧含 15 字节载荷和 4 字节 CRC，共 152 bit。五组所有帧的发射占用均为 2 s。')
    rate_examples = [next(row for row in frames if row['group'] == group['group']) for group in groups]
    table(report, '表4-2 各组逐帧发射示例', ['组别', '发射编号¹', '载荷 bit', '全帧 bit', '占用 s', '载荷率 bit/s'],
          [[r['group'], r['transmission_id'], len(r['tx_hex']) * 4, len(r['tx_frame_hex']) * 4,
            f'{(int(r["end_ns"]) - int(r["start_ns"])) / 1e9:.6f}', '60.00'] for r in rate_examples])
    report.add_paragraph('¹ 对应各组首个种子的运行编号。整帧发射速率为 76 bit/s。含通信保护时间的业务吞吐见工作簿“04_通信调度”。逐帧证据为“05_逐帧收发”。')
    report.add_heading('4.3 通信误码率', 1)
    report.add_paragraph('按实际目标节点解调恢复载荷逐位比较，计入有完整恢复载荷的 CRC 失败帧。组 BER 为错误位数除以可比较位数。')
    error = next(r for r in frames if int(r['error_bits']) > 0)
    table(report, '表4-3 真实误码帧复核', ['组别／源节点', '发射编号', '比较 bit', '错误 bit', 'CRC'],
          [[f"{error['group']}／N{error['source_node']}", error['transmission_id'], error['compared_bits'],
            error['error_bits'], '通过' if error['crc_ok'] == 'True' else '失败']])
    report.add_paragraph(f"运行 {error['run']}。发送载荷 {error['tx_hex']}，恢复载荷 {error['rx_hex']}。")
    table(report, '表4-4 通信误码率与交付', ['组别', '发／比帧', '比较 bit', '错误 bit', 'BER', 'CRC失败', '交付率'],
          [[r['group'], f"{r['sent_frames']}/{r['compared_frames']}", r['compared_bits'], r['error_bits'],
            scientific(r['ber']), r['target_crc_failures'], f"{r['delivered_frames']/r['sent_frames']:.2%}"] for r in groups])
    report.add_paragraph('T01 样本未检出错误比特。假定比特独立同分布时，双侧 95% 精确区间的上限为 '
                         + scientific(groups[0]['ber95_conditional'][1]) + '。实际误码可随链路和运动产生相关性，区间按条件性统计解释。')
    report.add_heading('4.4 特征级融合 / 方位点数', 1)
    report.add_paragraph('探测节点将量化后的节点平面位置、采样时间和局部方位封装为特征载荷。融合节点仅接收本轮实际交付且 CRC 校验通过的本轮特征。等权最小二乘以各方位线的法向量构建法方程，求得平面目标估计。目标真值供定位误差评价。')
    table(report, '表4-5 融合结果与有效来源', ['组别', '任务', '成功', '失败', '最少方位点', '最少独立来源', '成功率'],
          [[r['group'], 180, r['completed_task_count'], r['failed_task_count'], r['min_obs'], r['min_sources'],
            f"{r['completed_task_count']/180:.2%}"] for r in groups])
    sample = fused[0]
    table(report, '表4-6 位置复算示例', ['来源', '平台位置 m', '复算位置 m', '复算差 m', '定位误差 m'],
          [[sample['group'] + ' 第' + sample['task'] + '轮',
            f"({float(sample['x_sim']):.6f}, {float(sample['y_sim']):.6f})",
            f"({float(sample['x_recomputed']):.6f}, {float(sample['y_recomputed']):.6f})",
            scientific(float(sample['numeric_difference_m'])), f"{float(sample['localization_error_m']):.6f}"]])
    report.add_paragraph('复算一致性核对采用 10⁻⁵ m 容差。融合位置与目标真值的距离单独统计。')
    report.add_heading('4.5 分布式探测周期', 1)
    report.add_paragraph('主要统计口径为探测任务开始 t0 至结果正式输出 t4。失败轮次保留状态，端到端耗时留空。另列 t5−t0 的任务启动周期及相邻成功结果的输出间隔。')
    table(report, '表4-7 成功轮次端到端探测耗时', ['组别', '探测轮次', '最小 s', '平均 s', 'P95 s', '最大 s', '超时'],
          [[r['group'], 180, *[f'{value:.6f}' for value in r['end_to_end_s']],
            sum(x['group'] == r['group'] and x['state'] == 'TimedOut' for x in tasks)] for r in groups])
    report.add_paragraph('¹ 最大值可在“09_探测周期”按组别和运行编号核查。同组存在并列最大值时，取排序后的第一条。')
    slowest = max((row for row in tasks if row['end_to_end_ns']), key=lambda row: int(row['end_to_end_ns']))
    report.add_paragraph(f"最大耗时对应运行 {slowest['run']} 第 {int(slowest['task_id']) + 1} 轮。考核上限为 180 s。")
    table(report, '表4-8 最大耗时轮次的时序实例', ['时间节点', '仿真时刻 s'],
          [[label, f"{int(slowest[column]) / 1e9:.6f}" if slowest[column] else '无']
           for column, label in [('t0_ns', '探测开始'), ('t1_ns', '特征生成'), ('t2_ns', '最后入选接收'),
                                  ('t3_ns', '融合开始'), ('t4_ns', '结果输出'), ('t5_ns', '下一轮开始')]])
    images = out / '05_原始运行截图'
    selected = [(label, next(images.glob(prefix + '*.png'), None)) for label, prefix in [
        ('图4-1 T01 载荷发射速率与整帧发射速率', 'T01-通信速率-'),
        ('图4-2 T03 目标链路波形误码与 CRC', 'T03-目标链路BER-'),
        ('图4-3 T01 观测来源与方位融合结果', 'T01-方位融合-'),
        ('图4-4 T03 单轮探测过程与失败状态', 'T03-失败轮次-'),
    ]]
    if any(image for _, image in selected):
        report.add_heading('运行截图与原始记录', 1)
        report.add_paragraph('图4-1至图4-4为同 Worker、同冻结配置在验证入口实际复跑后的软件页面。文件名标注对应运行编号。')
        for label, image in selected:
            if image:
                report.add_picture(str(image), width=DocInches(6.2))
                report.paragraphs[-1].paragraph_format.keep_with_next = True
                report.add_paragraph(label, style='Caption')
    else:
        report.add_paragraph('当前证据使用 Worker 事件及原始载荷记录，待补采对应 V2 结果页面。')
    report.save(out / '01_功能性测试报告建议稿' / '功能性测试报告建议稿.docx')

    guide = new_doc('检测人员人工查证指南', '四项指标均可由本批原始记录复算。复算所得 T02–T05 的 BER 超限已保留在汇总表中。')
    guide.add_heading('1 通信传输速率', 1)
    guide.add_paragraph(f"在工作簿“05_逐帧收发”筛选运行 {rate_examples[0]['run']} 的发射编号 {rate_examples[0]['transmission_id']}。读取发送载荷和开始、结束时刻，15 字节 × 8 ÷ 2 s = 60 bit/s。完整帧含 4 字节 CRC，152 bit ÷ 2 s = 76 bit/s。")
    guide.add_heading('2 通信误码率', 1)
    guide.add_paragraph(f"在“06_误码复算”筛选运行 {error['run']} 的发射编号 {error['transmission_id']}。核对发送载荷、恢复载荷及 15 个异或字节，使用“位计数表”相加得 {error['error_bits']} 个错误比特，共比较 {error['compared_bits']} bit。")
    guide.add_paragraph('在“01_指标总览”核对 T02 累计 264 / 129600，得 BER 2.04×10⁻³。帧是否通过 CRC 与比较位数分别核对。')
    guide.add_heading('3 特征级融合及方位点数', 1)
    guide.add_paragraph(f"在“07_融合观测”筛选运行 {sample['run']} 第 {sample['task']} 轮。逐条核对 {sample['points']} 条观测和 {sample['sources']} 个不同来源，在“08_融合复算”检查法方程系数、平台坐标及复算差。")
    guide.add_heading('4 分布式探测周期', 1)
    time = next(row for row in tasks if row['end_to_end_ns'])
    guide.add_paragraph(f"在“09_探测周期”筛选运行 {time['run']} 第 {int(time['task_id']) + 1} 轮，按 t4−t0 = {int(time['end_to_end_ns'])/1e9:.6f} s 核对。失败轮无 t4。最后一轮没有下次启动时刻。")
    guide.add_heading('5 回查原始运行', 1)
    guide.add_paragraph('解压原始证据与复现包，进入 B／组别／运行编号。definitions 保存冻结参数，events.ndjson 保存实际运行事件，bearing-evidence 保存发送与恢复载荷、获纳观测及任务事件。独立复算生成文件为 independent.json。验证入口截图见 05 目录。单轮探测已部署到主入口。选择几何实验、模式 B、BFSK、直接发送和自适应 TDMA 后，在运行设置中选择单轮探测。')
    guide.save(out / '00_资料目录与使用说明' / '检测人员人工查证指南.docx')

    calibration = new_doc('典型水声环境及仿真参数标定说明', '采用两个已发布的浅水数值声场。海洋替代数据、工程几何、设备设定及软件噪声模型的依据分别列明。')
    calibration.add_heading('环境与物理参数', 1)
    calibration.add_paragraph('现有 5 m、15 m 声场资源以浅海 WOA 声速剖面和 BELLHOP 计算结果为输入，水平查询范围为 0–300 m。水深和轨迹为试验设计。110 dB 声源级、25 kHz 载频及 4 kHz 配置带宽沿用冻结基线，项目现有资料未提供对应水听器或发射机标定。')
    calibration.add_paragraph('声学传播使用已发布场资产中的传播时延、相对路径到达和损耗。路径选取与首达插值的保守时延上界采用整个环境资产的分量最大值。BFSK 几何波形模式使用平台原有理想相位同步设定，均衡关闭。')
    calibration.add_heading('噪声谱级与数字波形', 1)
    noise = load_csv(out / '07_技术支撑实验' / 'A01_噪声模型校验.csv')
    table(calibration, '表1 经验噪声等级和样本验证', ['风速 m/s', '谱级 dB', '实生成 dB', '功率误差', '实部峰度'],
          [[r['wind_mps'], f"{float(r['band_average_psd_db']):.2f}", f"{float(r['measured_psd_db']):.2f}",
            f"{(float(r['measured_power_upa2'])/float(r['expected_power_upa2'])-1):.3%}",
            f"{float(r['real_kurtosis']):.4f}"] for r in noise])
    calibration.add_paragraph('将风速 1、4、8 m/s 和航运因子 0.5 代入海洋经验模型，四种噪声分量在线性功率域相加，23–27 kHz 对谱密度积分并除以 4 kHz 得等效平坦谱级。当前模型的数字复基带噪声功率为线性 PSD × 7600 Hz。实际接收机的滤波等效带宽尚无实测标定。')
    calibration.add_paragraph('每档验证 131072 个复噪声样本。不同等级用同一验证种子以校对尺度，白噪声性用实部一阶相关和四个等宽频段的能量分数核查。接收 SNR 为平台记录的信号功率与噪声功率之比。A03 覆盖两个固定多径几何、六档谱级。')
    calibration.add_heading('融合计算计时', 1)
    speed = load_csv(out / '07_技术支撑实验' / 'A04_融合计算.csv')
    table(calibration, '表2 等权方位线求解耗时', ['观测数', '重复数', '均值 ns', 'P50 ns', 'P95 ns', 'P99 ns', '最大 ns'],
          [[r['observations'], r['repetitions'], f"{float(r['mean_ns']):.1f}", r['median_ns'], r['p95_ns'],
            r['p99_ns'], r['max_ns']] for r in speed])
    calibration.add_paragraph('每档预热 200 次，统计 1500 次，取五档全局样本最大值向上取整到 μs，冻结为 76000 ns。计时范围为实际 TryFuse 调用，观测准备位于计时区间之外。模型中局部特征即时生成，状态提交安排在同一仿真时刻。主机计时仅用于定标。')
    calibration.add_heading('来源', 1)
    for source in [
        'NOAA World Ocean Atlas. https://www.ncei.noaa.gov/products/world-ocean-atlas',
        'Acoustics Toolbox, BELLHOP Manual. https://oalib-acoustics.org/website_resources/AcousticsToolbox/manual/node60.html',
        'Wenz, Acoustic Ambient Noise in the Ocean. https://doi.org/10.1121/1.1909155',
        'Stojanovic, On the Relationship Between Capacity and Distance in an Underwater Acoustic Communication Channel. https://millitsa.coe.neu.edu/publications/journal/bwdx.pdf',
        'NIST, Exact Intervals for Small Numbers of Failures and/or Small Sample Sizes. https://itl.nist.gov/div898/handbook/prc/section2/prc241.htm',
    ]:
        calibration.add_paragraph(source)
    calibration.save(out / '04_模型与参数依据' / '典型水声环境及仿真参数标定说明.docx')


def plot_scenes(out, frozen, controls, groups):
    font = Path('/mnt/c/Windows/Fonts/simhei.ttf')
    if font.exists():
        font_manager.fontManager.addfont(font)
        plt.rcParams['font.family'] = [font_manager.FontProperties(fname=font).get_name(), 'DejaVu Sans']
    plt.rcParams.update({'svg.fonttype': 'none', 'axes.spines.top': False, 'axes.spines.right': False,
                         'axes.unicode_minus': False, 'figure.facecolor': 'white'})
    colors = ['#007799', '#006D77', '#8338A0', '#AA493A', '#2E6C42', '#456990', '#815B24', '#553F7D']
    for key, scene in frozen['scenes'].items():
        fig, ax = plt.subplots(figsize=(9, 5.6), layout='constrained')
        definition = scene['definition']
        nodes = definition['nodes']
        ax.set_title(f'{key}　水深 {scene["depth_m"]} m　{len(nodes)-1} 个移动探测节点', loc='left')
        ax.set(xlim=(0, 300), ylim=(-100, 100), xlabel='局部 X / m', ylabel='局部 Y / m', aspect='equal')
        ax.grid(alpha=.22)
        ex = definition['experiment']
        rx = nodes[0]
        ax.scatter(rx['x_m'], rx['y_m'], s=90, marker='s', color='#113954', label='融合节点 N0', zorder=4)
        ax.scatter(ex['target_x_m'], ex['target_y_m'], s=115, marker='*', color='#BB4C11', label='固定目标', zorder=4)
        for i, asset in enumerate(definition['trajectory_assets'][1:]):
            first, end = asset['tracks'][0]['points'][:2]
            x, y = first['x_m'], first['y_m']
            dx, dy = end['x_m'] - x, end['y_m'] - y
            color = colors[i]
            ax.plot([x, rx['x_m']], [y, rx['y_m']], color='#9BADB9', lw=.8, ls=':')
            ax.scatter(x, y, s=30, color=color, zorder=4)
            ax.annotate('', (x + dx, y + dy), (x, y), arrowprops={'arrowstyle': '->', 'color': color, 'lw': 2.1})
            ax.annotate(f'N{i+1}', (x, y), xytext=(5, 4), textcoords='offset points', color=color, fontsize=10)
        ax.legend(loc='upper left', frameon=False, ncol=2)
        fig.savefig(out / '03_五组实验配置及场景图' / (key + '_节点与运动.svg'))
        plt.close(fig)

    measured = [r for r in controls if r['class'] == 'A03']
    for variable, title, outname in [('noise_psd_db', '噪声谱级 / dB re 1 μPa²/Hz', 'BER与噪声谱级'),
                                       ('median_snr_db', '目标接收 SNR 中位数 / dB', 'BER与接收SNR')]:
        fig, ax = plt.subplots(figsize=(8, 4.6), layout='constrained')
        for key, color in zip(('T01', 'T03'), colors):
            rows = sorted([r for r in measured if r['group'] == key], key=lambda r: float(r[variable]))
            ax.plot([float(r[variable]) for r in rows], [float(r['ber']) for r in rows], 'o-', color=color, label=key)
        ax.set(xlabel=title, ylabel='载荷 BER', yscale='symlog', ylim=(-.000005, .36))
        ax.axhline(.0001, color='#AA493A', ls='--', lw=1, label='10⁻⁴ 指标线')
        ax.grid(alpha=.18)
        ax.legend(frameon=False)
        fig.savefig(out / '06_可编辑图表素材' / (outname + '.svg'))
        plt.close(fig)
    fig, ax = plt.subplots(figsize=(8, 4.5), layout='constrained')
    ax.bar([r['group'] for r in groups], [r['max_task_s'] for r in groups], color='#007799')
    ax.set(ylabel='成功轮次端到端最大耗时 / s', xlabel='五组正式试验')
    ax.grid(axis='y', alpha=.2)
    fig.savefig(out / '06_可编辑图表素材' / '最大探测耗时.svg')
    plt.close(fig)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.5), layout='constrained', sharex=True, sharey=True)
    for key, color in zip(('T01', 'T03'), colors):
        rows = sorted([r for r in measured if r['group'] == key], key=lambda r: float(r['noise_psd_db']))
        psd = [float(r['noise_psd_db']) for r in rows]
        axes[0].plot(psd, [int(r['target_crc_failures']) / int(r['sent_frames']) for r in rows], 'o-', color=color, label=key)
        axes[1].plot(psd, [int(r['delivered_frames']) / int(r['sent_frames']) for r in rows], 'o-', color=color, label=key)
    for axis, label in zip(axes, ('目标 CRC 失败率', '目标业务交付率')):
        axis.set(xlabel='噪声谱级 / dB', title=label, ylim=(-.04, 1.04))
        axis.grid(alpha=.2)
        axis.legend(frameon=False)
    fig.savefig(out / '06_可编辑图表素材' / 'CRC与交付率.svg')
    plt.close(fig)


def slides(out, frozen, groups, controls):
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.33), Inches(7.5)

    def slide(title, subtitle):
        page = deck.slides.add_slide(deck.slide_layouts[6])
        page.background.fill.solid()
        page.background.fill.fore_color.rgb = RGBColor(247, 250, 251)
        text(page, title, .65, .40, 11.9, .60, 28, (14, 60, 80))
        text(page, subtitle, .68, 1.16, 11.93, .52, 14, (71, 97, 110))
        return page

    def text(page, value, x, y, w, h, size, color):
        box = page.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        par = box.text_frame.paragraphs[0]
        par.text = value
        par.font.name = '微软雅黑'
        par.font.size = Ppt(size)
        par.font.color.rgb = RGBColor(*color)
        return box

    def process(title, subtitle, nodes):
        page = slide(title, subtitle)
        width = (12.05 - .35 * (len(nodes)-1)) / len(nodes)
        for i, node in enumerate(nodes):
            x = .65 + i * (width + .35)
            box = page.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(2.64), Inches(width), Inches(1.27))
            box.fill.solid()
            box.fill.fore_color.rgb = RGBColor(223, 238, 244)
            box.line.color.rgb = RGBColor(104, 159, 178)
            box.text_frame.word_wrap = True
            box.text_frame.paragraphs[0].text = node
            box.text_frame.paragraphs[0].font.name = '微软雅黑'
            box.text_frame.paragraphs[0].font.size = Ppt(15)
            box.text_frame.paragraphs[0].font.color.rgb = RGBColor(14, 60, 80)
            if i + 1 < len(nodes):
                shape = page.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x+width+.04), Inches(3.15), Inches(.27), Inches(.20))
                shape.fill.solid()
                shape.fill.fore_color.rgb = RGBColor(0, 119, 153)
                shape.line.fill.background()
        return page

    def chart(page, kind, data, legend=True):
        obj = page.shapes.add_chart(kind, Inches(.72), Inches(1.76), Inches(11.94), Inches(5.12), data).chart
        obj.has_legend = legend
        if legend:
            obj.legend.position = XL_LEGEND_POSITION.BOTTOM
        return obj

    process('ns-3 仿真执行机制', '每个正式运行由已冻结的定义和固定资源身份启动。',
            ['冻结实验定义', '轨迹与规划', 'ns-3 事件队列', '波形接收与交付', '证据归档'])
    process('模式 B 波形链', 'BFSK 采用已有波形采样、传播、噪声叠加和接收恢复。',
            ['BFSK 调制', 'BELLHOP 多径', 'AWGN', '相位同步与解调', 'CRC 与业务交付'])
    process('特征载荷与 CRC', '有效载荷 120 bit，完整帧 152 bit，每帧发射占用 2 s。',
            ['类型 1 B／序号 2 B', '相对采样时刻 4 B', 'X、Y 各 2 B', '方位 2 B／质量 2 B', 'CRC-32 4 B'])
    process('方位特征融合', '用本轮实际到达且有效的不同来源观测建立平面定位方程。',
            ['解码节点位置与方位', '法向量 n 与常数 c', '累加 AᵀA、Aᵀc', '求解平面坐标'])
    process('动态周期 TDMA', '全局传播保守上界与 0.2 s 安全余量用于计算每个通信时隙。',
            ['查本轮待发需求', '计算实际帧占用', '核对全局传播上界', '滚动分配发送机会', '保留末端融合窗口'])
    process('单轮探测时序', '任务结束封闭观测集合。时序由同一个 ns-3 仿真时钟记录。',
            ['t0 开始', 't1 特征就绪', 't2 最后入选接收', 't3 融合开始', 't4 结果输出', 't5 下一轮'])
    for label, scene in frozen['scenes'].items():
        d = scene['definition']
        page = slide(f'{label}　节点与运动轨迹', f'水深 {scene["depth_m"]} m，局部坐标单位 m。M 表示融合节点，T 表示固定目标。')
        data = XyChartData()
        for asset in d['trajectory_assets']:
            track = asset['tracks'][0]
            s = data.add_series('M' if track['track_id'] == 'N0' else track['track_id'])
            for p in track['points'][:2]:
                s.add_data_point(p['x_m'], p['y_m'])
        target = data.add_series('T')
        target.add_data_point(d['experiment']['target_x_m'], d['experiment']['target_y_m'])
        obj = chart(page, XL_CHART_TYPE.XY_SCATTER_LINES, data)
        obj.category_axis.minimum_scale, obj.category_axis.maximum_scale = 0, 300
        obj.value_axis.minimum_scale, obj.value_axis.maximum_scale = -100, 100
        for s in obj.series:
            s.marker.style, s.marker.size = XL_MARKER_STYLE.CIRCLE, 6
    noise = load_csv(out / '07_技术支撑实验' / 'A01_噪声模型校验.csv')
    data = CategoryChartData()
    data.categories = [r['wind_mps'] + ' m/s' for r in noise]
    data.add_series('模型输入 PSD / dB', [float(r['band_average_psd_db']) for r in noise])
    data.add_series('样本 PSD / dB', [float(r['measured_psd_db']) for r in noise])
    chart(slide('AWGN 谱级标定', '以 23–27 kHz 限带平均谱级作为平坦复基带噪声输入。'),
          XL_CHART_TYPE.COLUMN_CLUSTERED, data)
    for col, title in [('noise_psd_db', '载荷 BER 与噪声谱级'), ('median_snr_db', '载荷 BER 与目标接收 SNR')]:
        data = XyChartData()
        for group in ('T01', 'T03'):
            series = data.add_series(group)
            rows = sorted([r for r in controls if r['class'] == 'A03' and r['group'] == group], key=lambda r: float(r[col]))
            for r in rows:
                series.add_data_point(float(r[col]), float(r['ber']))
        chart(slide(title, '固定几何对照。使用实解调的错误载荷位数与可比较位数。'),
              XL_CHART_TYPE.XY_SCATTER_LINES, data)
    data = CategoryChartData()
    data.categories = [r['group'] for r in groups]
    data.add_series('最大成功耗时 / s', [r['max_task_s'] for r in groups])
    chart(slide('五组探测耗时', '统计任务开始至结果输出。失败轮次保留在工作簿逐轮表。'),
          XL_CHART_TYPE.COLUMN_CLUSTERED, data, False)
    data = CategoryChartData()
    comparison_groups = ['T01', 'T03']
    data.categories = comparison_groups
    for variant, label in [('fixed-tdma','固定 TDMA'), ('original-adaptive','原自适应'), ('dynamic','动态周期')]:
        data.add_series(label, [float(next(row['avg_task_period_s'] for row in controls
                                     if row['group']==g and row['class']=='C' and row['variant']==variant))
                                     for g in comparison_groups])
    chart(slide('TDMA 同负载对照', '固定几何和紧凑固定窗口条件下，三种调度的启动周期一致。'),
          XL_CHART_TYPE.COLUMN_CLUSTERED, data)
    deck.save(out / '06_可编辑图表素材' / '综合性能实验图表素材.pptx')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('batch', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    out = args.output
    frozen = load_json(args.batch / 'frozen.json')
    groups = load_json(out / '02_指标验算工作簿' / '分组统计.json')
    raw = out / '08_原始证据与复现脚本'
    frames, tasks, fused = [load_csv(raw / name) for name in ('逐帧载荷与时间.csv', '逐轮任务时序.csv', '逐次融合复算.csv')]
    controls = load_csv(out / '07_技术支撑实验' / 'A03与C_逐次统计.csv')
    write_reports(out, frozen, groups, frames, fused, tasks, controls)
    plot_scenes(out, frozen, controls, groups)
    slides(out, frozen, groups, controls)


if __name__ == '__main__':
    main()
