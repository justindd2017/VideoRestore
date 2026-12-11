"""Film candidate masks, conservative exposure correction and recorded-pixel recovery."""
import numpy as np,cv2
from temporal import gray,cuts,recover,validate
def scratch_candidates(frame,threshold=.12,min_length=24):
    g=gray(frame);h,w=g.shape
    if not 3<=min_length<=h or w<5:raise ValueError('Invalid scratch length/frame')
    smooth=cv2.medianBlur(g,5)
    delta=g-smooth
    kernel=np.ones((min_length,1),np.uint8)
    bright=cv2.morphologyEx((delta>threshold).astype(np.uint8),cv2.MORPH_OPEN,kernel)
    dark=cv2.morphologyEx((delta<-threshold).astype(np.uint8),cv2.MORPH_OPEN,kernel)
    return (bright|dark).astype(bool)
def dust_candidates(frame,threshold=.17,max_area=8,kernel=3):
    g=gray(frame);d=np.abs(g-cv2.medianBlur(g,kernel))
    n,l,stats,_=cv2.connectedComponentsWithStats((d>threshold).astype(np.uint8),8)
    ids=np.flatnonzero((stats[:,cv2.CC_STAT_AREA]<=max_area)&(np.arange(n)>0))
    return np.isin(l,ids)
def film_masks(frames,scratches=True,dust=True):
    validate(frames);out=np.zeros(frames.shape[:3],bool)
    for i,f in enumerate(frames):
        if scratches:out[i]|=scratch_candidates(f,min_length=min(24,f.shape[0]))
        if dust:out[i]|=dust_candidates(f)
    return out
def repair_reviewed(frames,approved_masks,radius=3):
    return recover(frames,approved_masks,radius)
def deflicker(frames,radius=3,max_gain=.12,scene_threshold=.22):
    validate(frames)
    if not 1<=radius<=20 or not 0<=max_gain<=.3:raise ValueError('Invalid limits')
    y=frames.copy();levels=np.array([np.median(gray(f)) for f in frames]);gains=np.ones(len(frames))
    b=cuts(frames,scene_threshold)
    for lo,hi in zip(b,b[1:]):
        for i in range(lo,hi):
            level=levels[i];target=np.median(levels[max(lo,i-radius):min(hi,i+radius+1)])
            if level<.03:continue
            gain=np.clip(target/level,1-max_gain,1+max_gain);gains[i]=gain
            rgb=y[i,:,:,:3];valid=np.all((rgb>=0)&(rgb<=1),axis=2)&(y[i,:,:,3]>=.999)
            rgb[valid]=np.clip(rgb[valid]*gain,0,1)
    return y,gains
