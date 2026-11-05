"""Offline prospective pilot-layout test. Not installed and not production evidence."""
import sys,json,os
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
from scipy.linalg import circulant
from uwa_channels import replay

ROOT=Path(os.environ['RECEIVER_CIR_ROOT'])
N=256;M=16;CP=256;FS=4000;Q=2
def fwd(d):return np.fft.ifft(d.reshape(N//M,M),axis=0).reshape(-1)*np.sqrt(N//M)
def inv(x):return np.fft.fft(x.reshape(N//M,M),axis=0).reshape(-1)/np.sqrt(N//M)
def pilot():return np.exp(-1j*np.pi*np.arange(N)**2/N)
def encode(bits):
 d=(bits.reshape(-1,Q)*2.-1).astype(float)
 q=(d[:,0]+1j*d[:,1])/np.sqrt(2) if Q==2 else d[:,0]
 q=np.pad(q,(0,(-len(q))%N),constant_values=(-1-1j)/np.sqrt(2) if Q==2 else -1)
 blocks=[pilot()]
 for i in range(len(q)//N): blocks.extend([fwd(q[i*N:(i+1)*N]),pilot()])
 return np.concatenate([np.r_[b[-CP:],b] for b in blocks])
def decode(rx,nbits):
 ndata=int(np.ceil(nbits/Q/N));stride=N+CP;nb=ndata*2+1
 # CP gives CFO; use latest half, unwrapped across blocks.
 cross=[]
 for b in range(nb):cross.append(np.vdot(rx[b*stride+CP//2:b*stride+CP],rx[b*stride+CP//2+N:b*stride+CP+N]))
 omega=np.unwrap(np.angle(cross))/N
 phase=np.cumsum(np.interp(np.arange(len(rx)),np.arange(nb)*stride+CP*.75+N*.5,omega))
 y=rx*np.exp(-1j*phase)
 def estimate(b):
  # Linear time-varying training fit; all regressors are public pilot samples.
  l=min(CP,192); rows=np.arange(l,stride);t=(rows-CP-(N-1)/2)/N
  P=pilot();X=P[(rows[:,None]-CP-np.arange(l)[None,:])%N]
  XX=np.hstack([X,X*t[:,None]])
  ridge=np.r_[np.full(l,.01),np.full(l,.1)]*len(rows)
  v=np.linalg.solve(XX.conj().T@XX+np.diag(ridge),XX.conj().T@y[b*stride+rows])
  return np.fft.fft(np.pad(v[:l],(0,N-l)))
 Hp=np.array([estimate(b) for b in range(0,nb,2)])
 allout=[]
 for b in range(ndata):
  at=(2*b+1)*stride+CP;Y=np.fft.fft(y[at:at+N]);H=(Hp[b]+Hp[b+1])*.5
  floor=np.mean(abs(H)**2)*.003
  # First-order within-block variation from bracketing *known* pilots only.
  h0=np.fft.ifft(Hp[b]);h1=np.fft.ifft(Hp[b+1]);t=(np.arange(N)-(N-1)/2)/(2*stride)
  A=circulant((h0+h1)*.5)+t[:,None]*circulant(h1-h0)
  z=np.linalg.solve(A.conj().T@A+np.eye(N)*floor,A.conj().T@y[at:at+N]);d=inv(z)
  allout.extend(np.column_stack((d.real>=0,d.imag>=0)).flatten() if Q==2 else (d.real>=0))
 return np.array(allout[:nbits],dtype='u1')
def channel(name):
 root=ROOT/('uwa-'+name+'-element-0')/'1';m=json.loads((root/'manifest.json').read_text());h=np.fromfile(root/'channel.f64le',complex).reshape(m['snapshots'],1,m['delay_taps']);ph=np.fromfile(root/'phase.f64le',float).reshape(-1,1)
 c={'version':np.array([[1.]]),'params':{k:np.array([[m[k]]]) for k in ('fc','fs_time','fs_delay')},'h_hat':{'real':h.real,'imag':h.imag},m['tracking']:ph,'f_resamp':np.array([[m['resample_up']/m['resample_down']]])}
 return c,m
def apply(tx,c,m,offset=0):
 pfs=52000;up=resample_poly(tx,pfs,FS);p=(up*np.exp(2j*np.pi*13000*np.arange(len(up))/pfs)).real
 y=replay(p,pfs,[0],c,start=int(offset*m['fs_delay'])).flatten()
 return resample_poly(2*y*np.exp(-2j*np.pi*13000*np.arange(len(y))/pfs),FS,pfs)
if __name__=='__main__':
 for name in ('blue-1','yellow-1','yellow-4','yellow-6'):
  c,m=channel(name)
  for offset in (0,4,15):
   bits=np.random.default_rng(923).integers(0,2,1504,dtype='u1');tx=encode(bits);y=apply(tx,c,m,offset)
   print(name,offset,'seconds',len(tx)/FS,'errors',int(np.count_nonzero(decode(y,len(bits))!=bits)),flush=True)
