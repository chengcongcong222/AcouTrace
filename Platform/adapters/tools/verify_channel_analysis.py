"""Independent official unpack/replay comparison; scientific test env only.

Usage: PYTHONPATH=<pinned uwa>/src python verify_channel_analysis.py
       <adapter> <installed recorded-channels root> <evidence.json>
No services, installed resources, transmitter or receiver are changed.
"""
import hashlib
from itertools import product
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from uwa_channels import unpack, replay


def check(adapter, root):
    m = json.loads((root/"manifest.json").read_text())
    for name, info in m["files"].items():
        with (root/name).open("rb") as f:
            assert hashlib.file_digest(f,"sha256").hexdigest() == info["sha256"]
    h = np.fromfile(root/"channel.f64le",dtype="<c16").reshape(m["snapshots"],1,m["delay_taps"])
    channel = {"version":np.array([[1.0]]),"h_hat":{"real":h.real,"imag":h.imag},
        "params":{k:np.array([[m[k]]]) for k in ("fc","fs_delay","fs_time")}}
    if m["tracking"] != "None": channel[m["tracking"]] = np.fromfile(root/"phase.f64le",dtype="<f8").reshape(-1,1)
    if m["resample_up"] != m["resample_down"]:
        channel["f_resamp"] = np.array([[m["resample_up"]/m["resample_down"]]])
    # Reference allocates complete data at native time sampling, not dense fs_delay.
    expected = unpack(m["fs_time"],[0],channel)[:,0,:]
    records=[]
    for start,probe in product((0.,4.),("Chirp","Tone")):
        request={"start_time_s":start,"duration_s":5.,"probe":probe}
        r=subprocess.run([str(adapter),str(root)],input=json.dumps(request),capture_output=True,text=True,check=True)
        result=json.loads(r.stdout)
        indices=np.rint(np.array(result["time_s"])*m["fs_time"]).astype(int)
        powers=abs(expected[:,indices].T)**2
        bins=len(result["delay_ms"]); width=powers.shape[1]
        binned=np.array([[max(row[b*width//bins:(b+1)*width//bins]) for b in range(bins)] for row in powers])
        peak=binned.max()
        db=lambda p:np.maximum(-60,10*np.log10(np.maximum(p,np.finfo(float).tiny)/peak))
        map_error=float(np.max(abs(db(binned)-np.array(result["power_db"]))))
        pdp=powers.mean(axis=0); delays=np.arange(width)/m["fs_delay"]
        mean=(pdp*delays).sum()/pdp.sum()
        rms=np.sqrt((pdp*(delays-mean)**2).sum()/pdp.sum())*1000
        rms_error=abs(rms-result["rms_delay_spread_ms"])
        assert map_error<1e-6 and rms_error<1e-6,(map_error,rms_error)
        p=result["probe"]; fs=p["sample_rate_hz"]; seconds=.2; band=p["nominal_sweep_bandwidth_hz"]
        signal=np.zeros(int(np.ceil((seconds+.1)*fs))); i=np.arange(int(seconds*fs)); t=i/fs
        signal[int(.05*fs)+i]=np.sin(np.pi*t/seconds)**2*np.cos(2*np.pi*(m["fc"]-band/2+band*t/(2*seconds))*t)
        output=replay(signal,fs,[0],channel,start=int(np.floor(start*m["fs_delay"]))).ravel()
        n=len(p["output_envelope"])
        envelope=np.array([np.sqrt(np.mean(output[b*len(output)//n:(b+1)*len(output)//n]**2)) for b in range(n)])
        error=np.linalg.norm(envelope-np.array(p["output_envelope"])[:,1])/np.linalg.norm(envelope)
        assert error<1e-6,error
        records.append({"start_s":start,"probe":probe,"heatmap_max_error_db":map_error,"rms_error_ms":rms_error,"probe_envelope_relative_l2":error})
    return {"asset_id":m["asset_id"],"reference":"dbf373ca7cd07ac4eb1b24a191d76bea18f73560","fitted_alignment":False,"cases":records}


if __name__ == "__main__":
    adapter,root,out=map(Path,sys.argv[1:])
    result=[check(adapter,p.parent) for p in sorted(root.glob("*/1/manifest.json"))]
    out.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
