"""Offline source inventory. Do not treat a valid filename/header as a pairing."""
import csv
import hashlib
import json
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'datasets/raw'
DOI = 'https://doi.org/10.21227/3aa6-4k33'
GREEN = 'https://zenodo.org/api/records/21287414/files/green.mat/content'
SIZE = 1094029080
MD5 = '7300ba02d788a551a3b59e164bfe59fb'
PROBES = {'01': ('A-PRBS-LF-16s', 'LFM-225-LF', 'LFM-3000-LF'),
          '14': ('A-PRBS-LF', 'LFM-250-LF', 'LFM-25-LF', 'LFM-3000-LF')}


def digest(path, alg='sha256'):
    with path.open('rb') as fp:
        return hashlib.file_digest(fp, alg).hexdigest()


def table(path, rows):
    with path.open('w', newline='') as stream:
        w = csv.DictWriter(stream, fieldnames=rows[0], lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def inspect(name):
    green = name == 'green.mat'
    path = RAW / name
    row = dict(source_kind='public_estimated_cir' if green else 'public_sea_trial',
               url=GREEN if green else DOI, file=name, license='CC-BY-4.0',
               container='Zenodo 21287414' if green else
               ('RX-LF.zip' if name.startswith('LF_R1_') else 'TX-waveforms.zip'),
               expected_bytes=SIZE if green else '', expected_md5=MD5 if green else '',
               bytes='', sha256='', fs_hz='', channels='', bits='', frames='',
               state='MISSING_LOGIN_REQUIRED' if not green else 'NOT_VERIFIED')
    if not path.exists():
        return row
    row.update(bytes=path.stat().st_size, sha256=digest(path), state='INVALID')
    if green:
        if row['bytes'] != SIZE or digest(path,'md5') != MD5:
            return row
        import h5py
        with h5py.File(path) as f:
            info = {k:float(f['params'][k][()].item()) for k in ('fc','fs_delay','fs_time')}
            info['h_hat_hdf5_shape'] = list(f['h_hat'].shape)
            info['datasets'] = sorted(f.keys())
            if info['fc'] != 6000 or info['fs_delay'] != 9000 or 64 not in f['h_hat'].shape:
                return row
            (ROOT/'reference/green.json').write_text(json.dumps(info, indent=2)+'\n')
            row.update(fs_hz=info['fs_delay'],state='CHECKSUM_AND_HEADER_ONLY')
            report = ROOT/'results/public/green_scan.json'
            if report.exists():
                scan = json.loads(report.read_text())
                if (scan['sha256']==row['sha256'] and scan['stats_code_sha256']==digest(ROOT/'scripts/green_stats.py')
                        and scan['finite_complex_coefficients']==f['h_hat'].size
                        and scan['finite_phase_values']==f['phi_hat'].size):
                    row['state']='NUMERIC_SCAN_OK_UNPAIRED'
    else:
        try:
            with wave.open(str(path)) as w:
                n, c = w.getnframes(), w.getnchannels()
                row.update(fs_hz=w.getframerate(), channels=c, bits=8*w.getsampwidth(), frames=n)
                if not n or c != 1:
                    return row
                w.setpos(n-1)
                if len(w.readframes(1)) != c*w.getsampwidth():
                    return row
                if name.startswith('LF_R1_') and (row['fs_hz'] != 96000 or row['bits'] != 24):
                    return row
                row.update(state='HEADER_OK_UNPAIRED')
        except (wave.Error, EOFError, ValueError):
            pass
    return row


if __name__ == '__main__':
    pairs = [dict(source_kind='public_sea_trial', cycle=k, receiver='R1', tx=x+'.wav',
                  rx='LF_R1_cycle'+k+'.wav', UTC='UNKNOWN', tx_samples='UNKNOWN',
                  rx_samples='UNKNOWN', Green_index='UNKNOWN', confidence='UNPAIRED',
                  basis='SODAC Fig.3 / Table V, schedule only') for k in PROBES for x in PROBES[k]]
    names = sorted({row[s] for row in pairs for s in ('tx','rx')})
    records = [inspect(name) for name in names+['green.mat']]
    table(ROOT/'datasets/manifest.csv',records)
    table(ROOT/'datasets/pairings.csv',pairs)
    for row in records:
        print(row['file'],row['state'])
    if any(r['state']=='INVALID' for r in records):
        raise SystemExit(1)
