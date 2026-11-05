"""Independent SC-QPSK, fractionally spaced RLS-DFE reference (offline only).

Public deterministic training, matched RRC, decision-directed equalization.
Decoder accepts received samples and payload length, never CIR or sent data.
This is a candidate to falsify, NOT a validated production modem.
"""
import json
import math
import os
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly, fftconvolve
from pilot_prototype import channel
from uwa_channels import replay

RATE=int(os.environ.get('SC_RATE','1000'))
SPS=2
FS=RATE*SPS
TRAIN=1024
DATA=256
PILOT=256

def training(n):
    rng=np.random.default_rng(20261021)
    a=rng.integers(0,2,(n,2))*2.-1
    return (a[:,0]+1j*a[:,1])/np.sqrt(2)

def rrc():
    t=np.arange(-10*SPS,10*SPS+1)/SPS
    beta=.25
    h=np.empty_like(t)
    for i,x in enumerate(t):
        if abs(x)<1e-10: h[i]=1+beta*(4/np.pi-1)
        elif abs(abs(x)-1/(4*beta))<1e-10:
            h[i]=beta/np.sqrt(2)*((1+2/np.pi)*np.sin(np.pi/(4*beta))+(1-2/np.pi)*np.cos(np.pi/(4*beta)))
        else: h[i]=(np.sin(np.pi*x*(1-beta))+4*beta*x*np.cos(np.pi*x*(1+beta)))/(np.pi*x*(1-(4*beta*x)**2))
    return h/np.linalg.norm(h)

def layout(nsymbols):
    known=list(training(TRAIN)); positions=[]
    for i in range(0,nsymbols,DATA):
        count=min(DATA,nsymbols-i)
        positions.extend(range(len(known),len(known)+count));known.extend([np.nan+0j]*count)
        known.extend(training(PILOT))
    return np.array(known),np.array(positions)

def encode(bits):
    bits=np.pad(bits,(0,len(bits)%2)).reshape(-1,2)
    symbols=((bits[:,0]*2.-1)+1j*(bits[:,1]*2.-1))/np.sqrt(2)
    known,pos=layout(len(symbols));known[pos]=symbols
    impulses=np.zeros(len(known)*SPS,complex);impulses[::SPS]=known
    return fftconvolve(impulses,rrc())

def apply(tx,c,m,offset):
    pfs=int(math.ceil(4*m['fc']))
    up=resample_poly(tx,pfs,FS)
    p=(up*np.exp(2j*np.pi*m['fc']*np.arange(len(up))/pfs)).real
    y=replay(p,pfs,[0],c,start=int(offset*m['fs_delay'])).flatten()
    return resample_poly(2*y*np.exp(-2j*np.pi*m['fc']*np.arange(len(y))/pfs),FS,pfs)

def decode(rx,nbits,ff=96,fb=64,forget=.99):
    # Synchronize using only a public training waveform. Full sample envelope
    # is available after receive completion; no source/channel oracle alignment.
    y=fftconvolve(rx,rrc())
    tr=training(TRAIN)
    corr=np.array([abs(np.vdot(tr[:256],y[o:o+512:2])) for o in range(200)])
    origin=int(np.argmax(corr))
    known,pos=layout((nbits+1)//2)
    dim=ff+fb;P=np.eye(dim,dtype=complex)*100
    w=np.zeros(dim,complex);past=np.zeros(fb,complex);decisions=[];mse=[];phase=0.;frequency=0.
    lead=ff//4
    for k in range(len(known)):
        center=origin+k*SPS+lead
        indices=center-np.arange(ff)
        x=np.r_[y[np.clip(indices,0,len(y)-1)]*(indices>=0)*np.exp(-1j*phase),past]
        z=np.vdot(w,x)
        target=known[k] if np.isfinite(known[k]) else ((1 if z.real>=0 else -1)+1j*(1 if z.imag>=0 else -1))/np.sqrt(2)
        error=target-z
        forward=np.vdot(w[:ff],x[:ff])
        phase_error=-np.imag(error*np.conj(forward))/(.1+abs(forward)**2)
        frequency+=.001*phase_error
        phase+=frequency+.08*phase_error
        u=P@x;gain=u/(forget+np.vdot(x,u).real)
        w+=gain*np.conj(error)
        P=(P-np.outer(gain,np.conj(u)))/forget
        past=np.r_[target,past[:-1]]
        if not np.isfinite(known[k]): decisions.extend([z.real>=0,z.imag>=0])
        else:mse.append(float(abs(error)**2))
    return np.array(decisions[:nbits],dtype='u1'),{'sync_sample':origin,'last_training_mse':float(np.mean(mse[-128:]))}

if __name__=='__main__':
    names=os.environ.get('SC_CHANNELS','blue-1,yellow-1,yellow-4,yellow-6').split(',')
    for name in names:
        c,m=channel(name)
        for start in (0,4,15):
            bits=np.random.default_rng(923).integers(0,2,1504,dtype='u1')
            tx=encode(bits);rx=apply(tx,c,m,start)
            out,details=decode(rx,len(bits))
            print(json.dumps({'modem':'sc-qpsk-rls-dfe-reference','channel':name,'start_s':start,'errors':int(np.count_nonzero(out!=bits)), 'bits':len(bits),'airtime_s':len(tx)/FS,**details}),flush=True)
