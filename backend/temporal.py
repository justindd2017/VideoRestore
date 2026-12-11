"""Offline temporal repair on same-size progressive float32 frames."""
import numpy as np, cv2
def gray(a): return cv2.cvtColor(np.clip(a[:,:,:3],0,1).astype(np.float32),cv2.COLOR_RGB2GRAY)
def validate(frames):
    if frames.ndim!=4 or frames.shape[-1]!=4 or frames.dtype!=np.float32 or not len(frames) or not np.isfinite(frames).all(): raise ValueError('Expected finite T,H,W,4 float32')
def cuts(frames,threshold=.22):
    validate(frames)
    small=lambda a:cv2.resize(gray(a),(32,32),interpolation=cv2.INTER_AREA)
    result=[0]
    for i in range(1,len(frames)):
        if np.mean(np.abs(small(frames[i])-small(frames[i-1])))>threshold: result.append(i)
    return result+[len(frames)]
def align(reference,neighbor,max_shift=16):
    # Global translation; confidence gate; no claim of optical-flow tracking.
    a,b=gray(reference),gray(neighbor)
    h,w=a.shape
    if min(h,w)<8: raise ValueError('Frame too small')
    if np.std(a)<.005 or np.std(b)<.005:
        if np.mean(np.abs(a-b))<.08: return neighbor.copy(),np.ones((h,w),bool)
        return neighbor.copy(),np.zeros((h,w),bool)
    win=cv2.createHanningWindow((w,h),cv2.CV_32F)
    (dx,dy),score=cv2.phaseCorrelate(a,b,win)
    if not np.isfinite([dx,dy,score]).all() or score<.12 or max(abs(dx),abs(dy))>max_shift: return neighbor.copy(),np.zeros((h,w),bool)
    m=np.float32([[1,0,-dx],[0,1,-dy]])
    x=cv2.warpAffine(neighbor,m,(w,h),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT)
    valid=cv2.warpAffine(np.ones((h,w),np.uint8),m,(w,h),flags=cv2.INTER_NEAREST)==1
    return x,valid
def recover(frames,masks,radius=2,scene_threshold=.22,tolerance=.08):
    validate(frames)
    if masks.shape!=frames.shape[:3] or masks.dtype!=np.bool_ or not 1<=radius<=10: raise ValueError('Expected boolean defect masks and radius 1..10')
    out=frames.copy(); repaired=np.zeros(masks.shape,bool); bounds=cuts(frames,scene_threshold)
    for lo,hi in zip(bounds,bounds[1:]):
        for i in range(lo,hi):
            if not masks[i].any(): continue
            vals=[]
            # Align a neighbor with its mask encoded in alpha; actual alpha checked separately.
            for j in range(max(lo,i-radius),min(hi,i+radius+1)):
                if j==i:continue
                n=frames[j].copy();n[:,:,3]=(~masks[j] & (n[:,:,3]>=.999)).astype(np.float32)
                warped,valid=align(frames[i],n)
                valid &= (warped[:,:,3]>=.999)&np.all((warped[:,:,:3]>=0)&(warped[:,:,:3]<=1),axis=2)
                vals.append(np.where(valid[:,:,None],warped[:,:,:3],np.nan))
            if len(vals)<2: continue
            stack=np.stack(vals); count=np.sum(np.isfinite(stack[:,:,:,0]),axis=0)
            # Avoid NaN warnings by replacing entirely missing samples before median.
            empty=count==0;stack[:,empty,:]=0
            median=np.nanmedian(stack,axis=0)
            spread=np.nanmax(stack,axis=0)-np.nanmin(stack,axis=0)
            good=masks[i]&(count>=2)&(np.max(spread,axis=2)<=tolerance)&(frames[i,:,:,3]>=.999)
            out[i,:,:,:3][good]=median[good];repaired[i]=good
    return out,repaired
