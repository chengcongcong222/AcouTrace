"""Receiver-only joint CIR/phase candidate. No access to channel or bit truth.

Not claimed as a reproduction of Han et al.; legacy transmitted frame lacks
their protected in-block pilot vector. Gate against controls before promotion.
"""
import numpy as np
from pathlib import Path
from scipy.ndimage import gaussian_filter1d

N=256;CP=128;STRIDE=N+CP
def fwd(d):return np.fft.ifft(d.reshape(16,16),axis=0).reshape(-1)*4
def inv(x):return np.fft.fft(x.reshape(16,16),axis=0).reshape(-1)/4
def decode(rx,nbits):
    nb=int(np.ceil(nbits/512));omega=[]
    for b in range(nb+1):
        omega.append(np.angle(np.vdot(rx[b*STRIDE+80:b*STRIDE+128],rx[b*STRIDE+336:b*STRIDE+384]))/N)
    phase=np.cumsum(np.interp(np.arange(len(rx)),np.arange(nb+1)*STRIDE+232,np.unwrap(np.array(omega)*N)/N))
    y=rx*np.exp(-1j*phase);pilot=np.exp(-1j*np.pi*np.arange(N)**2/N)
    H=np.fft.fft(y[CP:STRIDE])/np.fft.fft(pilot);training=np.fft.ifft(H)
    taps=np.flatnonzero(abs(training[:CP+1])>=.02*max(abs(training)))
    taps=np.sort(taps[np.argsort(-abs(training[taps]))[:80]])
    weak=training.copy();weak[taps]=0;weakH=np.fft.fft(weak)
    floor=np.mean(abs(H)**2)*.001;out=[]
    for b in range(nb):
        at=CP+(b+1)*STRIDE;yb=y[at:at+N];theta=np.zeros(N);prior=np.fft.ifft(H)[taps]
        for it in range(20):
            corrected=yb*np.exp(-1j*theta);Y=np.fft.fft(corrected)
            z=np.fft.ifft(Y*np.conj(H)/(abs(H)**2+floor));d=inv(z)
            q=((d.real>=0)*2.-1+1j*((d.imag>=0)*2.-1))/np.sqrt(2);x=fwd(q)
            X=np.array([np.roll(x,int(l)) for l in taps]).T
            target=corrected-np.fft.ifft(np.fft.fft(x)*weakH)
            ridge=.02*N
            h=np.linalg.solve(X.conj().T@X+np.eye(len(taps))*ridge,X.conj().T@target+ridge*prior)
            impulse=weak.copy();impulse[taps]=h;H=np.fft.fft(impulse)
            predicted=np.fft.ifft(np.fft.fft(x)*H)
            cross=yb*np.conj(predicted)
            # Local phase estimate from received data and receiver decisions;
            # smoothing scale is frozen, not selected using BER/CRC.
            smooth=gaussian_filter1d(cross.real,12,mode='nearest')+1j*gaussian_filter1d(cross.imag,12,mode='nearest')
            estimated=np.unwrap(np.angle(smooth))
            theta=.5*theta+.5*estimated
        z=np.fft.ifft(np.fft.fft(yb*np.exp(-1j*theta))*np.conj(H)/(abs(H)**2+floor));d=inv(z)
        out.extend(np.column_stack((d.real>=0,d.imag>=0)).flatten())
    return np.array(out[:nbits],dtype='u1')

if __name__=='__main__':
    for name in ('blue','yellow1','yellow4','yellow6'):
        p=Path('/tmp/osdm-probe-'+name);rx=np.fromfile(p/'rx.c128',complex);truth=np.fromfile(p/'bits.u8','u1')
        predicted=decode(rx,len(truth))
        print(name,int(np.count_nonzero(predicted!=truth)),len(truth),flush=True)
