"""Three-frame conservative recorded-pixel dust recovery for live OFX."""
import numpy as np
from restore import validate_plan,repair
from temporal import validate,cuts,align
from film import dust_candidates

def repair_center(frames,plan,strength):
    validate(frames);plan=validate_plan(plan)
    if len(frames)!=3 or not 0<=strength<=1:raise ValueError('Expected three frames and strength 0..1')
    original=frames[1];out=original.copy();mask=np.zeros(original.shape[:2],bool)
    if strength==0:return out,mask
    if 'dust' in plan['operations'] and cuts(frames)==[0,3]:
        masks=[dust_candidates(f,max_area=5) for f in frames]
        candidates=masks[1]&(original[:,:,3]>=.999)&np.all((original[:,:,:3]>=0)&(original[:,:,:3]<=1),axis=2)
        if candidates.any():
            vals=[];valids=[]
            for j in (0,2):
                f=frames[j].copy()
                f[:,:,3]=(~masks[j] & (f[:,:,3]>=.999) & np.all((f[:,:,:3]>=0)&(f[:,:,:3]<=1),axis=2)).astype(np.float32)
                y,v=align(original,f)
                vals.append(y[:,:,:3]);valids.append(v&(y[:,:,3]>=.999))
            mask=candidates&valids[0]&valids[1]&(np.max(np.abs(vals[0]-vals[1]),axis=2)<=.06)
            replacement=(vals[0][mask]+vals[1][mask])*.5
            out[:,:,:3][mask]=(1-strength)*original[:,:,:3][mask]+strength*replacement
    remaining=[op for op in plan['operations'] if op!='dust']
    if remaining:out,_=repair(out,{'profile':plan['profile'],'operations':remaining,'unsupported':[]},strength)
    return out,mask
