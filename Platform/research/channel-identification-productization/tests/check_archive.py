"""Read-only independent recomputation from the two archived standard ZIPs and RC records.
No backend or service imports. With --capture collect only the RC's small immutable artifacts.
"""
from pathlib import Path
import csv,gzip,hashlib,json,os,shutil,sys,zipfile
import numpy as np
from scipy.signal import resample_poly

here=Path(__file__).resolve().parents[1]
d=Path(os.environ['SHOTS'])
demo=here.parents[1]/'backend/src/ns3_factory_backend/identification/demos'
def sha(x): return hashlib.sha256(x).hexdigest()
def read(p): return json.loads(p.read_bytes())
def db(ref,v): return 20*np.log10(np.linalg.norm(v-ref)/np.linalg.norm(ref))
def dump(name,rows):
    with (d/name).open('w',newline='') as fp:
        writer=csv.DictWriter(fp,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
if '--capture' in sys.argv:
    root=Path(os.environ['G6_HOME'])
    assert (root/'.channel-rc').is_file()
    dbdir=root/'workspace/identification'
    for glob in ['assets/*/*/*','tasks/*.json','results/*/quality.json','datasets/*/record.json']:
        for path in dbdir.glob(glob):
            target=d/'products'/path.relative_to(dbdir)
            target.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(path,target)
rows=[]
for tag in ['bellhop','green']:
    path=demo/(tag+'.channel.zip')
    with zipfile.ZipFile(path) as z:
        m=json.loads(z.read('manifest.json'))
        def get(signal):
            b=z.read(signal['file']['path'])
            assert sha(b)==signal['file']['sha256'] and signal['encoding']=='c128le'
            return np.frombuffer(b,dtype='<c16')
        ref=get(m['reference_cir'])
        source=next(f for f in (d/'products/assets').glob('*/1/manifest.json') if read(f)['response']['center_frequency_hz']==m['training']['tx']['center_frequency_hz'])
        model=read(source)
        jid=model['job_id']
        task=read(d/'products/tasks'/(jid+'.json'))
        qpath=d/'products/results'/jid/'quality.json'
        assert sha(qpath.read_bytes())==task['result']['quality_sha256']==model['provenance']['quality_report_sha256']
        q=read(qpath)
        assert sha(source.with_name('approval.json').read_bytes())==model['approval']['report_sha256']
        h=source.with_name('taps.c128le').read_bytes()
        assert sha(h)==q['hashes']['taps']==model['response']['taps']['sha256']
        h=np.frombuffer(h,dtype='<c16')
        fs=q['method']['grid']
        assert len(ref)==len(h)
        # Direct DFT at the archived in-band frequencies, in bounded blocks.
        freq=q['fc']+np.fft.fftfreq(q['fft'],d=1/fs)
        valid=freq[(freq>=q['band'][0])&(freq<=q['band'][1])]
        def spectra():
            for i in range(0,len(valid),128):
                phase=-2j*np.pi*np.outer((valid[i:i+128]-q['fc'])/fs,np.arange(len(h)))
                yield np.exp(phase)@np.stack((ref,h),axis=1)
        a,b=np.concatenate(list(spectra())).T
        band=db(a,b)
        assert abs(band-q['reference']['band_db'])<1e-7
        for i,v in enumerate(m['validation_pairs']):
            x,y=[get(v['pair'][role]) for role in ('tx','rx')]
            assert v['pair']['tx']['file']['sha256']!=m['training']['tx']['file']['sha256']
            yhat=np.convolve(x,h)
            actual=db(y,yhat)
            assert abs(actual-q['validation'][i]['prediction_db'])<1e-7
            def real(z):
                u=resample_poly(np.append(z,0j),4,1)
                return (u*np.exp(2j*np.pi*q['fc']*np.arange(len(u))/36000)).real
            rows.append(dict(source=tag,job=jid,pair=v['pair']['pair_id'],delay_hz=fs,taps=len(h),bins=len(a),band_db=band,iq_prediction_db=actual,passband_36k_db=db(real(y),real(yhat)) if tag=='green' else '',last_tap_energy=abs(h[-1])**2,zip_sha256=sha(path.read_bytes()),tap_sha256=sha(h.tobytes())))
dump('independent.csv',rows)
checks=[]
for p in sorted((d/'raw').glob('*.json.gz')):
    bundle=json.loads(gzip.decompress(p.read_bytes()))
    b=bundle['definition'].get('identified_channel')
    if not b:continue
    ref=b['binding']['asset']
    folder=d/'products/assets'/ref['id']/str(ref['version'])
    assert b['manifest_utf8'].encode()==(folder/'manifest.json').read_bytes()
    assert np.asarray(b['iq'],dtype='<f8').tobytes()==(folder/'taps.c128le').read_bytes()
    tx={e['trace']['payload']['transmission_id']:int(e['trace']['occurred_at_ns']) for e in bundle['history']['events'] if e['trace']['kind']=='Transmission'}
    delivered=[e['trace'] for e in bundle['history']['events'] if e['trace']['kind']=='Reception']
    limits=sorted(tx.values())[1:]+[int(bundle['definition']['experiment']['planning_cycle_duration_ns'])*4]
    margins=[dict(zip(sorted(tx.values()),limits))[tx[t['payload']['transmission_id']]]-int(t['occurred_at_ns']) for t in delivered]
    assert min(margins)>=0
    checks.append(dict(run=p.name.split('.')[0],slot_ns=b['slot_budget_ns'],receptions=len(delivered),min_gap_to_next_tx_or_stop_ns=min(margins),purpose=(b['ack'] or {}).get('purpose',''),asset=ref['id'],version=ref['version']))
dump('timing.csv',checks)
print('Independent frequency/linear convolution checks',[(r['source'],r['pair'],r['iq_prediction_db']) for r in rows])
print('All v8 decisions clear next TX or final stop',sum(c['receptions'] for c in checks),min(c['min_gap_to_next_tx_or_stop_ns'] for c in checks))
