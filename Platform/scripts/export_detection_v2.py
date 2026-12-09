#!/usr/bin/env python3
"""Produce the detection V2 review workbook and compact, human-readable evidence tables."""

import argparse
from collections import defaultdict
import csv
import json
import math
from pathlib import Path
import statistics

from scipy.stats import beta
import xlsxwriter

from recompute_bearing_evidence import observation


def read(path):
    return json.loads(path.read_bytes())


def csv_file(path, rows):
    if rows:
        with path.open('w', encoding='utf-8-sig', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def percentiles(values):
    values = sorted(values)
    return (min(values), statistics.fmean(values), values[math.ceil(.95 * len(values)) - 1], max(values))


def exact_ci(errors, count):
    return [float(beta.ppf(.025, errors, count - errors + 1)) if errors else 0,
            float(beta.ppf(.975, errors + 1, count - errors)) if errors < count else 1]


def summarize(records):
    totals = defaultdict(list)
    for record in records:
        totals[record['group']].append(record)
    result = []
    for group, records in totals.items():
        if any(r['worker_exit'] for r in records):
            raise ValueError('The formal batch contains failed Worker executions')
        cols = ('sent_frames', 'delivered_frames', 'compared_frames', 'compared_bits', 'error_bits',
                'target_crc_failures', 'completed_task_count', 'failed_task_count', 'payload_bits_sent', 'airtime_ns')
        sums = {column: sum(r[column] for r in records) for column in cols}
        for column in ('sync_failures', 'no_reception', 'other_physical_failures'):
            sums[column] = sum(r.get(column, 0) for r in records)
        point = sums['error_bits'] / sums['compared_bits']
        upper95 = float(beta.ppf(.95, sums['error_bits'] + 1, sums['compared_bits'] - sums['error_bits'])) \
            if sums['error_bits'] < sums['compared_bits'] else 1.0
        longest = max(records, key=lambda r: r['maximum_task_ns'] or 0)
        result.append({'group': group, 'runs': len(records), **sums, 'ber': point,
                       'ber95_conditional': exact_ci(sums['error_bits'], sums['compared_bits']),
                       'ber_upper95_one_sided': upper95,
                       'ber_pass': point <= .0001,
                       'min_obs': min(r['minimum_observations'] for r in records if r['minimum_observations'] is not None),
                       'min_sources': min(r['minimum_sources'] for r in records if r['minimum_sources'] is not None),
                       'max_task_s': longest['maximum_task_ns'] / 1e9, 'max_task_run': longest['run_id']})
    return result


def extract(batch, name):
    for directory in sorted((batch / name).glob('*/*')):
        archive = read(next((directory / 'bearing-evidence').glob('*.json')))
        definition = read(next((directory / 'definitions').glob('*.json')))
        recomputed = read(directory / 'independent.json')
        stream = [json.loads(line) for line in (directory / 'events.ndjson').read_text().splitlines()]
        result = stream[-1]['result']
        trace = [row['trace'] for row in stream if 'trace' in row]
        values = {frame['transmission_id']: frame for frame in recomputed['frame_statistics']}
        receiver = str(definition['experiment']['fusion_receiver_node_id'])
        receptions = {event['payload']['transmission_id']: event for event in trace if event['kind'] == 'Reception'
                      and event['payload']['receiver_node_id'] == receiver}
        decisions = {r['transmission_id']: r for r in archive['rx_decisions'] if r['receiver_node_id'] == receiver}
        features = {(r['source_node_id'], r['observation_sequence']): r for r in archive['accepted_features']}
        yield directory, definition, archive, recomputed, result, values, receptions, decisions, features


def write_report_inputs(ws, groups, frozen, formal, examples, fits, seconds, scientific):
    """Link the report's seven tables directly to the workbook calculations."""
    cursor = 1

    def section(name, columns):
        nonlocal cursor
        ws.write_row(cursor, 0, [name, *columns])
        cursor += 1

    def row(values, links=()):
        nonlocal cursor
        ws.write_row(cursor, 0, values)
        for column, formula, value, fmt in links:
            ws.write_formula(cursor, column, '=' + formula, fmt, value)
        cursor += 1

    section('表4-1', ['组别','环境','水深 m','移动节点','正式轮数','声源级 dB','噪声PSD dB','融合计算 ns'])
    for r in groups:
        g = r['group']
        s = frozen['scenes'][g]
        d = s['definition']
        row(['',g,d['environment']['asset_id'],s['depth_m'],len(d['nodes'])-1,
             frozen['cycles']*frozen['repeats'],d['experiment']['source_level_db'],
             d['experiment']['waveform_noise_psd_db_re_1upa2_per_hz'],d['detection_task_v2']['fusion_calculation_ns']])
    section('表4-2', ['组别','运行编号','正式种子','任务数','定义 SHA-256','Worker SHA-256'])
    for run in formal:
        row(['',run['group'],run['run_id'],run['seed'],frozen['cycles'],run['definition_sha256'],frozen['worker_sha256']])
    section('表4-3', ['组别','运行编号','发送编号','载荷 bit','起始 ns','结束 ns','发射 s','载荷速率 bit/s','实际样点','实际采样率 Hz'])
    for r in groups:
        g = r['group']
        index,run,tx,start,end = examples[g]
        base = "'05_逐帧收发'!"
        row(['',g,run,tx,None,str(start),str(end)], [
            (4,f'{base}K{index}',120,None),(7,f'{base}O{index}',2,seconds),
            (8,f'{base}P{index}',60,None),(9,f'{base}V{index}',320,None),(10,f'{base}W{index}',160,None)])
    section('表4-4', ['组别','实际发送','比较帧','比较bit','错误bit','BER','同步失败','CRC通过','CRC失败','业务交付',
        '交付率','95%单侧上界'])
    for i,r in enumerate(groups,2):
        base = "'01_指标总览'!"
        fields = [('C',r['sent_frames'],None),('T',r['compared_frames'],None),('D',r['compared_bits'],None),
                  ('E',r['error_bits'],None),('F',r['ber'],scientific),('U',r['sync_failures'],None),
                  ('X',r['compared_frames']-r['target_crc_failures'],None),('O',r['target_crc_failures'],None),
                  ('P',r['delivered_frames'],None),('Y',r['delivered_frames']/r['sent_frames'],seconds),
                  ('Z',r['ber_upper95_one_sided'],scientific)]
        row(['',r['group']], [(j,f'{base}{col}{i}',value,fmt) for j,(col,value,fmt) in enumerate(fields,2)])
    section('表4-5', ['组别','生成及发送特征','交付特征','融合成功','失败轮','最少方位点','最少独立来源'])
    for i,r in enumerate(groups,2):
        fields=[('C','sent_frames'),('P','delivered_frames'),('H','completed_task_count'),('I','failed_task_count'),
                ('J','min_obs'),('K','min_sources')]
        row(['',r['group']], [(j,f"'01_指标总览'!{col}{i}",r[key],None) for j,(col,key) in enumerate(fields,2)])
    section('表4-6', ['组别','运行编号','轮次','有效观测','原估计X m','原估计Y m','复算X m','复算Y m','复算差 m','定位误差 m'])
    for r in groups:
        g = r['group']
        index,run,task,points,x1,y1,x2,y2,difference,error = fits[g]
        fields=[('E',points,None),('G',x1,seconds),('H',y1,seconds),('Q',x2,seconds),('R',y2,seconds),
                ('S',difference,scientific),('T',error,seconds)]
        row(['',g,run,task],[(j,f"'08_融合复算'!{col}{index}",value,fmt) for j,(col,value,fmt) in enumerate(fields,4)])
    section('表4-7', ['组别','最大耗时运行','最大耗时轮','最小 s','平均 s','最大 s','启动周期最大 s','更新间隔最大 s','失败轮'])
    for i,r in enumerate(groups,2):
        time=r['end_to_end_s']
        fields=[('AA',time[0]),('AB',time[1]),('L',time[3]),('AC',r['start_interval_max_s']),('AD',r['update_interval_max_s'])]
        row(['',r['group'],r['max_task_run'],r['max_task_id']],[(j,f"'01_指标总览'!{col}{i}",v,seconds)
            for j,(col,v) in enumerate(fields,4)] + [(9,f"'01_指标总览'!I{i}",r['failed_task_count'],None)])


def build(batch, out):
    formal = read(batch / 'B_run_summary.json')
    frozen = read(batch / 'frozen.json')
    v3 = 'frame' in frozen
    raw = out / ('06_原始实验记录与复现' if v3 else '08_原始证据与复现脚本')
    workbook_dir = out / ('02_综合性能测试与指标验算' if v3 else '02_指标验算工作簿')
    groups = summarize(formal)
    book = xlsxwriter.Workbook(workbook_dir / '综合性能测试与指标验算.xlsx',
                               {'constant_memory': True, 'strings_to_formulas': False})
    base_header = book.add_format({'bg_color': '#0C425B', 'font_color': 'white', 'bold': True})
    f_seconds = book.add_format({'num_format': '0.000000'})
    f_science = book.add_format({'num_format': '0.00E+00'})
    f_decimal = book.add_format({'num_format': '0.00'})

    def sheet(name, titles):
        worksheet = book.add_worksheet(name)
        worksheet.freeze_panes(1, min(2, len(titles) - 1))
        worksheet.write_row(0, 0, titles, base_header)
        worksheet.set_row(0, 25)
        for i, col in enumerate(titles):
            worksheet.set_column(i, i, min(45, max(13, 5 + len(col) * 2)))
        return worksheet

    notes = sheet('00_使用说明', ['项目', '核对方法'])
    notes.set_column('B:B', 100)
    for i, row in enumerate([
        ('状态', 'V3.0 正式仿真复测。机构独立查证使用本批冻结配置与原始记录。'
         if v3 else '项目组内部复测。T02–T05 的 BER 超过 10⁻⁴，现有数据用于整改核查。'),
        ('载荷发射速率', '05逐帧收发：有效字节 × 8 ÷ 发射时长。320 个样点已包含训练、循环前缀和补齐。'
         if v3 else '05逐帧收发：有效字节 × 8 ÷ 发射时长。整帧含 CRC，帧速率口径不同。'),
        ('通信误码率', '06误码复算：异或原始载荷与目标端恢复载荷的 15 个字节，对每个异或字节查表计数。'),
        ('特征级融合', '07融合观测按本轮真实交付解码。08融合复算汇总法向方程并求解。'),
        ('探测耗时', '09探测周期由 t4−t0 直接求得。失败轮和无下轮的末轮保留相应空项。'),
        ('时间精度', '纳秒原值按文本保存。公式使用相对运行起点的数值秒。'),
        ('区间含义', '95% Clopper–Pearson 区间假定独立同分布比特。实际链路可出现相关误码。'),
        ('系统边界', '使用 WOA 浅海替代剖面、BELLHOP 数值声场及经验噪声。'),
        ('统计范围', '按实际仿真目标节点、帧和独立任务统计。原始记录见同批复现包。'),
    ], 1):
        notes.write_row(i, 0, row)
    overall = sheet('01_指标总览', ['组别', '计划轮次', '帧数', '可比较位数', '错误 bit', 'BER', 'BER 判定',
                                    '成功轮次', '失败轮次', '最小方位点', '最小来源', '最大探测 s',
                                    '载荷率 bit/s', '含CRC等效率 bit/s' if v3 else '整帧率 bit/s', 'CRC失败', '已交付',
                                    '95%区间下界¹', '95%区间上界¹', '最大耗时运行',
                                    *(['可比较帧', '同步失败', '未到达', '其他未解调', 'CRC通过', '交付率',
                                       '95%单侧上界¹', '最小探测 s', '平均探测 s', '周期最大 s', '更新间隔最大 s'] if v3 else [])])
    cfg = sheet('02_实验配置', ['组别', '深度 m', '节点', '种子', '轮次', '噪声谱级 dB', '载频 Hz', '配置带宽 Hz',
                               '声源级 dB', '环境', '融合计算 ns', '规划预算 s',
                               *(['OSDM星座','接收机版本','K','M','CP 样点','采样率 Hz','每帧样点','补齐 bit','同步门槛',
                                  '同步搜索点','冻结定义 SHA-256'] if v3 else [])])
    tracks = sheet('03_节点与轨迹', ['组别', '节点', '轨迹时刻 s', 'X m', 'Y m', 'Z m', '场景目标 X m', '场景目标 Y m'])
    scheduling = sheet('04_通信调度', ['组别', '运行', '任务', '发射帧数', '有效载荷 bit', '任务开始 s', '通信截止 s',
                                     '周期提交 s', '占空比', '任务有效吞吐 bit/s'])
    tx = sheet('05_逐帧收发', ['组别', '运行', '任务', '发送节点', '传输编号', '发送载荷 hex', '恢复载荷 hex',
                               '发送开始 ns', '发送结束 ns', '目标接收完成 ns', '载荷 bit', '全帧 bit',
                               '开始 s', '结束 s', '发射时长 s', '载荷速率 bit/s',
                               '含CRC比特率 bit/s' if v3 else '整帧速率 bit/s',
                               '目标接收状态', '接收SNR dB', 'CRC',
                               *(['物理层判定', '样点数', '采样率 Hz', '样点复算 s', '载荷时长一致', '原始完整帧',
                                  '恢复完整帧'] if v3 else [])])
    bit = sheet('06_误码复算', ['组别', '运行', '传输编号', '发送载荷 hex', '恢复载荷 hex', '比特数', '软件错误 bit',
                                *[f'字节{i+1} XOR' for i in range(15)], '复算错误 bit', '复算差'])
    samples = sheet('07_融合观测', ['组别', '运行', '任务', '融合编号', '来源节点', '观测序号', '采样 ns',
                                    'X m', 'Y m', '方位 °', '载荷 hex', '接收编号', 'nx', 'ny', 'c',
                                    'nx²', 'nx·ny', 'ny²', 'nx·c', 'ny·c'])
    fits = sheet('08_融合复算', ['组别', '运行', '任务', '融合编号', '观测数', '独立来源', '软件X m', '软件Y m',
                                  '目标X m', '目标Y m', 'Σnx²', 'Σnx·ny', 'Σny²', 'Σnx·c', 'Σny·c',
                                  '法方程行列式', '复算X m', '复算Y m', '复算差 m', '定位误差 m'])
    tasks = sheet('09_探测周期', ['组别', '运行', '任务', '状态', *[f't{i} ns' for i in range(6)],
                                  *[f't{i} s' for i in range(6)], '汇聚 s', '融合等待 s', '融合计算 s',
                                  '端到端 s', '任务周期 s', '结果更新间隔 s', '有效观测', '独立来源'])
    statistics_sheet = sheet('10_分组统计', ['组别', '运行', '种子', '目标节点', '实际帧', '可比较帧', '比较bit',
                                              '错误bit', 'BER', 'CRC失败', '交付帧', '成功轮', '失败轮',
                                              '最大探测 s', '置信下界¹', '置信上界¹',
                                              *(['同步失败', '未到达', '其他未解调', '95%单侧上界¹'] if v3 else [])])
    anomalies = sheet('11_异常记录', ['组别', '运行', '任务', '状态', '通过CRC且获纳的来源数'])
    tables = sheet('12_报告表格', ['表号', '数据来源', '选取列'])
    lookup = sheet('位计数表', ['字节整数', '置位数'])
    report_data = sheet('13_报告取数', ['表号', '组别', '运行或环境', *[f'数据列{i}' for i in range(1,12)]]) if v3 else None
    for byte in range(256):
        lookup.write_row(byte + 1, 0, [byte, byte.bit_count()])
    for idx, row in enumerate([
        ('4-1', '02_实验配置 + 场景运动包络', '水深、来源数、种子、轨迹、噪声'),
        ('4-2', '05_逐帧收发', '载荷、开始和结束、速率'),
        ('4-3', '06_误码复算', '原始/恢复负载、异或、位计数'),
        ('4-4', '01_指标总览', '误码率、比较覆盖、CRC、交付'),
        ('4-5', '08_融合复算 + 01_指标总览', '成功、失败、最少独立来源'),
        ('4-6', '08_融合复算', '定位估计、复算差与定位误差'),
        ('4-7', '09_探测周期', 't0 至 t5 与最大端到端时长'),
    ], 1):
        tables.write_row(idx, 0, row)
    c_cfg = c_tracks = c_tx = c_bit = c_sample = c_fit = c_task = c_schedule = c_issues = 1
    frames_csv, tasks_csv, fusion_csv, control_csv = [], [], [], []
    group_bounds = defaultdict(lambda: defaultdict(list))
    per_link = defaultdict(lambda: [0, 0, 0, []])
    frozen_jobs = {entry['seed']:entry for entry in frozen.get('jobs', [])}
    examples = {}
    fit_examples = {}
    for i, group in enumerate(groups, 1):
        config = frozen['scenes'][group['group']]
        definition, experiment = config['definition'], config['definition']['experiment']
        for seed in frozen['seeds'][group['group']]:
            cfg.write_row(c_cfg, 0, [group['group'], config['depth_m'], len(definition['nodes']) - 1, seed, frozen['cycles'],
                        experiment['waveform_noise_psd_db_re_1upa2_per_hz'], experiment['center_frequency_hz'],
                        experiment['occupied_bandwidth_hz'], experiment['source_level_db'], definition['environment']['asset_id'],
                        definition['detection_task_v2']['fusion_calculation_ns'], experiment['planning_cycle_duration_ns'] / 1e9])
            if v3:
                osdm = experiment['osdm']
                cfg.write_row(c_cfg, 12, [osdm['constellation'],osdm['receiver_version'],osdm['block_length'],
                    osdm['vector_length'],osdm['cyclic_prefix'],frozen['frame']['sample_rate_hz'],frozen['frame']['samples'],
                    frozen['frame']['pad_bits'],osdm['minimum_sync_correlation'],osdm['maximum_sync_search'],
                    frozen_jobs[seed]['definition_sha256']])
            c_cfg += 1
        for asset in definition['trajectory_assets']:
            track = asset['tracks'][0]
            for point in track['points']:
                tracks.write_row(c_tracks, 0, [group['group'], track['track_id'], point['time_ns'] / 1e9,
                                 point['x_m'], point['y_m'], point['z_m'], experiment['target_x_m'], experiment['target_y_m']])
                c_tracks += 1

    for folder, definition, capture, recomputed, result, stats, receptions, decisions, features in extract(batch, 'B'):
        run, group = recomputed['run_id'], folder.parent.name
        key = group_bounds[group]
        completed = {row['fusion_id']: row for row in recomputed['tasks'] if row['fusion_id']}
        saved_fusions = {r['fusion_sequence']: r for r in result['fusion_results']}
        rx_diagnostics = {row['transmission_id']:row for row in read(folder/'target-reception.json')} if v3 else {}
        group_frames = defaultdict(list)
        task_number = 0
        for row in capture['tx_frames']:
            start, end = int(row['started_at_ns']), int(row['ended_at_ns'])
            while start >= recomputed['tasks'][task_number]['commit_ns']:
                task_number += 1
            event, decision = receptions.get(row['transmission_id']), decisions.get(row['transmission_id'])
            parsed = stats[row['transmission_id']]
            wave = event['payload']['waveform'] if event else None
            received = decision['frame_hex'][:-8] if decision else None
            snr = 10 * math.log10(wave['signal_power_upa2'] / wave['noise_power_upa2']) if wave and wave['signal_power_upa2'] > 0 and wave['noise_power_upa2'] > 0 else None
            status = event['payload']['disposition'] if event else 'NoReception'
            seconds = (end - start) / 1e9
            group_frames[task_number].append((seconds, status))
            integer_time = event['occurred_at_ns'] if event else None
            crc = decision['crc_ok'] if decision else None
            header = [group, run, task_number + 1, row['sender_node_id'], row['transmission_id'], row['payload_hex'],
                      received, str(start), str(end), integer_time]
            tx.write_row(c_tx, 0, header)
            excel = c_tx + 1
            tx.write_formula(c_tx, 10, f'=LEN(F{excel})*4', None, 120)
            frame_bits = len(row['frame_hex']) * 4
            tx.write(c_tx, 11, frame_bits)
            tx.write_row(c_tx, 12, [start / 1e9, end / 1e9], f_seconds)
            duration = f'(I{excel}-H{excel})/1E9' if v3 else f'N{excel}-M{excel}'
            tx.write_formula(c_tx, 14, '=' + duration, f_seconds, seconds)
            tx.write_formula(c_tx, 15, f'=K{excel}/O{excel}', f_decimal, 120 / seconds)
            tx.write_formula(c_tx, 16, f'=L{excel}/O{excel}', f_decimal, frame_bits / seconds)
            tx.write_row(c_tx, 17, [status, snr, crc])
            phy_failure = rx_diagnostics.get(row['transmission_id'], {}).get('physical_failure')
            if v3:
                tx.write_row(c_tx, 20, [phy_failure, row['sample_count'], row['sample_rate_hz']])
                tx.write_formula(c_tx,23,f'=V{excel}/W{excel}',f_seconds,seconds)
                tx.write_formula(c_tx,24,f'=ABS(X{excel}-O{excel})<1E-9',None,True)
                tx.write_row(c_tx,25,[row['frame_hex'], decision['frame_hex'] if decision else None])
                examples.setdefault(group,(excel,run,row['transmission_id'],start,end))
            key['tx'].append(excel)
            c_tx += 1
            frames_csv.append(dict(zip(['group', 'run', 'task', 'source_node', 'transmission_id', 'tx_hex', 'rx_hex',
                                   'start_ns', 'end_ns', 'rx_complete_ns'], header)) | {
                                   'tx_frame_hex': row['frame_hex'], 'rx_frame_hex': decision['frame_hex'] if decision else None,
                                   'sample_count': row['sample_count'], 'sample_rate_hz': row['sample_rate_hz'],
                                   'compared_bits': parsed.get('compared_bits'), 'error_bits': parsed.get('error_bits'),
                                   'crc_ok': crc, 'target_disposition': status, 'snr_db': snr, 'physical_failure': phy_failure})
            link = per_link[(group, run, row['sender_node_id'])]
            link[0] += parsed.get('compared_bits', 0)
            link[1] += parsed.get('error_bits', 0)
            link[2] += status == 'LocalDelivery'
            if snr is not None:
                link[3].append(snr)
            if decision:
                error = parsed['error_bits']
                excel = c_bit + 1
                key['bits'].append(excel)
                bit.write_row(c_bit, 0, [group, run, row['transmission_id'], row['payload_hex'], received, 120, error])
                if v3:
                    bit.write_formula(c_bit, 5, f'=IF(LEN(D{excel})=LEN(E{excel}),4*LEN(D{excel}),NA())', None, 120)
                xor = [a ^ b for a, b in zip(bytes.fromhex(row['payload_hex']), bytes.fromhex(received))]
                for n, value in enumerate(xor):
                    offset = n * 2 + 1
                    bit.write_formula(c_bit, n + 7,
                                      f'=_xlfn.BITXOR(HEX2DEC(MID(D{excel},{offset},2)),HEX2DEC(MID(E{excel},{offset},2)))',
                                      None, value)
                terms = ','.join(f"INDEX('位计数表'!$B$2:$B$257,{chr(72+n)}{excel}+1)" for n in range(15))
                bit.write_formula(c_bit, 22, f'=SUM({terms})', None, error)
                bit.write_formula(c_bit, 23, f'=W{excel}-G{excel}', None, 0)
                c_bit += 1
        for task in recomputed['tasks']:
            label = int(task['task_id']) + 1
            times = [task[f't{i}_ns'] for i in range(6)]
            excel = c_task + 1
            key['tasks'].append(excel)
            tasks.write_row(c_task, 0, [group, run, label, task['state'],
                                       *[str(t) if t is not None else None for t in times]])
            for n, point in enumerate(times):
                if point is not None:
                    tasks.write_number(c_task, 10 + n, point / 1e9, f_seconds)
            previous_success = key.get('last_success', [excel])[-1]
            timestamp_columns = dict(zip('KLMNOP', 'EFGHIJ'))
            measures = [
                ('gathering_ns', 'M', 'K', excel), ('waiting_ns', 'N', 'M', excel),
                ('calculation_ns', 'O', 'N', excel), ('end_to_end_ns', 'O', 'K', excel),
                ('start_interval_ns', 'P', 'K', excel), ('update_interval_ns', 'O', 'O', previous_success),
            ]
            for n, (name, end_col, start_col, start_row) in enumerate(measures):
                value = task[name]
                if value is not None:
                    if name == 'calculation_ns' and times[4] is None:
                        tasks.write_number(c_task, 16 + n, value / 1e9, f_seconds)
                    else:
                        if v3:
                            expr = f'({timestamp_columns[end_col]}{excel}-{timestamp_columns[start_col]}{start_row})/1E9'
                        else:
                            expr = f'{end_col}{excel}-{start_col}{start_row}'
                        tasks.write_formula(c_task, 16 + n, '=' + expr, f_seconds, value / 1e9)
            if task['state'] == 'Completed':
                key['last_success'] = [excel]
            tasks.write_row(c_task, 22, [task['accepted_observations'], task['accepted_sources']])
            tasks_csv.append({'group': group, 'run': run, **task})
            active = group_frames[label - 1]
            used = sum(x[0] for x in active)
            delivered = sum(x[1] == 'LocalDelivery' for x in active) * 120
            interval = (task['commit_ns'] - times[0]) / 1e9
            scheduling.write_row(c_schedule, 0, [group, run, label, len(active), len(active) * 120,
                                 times[0] / 1e9, task['decision_deadline_ns'] / 1e9, task['commit_ns'] / 1e9,
                                 used / interval, delivered / interval])
            c_schedule += 1
            if task['state'] != 'Completed':
                anomalies.write_row(c_issues, 0, [group, run, label, task['state'], task['accepted_sources']])
                c_issues += 1
            c_task += 1
        for fused in recomputed['fusion_windows']:
            fid = fused['fusion_id']
            task_num = int(completed[fid]['task_id']) + 1
            saved = saved_fusions[fid]
            observations = []
            sample_first = c_sample + 1
            for node, sequence in fused['observation_keys']:
                row = features[(node, sequence)]
                _, sample_ns, x, y, angle = observation(bytes.fromhex(row['payload_hex']), 0)
                radians = math.radians(angle / 100)
                nx, ny = -math.sin(radians), math.cos(radians)
                rhs = nx * x + ny * y
                numbers = [nx * nx, nx * ny, ny * ny, nx * rhs, ny * rhs]
                observations.append(numbers)
                samples.write_row(c_sample, 0, [group, run, task_num, fid, node, sequence, str(sample_ns),
                                  x, y, angle / 100, row['payload_hex'], row['reception_id']])
                excel = c_sample + 1
                formulas = [f'-SIN(RADIANS(J{excel}))', f'COS(RADIANS(J{excel}))', f'M{excel}*H{excel}+N{excel}*I{excel}',
                            f'M{excel}^2', f'M{excel}*N{excel}', f'N{excel}^2', f'M{excel}*O{excel}', f'N{excel}*O{excel}']
                for index, (formula, value) in enumerate(zip(formulas, [nx, ny, rhs, *numbers])):
                    samples.write_formula(c_sample, 12 + index, '=' + formula, None, value)
                c_sample += 1
            saved_x, saved_y = saved['estimated_target_x_meters'], saved['estimated_target_y_meters']
            x, y = fused['x_m'], fused['y_m']
            target = definition['experiment']['target_x_m'], definition['experiment']['target_y_m']
            difference, localization_error = math.dist((x, y), (saved_x, saved_y)), math.dist((saved_x, saved_y), target)
            numerics = [math.fsum(items) for items in zip(*observations)]
            a, b, d = numerics[:3]
            values = [group, run, task_num, fid, len(observations), fused['sources'], saved_x, saved_y, *target]
            fits.write_row(c_fit, 0, values)
            excel = c_fit + 1
            key['fits'].append(excel)
            if v3:
                source_cells = f"'07_融合观测'!E{sample_first}:E{c_sample}"
                fits.write_formula(c_fit, 4, f'=COUNTA({source_cells})', None, len(observations))
                fits.write_formula(c_fit, 5, f'=ROUND(SUMPRODUCT(1/COUNTIF({source_cells},{source_cells})),0)',
                                   None, fused['sources'])
            fit_examples.setdefault(group,(excel,run,task_num,len(observations),saved_x,saved_y,x,y,difference,localization_error))
            for n, column in enumerate('PQRST'):
                fits.write_formula(c_fit, 10 + n, f"=SUM('07_融合观测'!{column}{sample_first}:{column}{c_sample})",
                                   None, numerics[n])
            formulas = [f'K{excel}*M{excel}-L{excel}^2', f'(N{excel}*M{excel}-O{excel}*L{excel})/P{excel}',
                        f'(K{excel}*O{excel}-L{excel}*N{excel})/P{excel}',
                        f'SQRT((Q{excel}-G{excel})^2+(R{excel}-H{excel})^2)',
                        f'SQRT((G{excel}-I{excel})^2+(H{excel}-J{excel})^2)']
            for n, (formula, value) in enumerate(zip(formulas, [a * d - b * b, x, y, difference, localization_error])):
                fits.write_formula(c_fit, 15 + n, '=' + formula, f_science if n == 3 else f_seconds, value)
            c_fit += 1
            fusion_csv.append(dict(zip(['group', 'run', 'task', 'fusion', 'points', 'sources', 'x_sim', 'y_sim',
                                        'x_target', 'y_target'], values)) |
                              {'x_recomputed': x, 'y_recomputed': y, 'numeric_difference_m': difference,
                               'localization_error_m': localization_error})

    for i, run in enumerate(formal, 1):
        ci = exact_ci(run['error_bits'], run['compared_bits'])
        statistics_sheet.write_row(i, 0, [run['group'], run['run_id'], run['seed'], 'N0', run['sent_frames'],
            run['compared_frames'], run['compared_bits'], run['error_bits'], run['ber'], run['target_crc_failures'],
            run['delivered_frames'], run['completed_task_count'], run['failed_task_count'], run['maximum_task_ns'] / 1e9, *ci])
        if v3:
            upper = float(beta.ppf(.95,run['error_bits']+1,run['compared_bits']-run['error_bits']))
            statistics_sheet.write_row(i,16,[run['sync_failures'],run['no_reception'],run['other_physical_failures'],upper])
    for i, group in enumerate(groups, 1):
        g = group['group']
        p = i + 1
        key = group_bounds[g]
        sheet_names = {'05_逐帧收发': 'tx', '06_误码复算': 'bits', '09_探测周期': 'tasks', '08_融合复算': 'fits'}

        def span(sheet_name, column):
            r = key[sheet_names[sheet_name]]
            return f"'{sheet_name}'!{column}{r[0]}:{column}{r[-1]}"

        b = span('06_误码复算', 'F')
        e = span('06_误码复算', 'W')
        overall.write(i, 0, g)
        for col, formula, cache, fmt in [
            (1, f'COUNTA({span("09_探测周期", "C")})', 180, None),
            (2, f'COUNTA({span("05_逐帧收发", "E")})', group['sent_frames'], None),
            (3, f'SUM({b})', group['compared_bits'], None), (4, f'SUM({e})', group['error_bits'], None),
            (5, f'E{p}/D{p}', group['ber'], f_science),
            (6, f'IF(F{p}<=1E-4,"符合","超限")', '符合' if group['ber_pass'] else '超限', None),
            (7, f'COUNTIF({span("09_探测周期", "D")},"Completed")', group['completed_task_count'], None),
            (8, f'B{p}-H{p}', group['failed_task_count'], None),
            (9, f'MIN({span("08_融合复算", "E")})', group['min_obs'], None),
            (10, f'MIN({span("08_融合复算", "F")})', group['min_sources'], None),
            (11, f'MAX({span("09_探测周期", "T")})', group['max_task_s'], f_seconds),
            (12, f'SUM({span("05_逐帧收发", "K")})/SUM({span("05_逐帧收发", "O")})', 60, f_decimal),
            (13, f'SUM({span("05_逐帧收发", "L")})/SUM({span("05_逐帧收发", "O")})', 76, f_decimal),
            (14, f'COUNTIF({span("05_逐帧收发", "T")},FALSE)', group['target_crc_failures'], None),
            (15, f'COUNTIF({span("05_逐帧收发", "R")},"LocalDelivery")', group['delivered_frames'], None),
        ]:
            overall.write_formula(i, col, '=' + formula, fmt, cache)
        overall.write_row(i, 16, group['ber95_conditional'], f_science)
        valid = [row for row in tasks_csv if row['group'] == g and row['end_to_end_ns'] is not None]
        group['end_to_end_s'] = percentiles([row['end_to_end_ns'] / 1e9 for row in valid])
        largest = max(valid, key=lambda row: row['end_to_end_ns'])
        group['max_task_id'] = int(largest['task_id']) + 1
        group['max_task_run'] = largest['run']
        overall.write(i, 18, group['max_task_run'])
        all_tasks = [row for row in tasks_csv if row['group']==g]
        group['start_interval_max_s'] = max(row['start_interval_ns'] for row in all_tasks if row['start_interval_ns'] is not None) / 1e9
        group['update_interval_max_s'] = max(row['update_interval_ns'] for row in all_tasks if row['update_interval_ns'] is not None) / 1e9
        if v3:
            for col,formula,value,fmt in [
                (19,f'COUNT({b})',group['compared_frames'],None),
                (20,f'COUNTIF({span("05_逐帧收发","U")},"Synchronization")',group['sync_failures'],None),
                (21,f'COUNTIF({span("05_逐帧收发","U")},"NoReception")',group['no_reception'],None),
                (22,f'C{p}-T{p}-U{p}-V{p}',group['other_physical_failures'],None),
                (23,f'COUNTIF({span("05_逐帧收发","T")},TRUE)',group['compared_frames']-group['target_crc_failures'],None),
                (24,f'P{p}/C{p}',group['delivered_frames']/group['sent_frames'],None),
                (25,f'IF(E{p}=0,1-0.05^(1/D{p}),_xlfn.BETA.INV(0.95,E{p}+1,D{p}-E{p}))',group['ber_upper95_one_sided'],f_science),
                (26,f'MIN({span("09_探测周期","T")})',group['end_to_end_s'][0],f_seconds),
                (27,f'AVERAGE({span("09_探测周期","T")})',group['end_to_end_s'][1],f_seconds),
                (28,f'MAX({span("09_探测周期","U")})',group['start_interval_max_s'],f_seconds),
                (29,f'MAX({span("09_探测周期","V")})',group['update_interval_max_s'],f_seconds),
            ]:
                overall.write_formula(i,col,'='+formula,fmt,value)
    if report_data:
        write_report_inputs(report_data, groups, frozen, formal, examples, fit_examples, f_seconds, f_science)
    for worksheet, last, ncol in [(overall, len(groups), 29 if v3 else 18), (cfg, c_cfg - 1, 22 if v3 else 11), (tracks, c_tracks - 1, 7),
            (scheduling, c_schedule - 1, 9), (tx, c_tx - 1, 26 if v3 else 19), (bit, c_bit - 1, 23), (samples, c_sample - 1, 19),
            (fits, c_fit - 1, 19), (tasks, c_task - 1, 23), (statistics_sheet, len(formal), 19 if v3 else 15), (anomalies, c_issues - 1, 4)]:
        worksheet.autofilter(0, 0, last, ncol)
    if frozen.get('cohort') == 'V3.1 Formal and Separate Boundary':
        from detection_v31_evidence import append_v31
        append_v31(book, sheet, f_seconds, f_science, batch, out, raw, tasks_csv, frames_csv, frozen)
    book.close()
    csv_file(raw / '逐帧载荷与时间.csv', frames_csv)
    csv_file(raw / '逐轮任务时序.csv', tasks_csv)
    csv_file(raw / '逐次融合复算.csv', fusion_csv)
    csv_file(raw / '逐链路对账.csv', [{'group': group, 'run': run, 'source': f'N{node}', 'bits': bits,
             'errors': errors, 'delivered': delivered, 'ber': errors / bits if bits else None,
             'snr_median_db': statistics.median(snrs) if snrs else None}
             for (group, run, node), (bits, errors, delivered, snrs) in sorted(per_link.items())])
    for name in ('A03', 'C'):
        if not (batch / (name + '_run_summary.json')).exists():
            continue
        run_summary = {row['run_id']: row for row in read(batch / (name + '_run_summary.json'))}
        for _, definition, _, rec, _, _, receptions, _, _ in extract(batch, name):
            powers = [10 * math.log10(w['signal_power_upa2'] / w['noise_power_upa2'])
                      for event in receptions.values() if (w := event['payload']['waveform']) and
                      w['signal_power_upa2'] > 0 and w['noise_power_upa2'] > 0]
            t = [row['commit_ns'] - row['t0_ns'] for row in rec['tasks']]
            update = [row['update_interval_ns'] / 1e9 for row in rec['tasks'] if row['update_interval_ns'] is not None]
            control_csv.append({'class': name, **run_summary[rec['run_id']],
                                'noise_psd_db': definition['experiment']['waveform_noise_psd_db_re_1upa2_per_hz'],
                                'median_snr_db': statistics.median(powers), 'avg_task_period_s': statistics.mean(t) / 1e9,
                                'avg_update_s': statistics.mean(update) if update else None,
                                'tx_occupancy': rec['airtime_ns'] / sum(t),
                                'goodput_bps': rec['delivered_frames'] * 120e9 / sum(t)})
    csv_file(out / '07_技术支撑实验' / 'A03与C_逐次统计.csv', control_csv)
    (workbook_dir / '分组统计.json').write_text(json.dumps(groups, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('batch', type=Path)
    parser.add_argument('out', type=Path)
    params = parser.parse_args()
    build(params.batch, params.out)
