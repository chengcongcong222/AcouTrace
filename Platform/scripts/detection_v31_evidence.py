"""V3.1 schedule, channel-work-point and independent boundary evidence."""
from collections import defaultdict
import math
import statistics

from export_detection_v2 import csv_file, read

NANOSECONDS = 10**9


def percentile5(values):
    return sorted(values)[math.floor(.05*(len(values)-1))]


def build_evidence(batch, tasks, frames, frozen):
    slots, boundary_frames, controls = [], [], []
    formal_by_group = defaultdict(list)
    all_runs = read(batch/'B_run_summary.json') + read(batch/'D_run_summary.json')
    for run in all_runs:
        directory = batch/run['relative_path']
        captured = read(directory/'bearing-evidence'/f"{run['run_id']}.json")
        working_point = frozen['scenes'][run['group']]['definition']['experiment']
        other_frames = read(directory/'target-reception.json')
        formal_by_group[run['group']].extend(other_frames)
        tx_id = {int(tx['started_at_ns']):tx['transmission_id'] for tx in captured['tx_frames']}
        for task in captured['detection_task_schedules']:
            bounds = {r['sender']:r for r in task['bounds']}
            demands = {r['sender']:r for r in task['demands']}
            for slot in task['slots']:
                sender = slot['sender']
                row = bounds[sender]
                demand = demands[sender]
                slots.append(dict(group=run['group'],purpose=run['purpose'],run=run['run_id'],
                    task=int(task['task_id'])+1,start_ns=slot['start_ns'], sender=sender,
                    transmission_id=tx_id[slot['start_ns']], queued=demand['queued'],ready=demand['ready'],
                    airtime_ns=demand['airtime_ns'],first_arrival_ns=row['first_arrival_ns'],
                    excess_delay_ns=row['excess_delay_ns'],propagation_tail_ns=row['tail_ns'],
                    safe_rx_end_ns=slot['start_ns']+demand['airtime_ns']+row['tail_ns'],
                    slot_guard_ns=working_point['adaptive_tdma']['safety_margin_ns'],guard_start_ns=task['guard_start_ns'],
                    guard_end_ns=task['commit_ns'],max_range_m=row['maximum_range_m'],fallback=row['fallback_reason']))
        if run['purpose'] == 'SeparatePerformanceBoundary':
            target = str(working_point['fusion_receiver_node_id'])
            receives = {r['transmission_id']:r for r in captured['rx_decisions'] if r['receiver_node_id']==target}
            transmits = {r['transmission_id']:r for r in captured['tx_frames']}
            independently = {r['transmission_id']:r for r in read(directory/'independent.json')['frame_statistics']}
            for rx in other_frames:
                tid = rx['transmission_id']
                got = receives.get(tid)
                reference = transmits[tid]['payload_hex']
                restored = got['frame_hex'][:-8] if got else None
                frame = independently[tid]
                boundary_frames.append(dict(group=run['group'],run=run['run_id'],transmission_id=tid,
                    tx_hex=reference,rx_hex=restored,compared_bits=frame.get('compared_bits') or 0,
                    errors=frame.get('error_bits') or 0,crc_ok=got['crc_ok'] if got else None,
                    physical_failure=rx['physical_failure'],snr_db=rx['snr_db']))
    for run in read(batch.parent/'preflight/B_run_summary.json'):
        if run['seed']!=2311000004 or run['group'] not in ('T04','C-RANGE','C-LOAD'):
            continue
        directory = batch.parent/'preflight'/run['relative_path']
        for task in read(directory/'independent.json')['tasks']:
            controls.append(dict(group=run['group'],run=run['run_id'],task=int(task['task_id'])+1,
                active_senders=task['active_senders'],local_tail_total_ns=task['local_tail_total_ns'],
                cycle_span_ns=task['cycle_span_ns'],guard_ns=task['guard_ns'],fallback_senders=task['fallback_senders']))
    summaries = []
    for group, rows in formal_by_group.items():
        records = [r for r in all_runs if r['group']==group]
        _tasks = [r for r in tasks if r['group']==group]
        delays = [r['end_to_end_ns']/NANOSECONDS for r in _tasks if r['end_to_end_ns'] is not None]
        spans = [r['cycle_span_ns']/NANOSECONDS for r in _tasks]
        temperatures = [r['snr_db'] for r in rows if r['snr_db'] is not None]
        noise = frozen['scenes'][group]['definition']['experiment']
        totals = {key:sum(r[key] for r in records) for key in ('sent_frames','delivered_frames','error_bits',
                    'compared_bits','compared_frames','target_crc_failures','completed_task_count','failed_task_count',
                    'sync_failures','no_reception','other_physical_failures')}
        summaries.append(dict(group=group,purpose=records[0]['purpose'],power_db=noise['source_level_db'],
            noise_psd_db=noise['waveform_noise_psd_db_re_1upa2_per_hz'],
            snr_min=min(temperatures),snr_p05=percentile5(temperatures),snr_median=statistics.median(temperatures),
            snr_max=max(temperatures),**totals,ber=totals['error_bits']/totals['compared_bits'],
            end_to_end_min_s=min(delays,default=None),end_to_end_mean_s=statistics.fmean(delays) if delays else None,
            end_to_end_max_s=max(delays,default=None),end_to_end_sd_s=statistics.stdev(delays) if len(delays)>1 else None,
            cycle_min_s=min(spans,default=None),cycle_mean_s=statistics.fmean(spans) if spans else None,
            cycle_max_s=max(spans,default=None),cycle_sd_s=statistics.stdev(spans) if len(spans)>1 else None,
            distinct_span_count=len({r['cycle_span_ns'] for r in _tasks}),fallback_senders=sum(r['fallback_senders'] for r in _tasks)))
    examples = [r for r in frames if r['error_bits']]
    examples += [next(r for r in boundary_frames if r['group']==group and r['errors']) for group in ('D01','D02')]
    bits = []
    for row in examples:
        a, b = (''.join(f'{x:08b}' for x in bytes.fromhex(row[key])) for key in ('tx_hex','rx_hex'))
        bits.extend(dict(group=row['group'],run=row['run'],transmission_id=row['transmission_id'],bit=i+1,
            tx=int(x),rx=int(y),xor=int(x!=y)) for i,(x,y) in enumerate(zip(a,b,strict=True)))
    return dict(summaries=summaries,slots=slots,boundary_frames=boundary_frames,controls=controls,
                bit_examples=bits, admission=read(batch/'working_point_admission.json'))


def append_v31(book, sheet, seconds, science, batch, output, raw, tasks, frames, frozen):
    data = build_evidence(batch, tasks, frames, frozen)
    phases = sheet('14_时间分量', ['组别','RunId','轮次','状态','t0 ns','t1 ns','t2 ns','t3 ns','t4 ns','t5 ns',
        '周期提交 ns','保护窗口起点 ns','感知 s','汇聚 s','融合等待 s','计算 s','端到端 s','完整任务周期 s',
        '当前轮提交跨度 s','有效结果间隔 s','末保护 s','输出后保护 s','发送节点','保守回退节点','发送尾部总和 ns'])
    first_task_by_group, prior_output = {}, {}
    for index, row in enumerate(tasks, 1):
        pos = index+1
        g = row['group']
        first_task_by_group.setdefault(g,[pos,pos])[1]=pos
        phases.write_row(index,0,[g,row['run'],int(row['task_id'])+1,row['state'],
            *[row[f't{k}_ns'] for k in range(6)],row['commit_ns'],row['guard_start_ns']])
        formulas = [(12,'F','E','feature_generation_ns'),(13,'G','F','gathering_ns'),(14,'H','G','waiting_ns'),
            (15,'I','H','calculation_ns'),(16,'I','E','end_to_end_ns'),(17,'J','E','start_interval_ns'),
            (18,'K','E','cycle_span_ns'),(20,'K','L','guard_ns'),(21,'K','I','protection_after_output_ns')]
        for col, end, start, name in formulas:
            if row[name] is not None:
                phases.write_formula(index,col,f'=({end}{pos}-{start}{pos})/1E9',seconds,row[name]/NANOSECONDS)
        if row['update_interval_ns'] is not None:
            phases.write_formula(index,19,f'=(I{pos}-I{prior_output[row["run"]]})/1E9',seconds,
                                 row['update_interval_ns']/NANOSECONDS)
        if row['t4_ns'] is not None:
            prior_output[row['run']]=pos
        phases.write_row(index,22,[row['active_senders'],row['fallback_senders'],row['local_tail_total_ns']])
    phases.autofilter(0,0,len(tasks),24)

    bounds = sheet('15_实际调度', ['组别','范围','RunId','轮次','发射 ns','节点','发射编号','积压','新需求',
        '占空 ns','首达上界 ns','超额上界 ns','传播尾部 ns','物理接收安全末界 ns','槽保护 ns','末保护开始 ns',
        '周期提交 ns','包络最远 m','回退原因','复算接收末界 ns'])
    for index, row in enumerate(data['slots'],1):
        pos = index+1
        bounds.write_row(index,0,list(row.values()))
        bounds.write_formula(index,19,f'=E{pos}+J{pos}+M{pos}',None,row['safe_rx_end_ns'])
    bounds.autofilter(0,0,len(data['slots']),19)

    profile = sheet('16_工况与波形证据', ['组别','范围','声源级 dB','噪声 PSD dB','SNR 最低 dB','SNR P05 dB',
        'SNR 中位 dB','SNR 最高 dB','实际发送','可比较帧','比较 bit','错误 bit','BER','CRC 失败','交付','同步失败',
        '成功轮','失败轮','耗时最小 s','耗时平均 s','耗时最大 s','耗时标准差 s',
        '周期最小 s','周期平均 s','周期最大 s','周期标准差 s','周期不同值','回退槽数'])
    for i,r in enumerate(data['summaries'],1):
        p=i+1
        profile.write_row(i,0,[r[k] for k in ('group','purpose','power_db','noise_psd_db','snr_min','snr_p05','snr_median',
            'snr_max','sent_frames','compared_frames','compared_bits','error_bits','ber','target_crc_failures',
            'delivered_frames','sync_failures','completed_task_count','failed_task_count','end_to_end_min_s',
            'end_to_end_mean_s','end_to_end_max_s','end_to_end_sd_s','cycle_min_s','cycle_mean_s','cycle_max_s','cycle_sd_s',
            'distinct_span_count','fallback_senders')])
        profile.write_formula(i,12,f'=L{p}/K{p}',science,r['ber'])
        if r['group'] in first_task_by_group:
            lo,hi = first_task_by_group[r['group']]
            for col,(field,fn,source) in enumerate([
                ('end_to_end_min_s','MIN','Q'), ('end_to_end_mean_s','AVERAGE','Q'),
                ('end_to_end_max_s','MAX','Q'), ('end_to_end_sd_s','STDEV','Q'),
                ('cycle_min_s','MIN','S'), ('cycle_mean_s','AVERAGE','S'),
                ('cycle_max_s','MAX','S'), ('cycle_sd_s','STDEV','S')],18):
                profile.write_formula(i,col,f"={fn}('14_时间分量'!{source}{lo}:{source}{hi})",seconds,r[field])

    boundary = sheet('17_边界帧', ['组别','RunId','发射编号','发射载荷 hex','恢复载荷 hex','比较 bit','错误 bit',
        'CRC','物理判定','信噪比 dB','载荷逐字节验算 bit'])
    boundary_bounds = {}
    for i,r in enumerate(data['boundary_frames'],1):
        p=i+1
        boundary_bounds.setdefault(r['group'],[p,p])[1]=p
        boundary.write_row(i,0,list(r.values()))
        terms = []
        for j in range(15):
            pos=j*2+1
            terms.append(f"INDEX('位计数表'!$B$2:$B$257,_xlfn.BITXOR(HEX2DEC(MID(D{p},{pos},2)),HEX2DEC(MID(E{p},{pos},2)))+1)")
        boundary.write_formula(i,10,f'=IF(F{p}=0,0,SUM({",".join(terms)}))',None,r['errors'])
    tail_index = len(data['boundary_frames'])+3
    boundary.write_row(tail_index,0,['边界组','复算比较 bit','复算错误 bit','复算 BER'])
    for i,(group,(lo,hi)) in enumerate(boundary_bounds.items(),tail_index+1):
        row = next(r for r in data['summaries'] if r['group']==group)
        boundary.write(i,0,group)
        boundary.write_formula(i,1,f'=SUM(F{lo}:F{hi})',None,row['compared_bits'])
        boundary.write_formula(i,2,f'=SUM(K{lo}:K{hi})',None,row['error_bits'])
        boundary.write_formula(i,3,f'=C{i+1}/B{i+1}',science,row['ber'])

    bits = sheet('18_误码逐比特示例',['组别','RunId','发射编号','载荷位序 MSB在前','发送位','恢复位','异或'])
    for i,r in enumerate(data['bit_examples'],1):
        bits.write_row(i,0,list(r.values()))
        bits.write_formula(i,6,f'=ABS(E{i+1}-F{i+1})',None,r['xor'])
    controller = sheet('19_排程对照',['组别','RunId','轮次','活跃发送节点','传播尾部和 ns','实际周期 ns','末保护 ns','回退数'])
    for i,r in enumerate(data['controls'],1):
        controller.write_row(i,0,list(r.values()))
    for name,key in [('逐槽调度与传播预算','slots'), ('边界试验逐帧载荷','boundary_frames'),
                     ('实际误码逐比特比较','bit_examples'), ('排程对照逐轮记录','controls')]:
        csv_file(raw/(name+'.csv'),data[key])
    from json import dumps
    (output/'02_综合性能测试与指标验算'/'V3.1工况与时序摘要.json').write_text(
        dumps({k:data[k] for k in ('summaries','admission')},ensure_ascii=False,indent=2),encoding='utf-8')
