"""Explicit float32 color conversion for normalized sRGB/linear-sRGB only."""
import numpy as np
def to_display(linear):
    x=np.asarray(linear,dtype=np.float32)
    if not np.isfinite(x).all() or np.any((x<0)|(x>1)):raise ValueError('Expected normalized linear sRGB')
    return np.where(x<=.0031308,12.92*x,1.055*np.power(x,1/2.4)-.055).astype(np.float32)
def to_linear(display):
    x=np.asarray(display,dtype=np.float32)
    if not np.isfinite(x).all() or np.any((x<0)|(x>1)):raise ValueError('Expected normalized sRGB')
    return np.where(x<=.04045,x/12.92,np.power((x+.055)/1.055,2.4)).astype(np.float32)
def process_linear_rgba(frame,processor):
    if frame.dtype!=np.float32 or frame.ndim!=3 or frame.shape[-1]!=4 or not np.isfinite(frame).all():raise ValueError('Expected RGBA32F')
    if np.any((frame[:,:,:3]<0)|(frame[:,:,:3]>1)) or np.any(frame[:,:,3]<.999):raise ValueError('Convert HDR/log/nonopaque material explicitly in Resolve')
    x=frame.copy();x[:,:,:3]=to_display(x[:,:,:3])
    y,mask=processor(x)
    if y.shape!=frame.shape or mask.shape!=frame.shape[:2]:raise ValueError('Processor output mismatch')
    changed=np.any(y[:,:,:3]!=x[:,:,:3],axis=2);out=frame.copy()
    out[:,:,:3][changed]=to_linear(y[:,:,:3][changed]);return out,mask
