"""Median fusion for 3 or more already aligned captures of ONE frame, .npy float arrays."""
import argparse, pathlib, numpy as np

def main():
 p=argparse.ArgumentParser(); p.add_argument('output'); p.add_argument('captures',nargs='+'); a=p.parse_args()
 out=pathlib.Path(a.output)
 if out.suffix!='.npy' or out.exists() or len(a.captures)<3 or len(a.captures)%2!=1: p.error('New .npy output and odd number of >=3 aligned captures required')
 x=[np.load(f,allow_pickle=False) for f in a.captures]
 if any(v.shape!=x[0].shape or v.dtype!=np.float32 or not np.isfinite(v).all() for v in x): p.error('All inputs must be finite, matching float32 frames')
 if x[0].ndim!=3 or x[0].shape[-1]!=4: p.error('Expected RGBA arrays')
 y=np.median(np.stack(x),axis=0).astype(np.float32); y[:,:,3]=x[0][:,:,3]; np.save(out,y,allow_pickle=False)
if __name__=='__main__': main()
