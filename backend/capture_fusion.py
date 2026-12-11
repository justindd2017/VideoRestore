"""Multi-capture recovery with bounded integer temporal offset and per-frame translation."""
import numpy as np,cv2
from temporal import gray,align,validate
def estimate_offset(primary,other,max_offset=12,min_overlap=5):
    validate(primary);validate(other)
    if primary.shape[1:]!=other.shape[1:] or max_offset<0:raise ValueError('Capture geometry mismatch')
    def signature(a):
        g=cv2.resize(gray(a),(16,16),interpolation=cv2.INTER_AREA);return (g-g.mean())/max(float(g.std()),.03)
    a=np.stack([signature(f) for f in primary]);b=np.stack([signature(f) for f in other]);scores=[]
    for k in range(-max_offset,max_offset+1):
        lo=max(0,-k);hi=min(len(a),len(b)-k)
        if hi-lo<min_overlap:continue
        scores.append((float(np.mean(np.abs(a[lo:hi]-b[lo+k:hi+k]))),k))
    if not scores:raise ValueError('No overlap')
    scores.sort();best,offset=scores[0]
    confident=best<.6 and (len(scores)==1 or scores[1][0]>best+.03)
    return {'offset':offset,'error':best,'confident':confident}
def fuse(primary,captures,masks,offsets,*,tolerance=.08):
    validate(primary)
    if len(captures)<2 or len(masks)!=len(captures)+1 or len(offsets)!=len(captures):raise ValueError('Need primary and two alternate captures, masks and confirmed offsets')
    if masks[0].shape!=primary.shape[:3] or masks[0].dtype!=np.bool_:raise ValueError('Bad primary mask')
    for c,m in zip(captures,masks[1:]):
        validate(c)
        if c.shape[1:]!=primary.shape[1:] or m.shape!=c.shape[:3] or m.dtype!=np.bool_:raise ValueError('Capture/mask mismatch')
    out=primary.copy();filled=np.zeros(primary.shape[:3],bool)
    for i,f in enumerate(primary):
        if not masks[0][i].any():continue
        samples=[]
        for c,m,k in zip(captures,masks[1:],offsets):
            j=i+k
            if j<0 or j>=len(c):continue
            n=c[j].copy();n[:,:,3]=(~m[j]&(n[:,:,3]>=.999)).astype(np.float32)
            warped,good=align(f,n)
            good&=(warped[:,:,3]>=.999)&np.all((warped[:,:,:3]>=0)&(warped[:,:,:3]<=1),axis=2)
            samples.append(np.where(good[:,:,None],warped[:,:,:3],np.nan))
        if len(samples)<2:continue
        a=np.stack(samples);count=np.sum(np.isfinite(a[:,:,:,0]),axis=0);a[:,count==0,:]=0
        med=np.nanmedian(a,axis=0);spread=np.nanmax(a,axis=0)-np.nanmin(a,axis=0)
        ok=masks[0][i]&(count>=2)&(np.max(spread,axis=2)<=tolerance)&(f[:,:,3]>=.999)
        out[i,:,:,:3][ok]=med[ok];filled[i]=ok
    return out,filled
