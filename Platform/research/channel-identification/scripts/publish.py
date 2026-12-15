"""Local study catalog. Native ExternalCir v1 plus a separate provenance / gate record."""
import io
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from inventory import ROOT, digest, table
from known import C, OUT, FC, F, L, nmse

CAT = ROOT/'assets'
KINDS = ('reference','estimate')
WINDOW = 60_000_000_000


def write(path,value):
    path.write_text(json.dumps(value,indent=2,allow_nan=False,sort_keys=True)+'\n')


def expected(kind):
    if kind not in KINDS:
        raise ValueError('unregistered type')
    run=json.loads((OUT/'run.json').read_text())
    h=np.genfromtxt(OUT/'cir.csv',delimiter=',',names=True)
    taps=h[kind+'_i']+1j*h[kind+'_q']
    if len(taps)!=L or not np.all(np.isfinite(taps)) or abs(taps[0])==0:
        raise ValueError('Invalid taps or ambiguous onset')
    if (run['source']!='simulation_bellhop_static' or run['first_arrival_ns']<=0
        or run['config_sha256']!=digest(ROOT/'configs/known.json')
        or run['solver_sha256']!=digest(ROOT/'scripts/known.py')
        or run['channel_file_sha256']!=digest(OUT/'25000.arr.gz')):
        raise ValueError('unverified training inputs')
    last=int(np.flatnonzero(abs(taps)>0)[-1])
    spec=dict(format_version=1,data_file='taps.c128le',scalar_encoding='float64',
              byte_order='little',complex_layout='iq_interleaved',tensor_layout='snapshot_receiver_delay',
              delay_bin_count=L,receiver_count=1,snapshot_count=1,delay_sample_rate_hz=F,
              snapshot_rate_hz=1,center_frequency_hz=FC,bandwidth_hz=C['occupied_hz'],
              center_frequency_tolerance_hz=0,cir_origin_delay_ns=run['first_arrival_ns'],
              snapshot_origin_ns=0,minimum_tap_magnitude=0,sender_node_id=1,
              receiver_bindings=[dict(node_id=0,receiver_index=0)])
    meta=dict(asset_id='ci-5m-60m-'+kind,version=1,source_kind=run['source'],
              reference_plane='propagation',gain_mode='absolute_simulated_pressure_ratio',
              representation='complex_baseband',phase='relative_to_first_arrival',
              gain_normalization='none',equipment_response='none',receiver_noise='separate_once_after_channel',
              fs_time_hz=None,static=True,original_delay_grid_hz=F,target_delay_grid_hz=F,
              frequency_interval_hz=[23000,27000],first_arrival_basis='known BELLHOP model trigger',
              active_tail_ns=last*10**9//F,geometry_m=dict(tx=[60,0,-2],rx=[0,0,-2]),
              validity_ns=[0,WINDOW],training=(C['example'] if kind=='estimate' else None),
              training_rx_interval=(run['train_rx_slice'] if kind=='estimate' else None),
              solver='augmented_qr_v1' if kind=='estimate' else 'platform_path_grid_v1',
              source_sha256={name:digest(OUT/name) for name in
                ('25000.arr.gz','cir.csv','train.csv','metrics.csv','run.json')},
              quality_report='results/known/metrics.csv',exclusive_scope='simulation_study')
    return spec,meta,taps


def check(directory,kind):
    spec,meta,taps=expected(kind)
    desc=directory/'external.json'
    binary=directory/'taps.c128le'
    provenance=directory/'provenance.json'
    if any(p.is_symlink() for p in (directory,desc,binary,provenance)):
        raise ValueError('Linked asset not allowed')
    if json.loads(desc.read_text())!=spec or binary.read_bytes()!=taps.astype('<c16').tobytes():
        raise ValueError('Native asset, binding or samples changed')
    meta.update(descriptor_sha256=digest(desc),samples_sha256=digest(binary))
    if json.loads(provenance.read_text())!=meta:
        raise ValueError('Reference plane, geometry or provenance changed')
    output=subprocess.check_output([ROOT/'.local/build/check_fir',desc],text=True)
    times,coeffs=output.split('\n',1)
    origin,tail=map(int,times.split())
    vals=np.loadtxt(io.StringIO(coeffs),ndmin=2)
    native=vals[:,0]+1j*vals[:,1]
    if tail*F>(L-1)*10**9 or len(native)>L+1:
        raise ValueError(f'Unbounded native support {len(native)} {tail} {native[-1]}')
    # A fractional-sample conversion via double seconds can spill one rounding
    # residual into the next bin. Score the entire output including this bin.
    n=max(len(native),L)
    y=np.pad(native,(0,n-len(native)))
    taps=np.pad(taps,(0,n-L))
    error=np.linalg.norm(y-taps)/np.linalg.norm(taps)
    # Refine the delay lattice by two. Coefficients are delayed impulses, not ADC samples.
    up=np.zeros(2*n,complex)
    up[::2]=y
    f=np.linspace(-2000,2000,1001)
    response=lambda h,fs: np.exp(-2j*np.pi*np.outer(f,np.arange(len(h))/fs))@h
    same=nmse(response(taps,F),response(up,2*F))
    if (origin!=spec['cir_origin_delay_ns'] or tail!=meta['active_tail_ns']
        or error>1e-10 or same > -180 or np.argmax(abs(up))!=2*np.argmax(abs(taps))):
        raise ValueError('Propagation alignment failed')
    return dict(asset=meta['asset_id'],version=1,sha256=digest(provenance),fc_hz=FC,
                bandwidth_hz=spec['bandwidth_hz'],first_ns=origin,tail_ns=tail,
                native_bins=len(native),spill_abs=float(np.linalg.norm(y[L:])),
                relative_l2=float(error),grid_nmse_db=same,reverse='REJECT',other_rx='REJECT',
                at_6000_hz='REJECT',over_band='REJECT',native='PASS')


def publish(kind,root=CAT):
    spec,meta,taps=expected(kind)
    final=root/meta['asset_id']/'1'
    if final.exists():
        return check(final,kind)
    final.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=final.parent) as tmp:
        d=Path(tmp)/'pending'
        d.mkdir()
        write(d/'external.json',spec)
        taps.astype('<c16').tofile(d/'taps.c128le')
        meta.update(descriptor_sha256=digest(d/'external.json'),samples_sha256=digest(d/'taps.c128le'))
        write(d/'provenance.json',meta)
        row=check(d,kind)
        d.rename(final)
    return row


if __name__=='__main__':
    rows=[publish(k) for k in KINDS]
    table(ROOT/'results/publication/native.csv',rows)
    print(json.dumps(rows,indent=2))
