"""G1. Read the physical Zenodo release, without matching its trial indices to SODAC."""
import csv
import importlib.util
import json
import tempfile
from pathlib import Path

import h5py
import numpy as np
from inventory import ROOT, RAW, MD5, SIZE, digest, table

OUT = ROOT/'results/public'
MAT = RAW/'green.mat'


def require(condition, why):
    if not condition:
        raise ValueError(why)


def statistics(pdp, rate):
    """PDP is already averaged in time. All delays are relative to the stored grid."""
    require(pdp.ndim == 1 and np.all(np.isfinite(pdp)) and (pdp >= 0).all()
            and pdp.sum() > 0 and rate > 0, 'Invalid power profile')
    w = pdp/pdp.sum()
    delay = np.arange(w.size)*1000./rate
    centroid = w@delay
    quantiles = np.searchsorted(np.cumsum(w), [.05, .95])
    peak = int(w.argmax())
    return dict(peak_bin_zero_based=peak, peak_ms_grid=delay[peak],
                peak_energy_fraction=w[peak], mean_delay_ms_grid=centroid,
                rms_spread_ms=np.sqrt(w@np.square(delay-centroid)),
                p05_ms_grid=delay[quantiles[0]], p95_ms_grid=delay[quantiles[1]],
                central_90_width_ms=delay[quantiles[1]]-delay[quantiles[0]])


def inspect_green(inp):
    h = inp['h_hat']
    phase = inp['phi_hat']
    fc, fd, ft = (float(inp['params'][key][()].item()) for key in ('fc','fs_delay','fs_time'))
    require((fc,fd,ft)==(6000.,9000.,4.5), 'Unverified frequencies')
    require(len(h.shape)==3 and h.shape[1]==64 and h.shape[2]==3600 and
            h.dtype.names==('real','imag') and phase.ndim==2 and phase.shape[1]==64,
            'Check MATLAB and HDF5 orientation against Green documentation')
    # Read bounded slices. Never allocate the full delay × record × time cube.
    sum_p = np.zeros(h.shape[1:], dtype=np.float64)
    # HDF5 chunks are 58 x 64 x 1. Slice along delay to decompress each chunk only once.
    for begin in range(0,h.shape[2],64):
        block = h[:,:,begin:begin+64]
        power = np.square(block['real'])+np.square(block['imag'])
        require(np.isfinite(power).all(),f'Nonfinite channel block at delay {begin}')
        sum_p[:,begin:begin+64] = power.sum(axis=0)
    for begin in range(0,phase.shape[0],16384):
        require(np.isfinite(phase[begin:begin+16384,:]).all(), f'Invalid phase block at {begin}')
    mean = sum_p/h.shape[0]
    rows = [dict(source='public_estimated_cir',green_index_zero_based=i,
                 sodac_cycle='UNKNOWN',rx_interval='UNKNOWN', pairing='UNPAIRED',
                 **statistics(row,fd)) for i,row in enumerate(mean)]
    info = dict(shape_h_hat_hdf5=list(h.shape),shape_phi_hat_hdf5=list(phase.shape),
                order=['snapshot','repeated_transmission','delay'],time_diversity=64,
                hydrophone_count=1,carrier_hz=fc,delay_rate_hz=fd,snapshot_rate_hz=ft,
                elapsed_snapshot_s=(h.shape[0]-1)/ft,finite_complex_coefficients=h.size,
                finite_phase_values=phase.size,window_start_to_physical_transmission_s='UNKNOWN',
                delay_reference='stored bin 0 only',confirmed_sodac_pairs=0)
    info['file_version'] = int(inp['version'][()].item())
    info['meta_keys'] = sorted(inp['meta'].keys())
    info['meta'] = {}
    for name,field in inp['meta'].items():
        if name in ('codename','description'):
            value = ''.join(chr(x) for x in field[()].ravel())
        else:
            value = field[()].item()
            if not np.isfinite(value):
                value = 'NONFINITE'
        info['meta'][name] = value
    return info, rows


def adapter_check(source_hash):
    """Round-trip exactly one trial through the platform's importer in a disposable catalog."""
    path = ROOT.parents[1]/'adapters/tools/import_recorded_channel.py'
    spec = importlib.util.spec_from_file_location('native_import',path)
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    with tempfile.TemporaryDirectory() as folder:
        directory = Path(folder)
        m = adapter.import_channel(MAT,directory,'green-check','Green temporal trial 0',
           0,'IndependentTrial',4500.,'Z. Li et al., https://doi.org/10.5281/zenodo.21287414',
           'CC-BY-4.0',source_hash)
        d = directory/'green-check/1'
        with h5py.File(MAT) as src:
            h = src['h_hat'][:,0,:]
            phase = src['phi_hat'][:,0]
        channels = np.memmap(d/'channel.f64le',mode='r',dtype='<f8',shape=(*h.shape,2))
        track = np.memmap(d/'phase.f64le',mode='r',dtype='<f8',shape=phase.shape)
        require(np.array_equal(h['real'],channels[:,:,0]) and np.array_equal(h['imag'],channels[:,:,1])
                and np.array_equal(phase,track),'Adapter changed samples')
        del channels,track
        require(m['fc']==6000 and m['axis_kind']=='IndependentTrial' and
                m['gain_reference']=='Normalized','Invalid trial semantics')
        return dict(adapter_sha256=digest(path),sample_values_preserved=True,
                    storage='temporary, discarded after round-trip',manifest=m)


def main():
    if not MAT.exists():
        raise SystemExit('Missing Green. No file fetched or result written.')
    with (ROOT/'datasets/manifest.csv').open() as f:
        row = next(r for r in csv.DictReader(f) if r['file']=='green.mat')
    require(MAT.stat().st_size==SIZE and digest(MAT,'md5')==MD5 and
            digest(MAT)==row['sha256'],'Verify the official Green release with inventory.py first')
    with h5py.File(MAT) as inp:
        header, rows = inspect_green(inp)
    header['sha256'] = row['sha256']
    header['stats_code_sha256'] = digest(Path(__file__))
    table(OUT/'green.csv',rows)
    (OUT/'green_scan.json').write_text(json.dumps(header,indent=2,allow_nan=False)+'\n')
    print(header)
    report = adapter_check(row['sha256'])
    (OUT/'green_roundtrip.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print('Verified temporary catalog, index 0')


if __name__ == '__main__':
    main()
