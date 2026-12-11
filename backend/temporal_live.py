"""Conservative three-frame recorded-pixel recovery with local context checks.

Global alignment alone does not establish correspondence in moving subjects.
Require two valid recorded samples, agreement, and a matching local surround.
"""
import cv2
import numpy as np
from restore import validate_plan, repair
from temporal import validate, cuts, align
from film import dust_candidates

def valid_pixels(frame):
    return (frame[:,:,3]>=.999)&np.all((frame[:,:,:3]>=0)&(frame[:,:,:3]<=1),axis=2)

def local_context(reference, neighbor, support, *, tolerance=.045, minimum=8):
    """Mean absolute RGB max-channel difference in a 5x5 valid neighborhood.

    Exclude suspected defect pixels and invalid/occluded samples from the
    support. A small valid neighborhood is insufficient to assert agreement.
    """
    delta=np.max(np.abs(reference[:,:,:3]-neighbor[:,:,:3]),axis=2)
    weight=support.astype(np.float32)
    def box(x):
        return cv2.boxFilter(x,cv2.CV_32F,(5,5),normalize=False,borderType=cv2.BORDER_CONSTANT)
    count=box(weight)
    total=box(np.where(support,delta,0).astype(np.float32))
    return (count>=minimum)&(total<=tolerance*count)

def apply_non_dust(frame,plan,strength):
    remaining=[op for op in plan['operations'] if op!='dust']
    if not remaining:return frame.copy()
    return repair(frame,{'profile':plan['profile'],'operations':remaining,'unsupported':[]},strength)[0]

def dust_settings(sensitivity):
    if not 0<=sensitivity<=1:raise ValueError('Dust sensitivity must be 0..1')
    # .5 is the original detector. Higher values admit larger, lower-contrast
    # candidates; consensus and local-context thresholds are never loosened.
    threshold=.17+(.5-sensitivity)*.16
    area=max(2,int(round(5+max(0,sensitivity-.5)*38-(max(0,.5-sensitivity)*6))))
    return threshold,area,5 if sensitivity>.75 else 3

def repair_center_report(frames,plan,strength,sensitivity=.5):
    validate(frames);plan=validate_plan(plan)
    threshold,area,kernel=dust_settings(sensitivity)
    if len(frames)!=3 or min(frames.shape[1:3])<8 or not 0<=strength<=1:
        raise ValueError('Expected three frames of at least 8x8 and strength 0..1')
    original=frames[1];out=original.copy();mask=np.zeros(original.shape[:2],bool)
    report={'status':'not_requested','candidates':0,'valid_neighbors':0,
            'consensus':0,'context_rejected':0,'accepted':0}
    if strength==0:
        report['status']='zero_strength'
        return out,mask,report
    if 'dust' in plan['operations']:
        if cuts(frames)!=[0,3]:
            report['status']='scene_boundary'
        else:
            center_mask=dust_candidates(original,threshold=threshold,max_area=area,kernel=kernel)
            valid=valid_pixels(original)
            candidates=center_mask&valid
            report['candidates']=int(np.count_nonzero(candidates))
            report['status']='no_candidates'
            if candidates.any():
                vals=[];valids=[];contexts=[]
                for j in (0,2):
                    f=frames[j].copy()
                    # Validity travels with the image through interpolation;
                    # require almost entirely valid contributing samples.
                    neighbor_mask=dust_candidates(f,threshold=threshold,max_area=area,kernel=kernel)
                    f[:,:,3]=(~neighbor_mask & valid_pixels(f)).astype(np.float32)
                    y,v=align(original,f)
                    good=v & valid_pixels(y)
                    vals.append(y[:,:,:3]);valids.append(good)
                    contexts.append(local_context(original,y,valid&~center_mask&good))
                neighbors=candidates&valids[0]&valids[1]
                agreement=neighbors&(np.max(np.abs(vals[0]-vals[1]),axis=2)<=.06)
                mask=agreement&contexts[0]&contexts[1]
                report['valid_neighbors']=int(np.count_nonzero(neighbors))
                report['consensus']=int(np.count_nonzero(agreement))
                report['accepted']=int(np.count_nonzero(mask))
                report['context_rejected']=report['consensus']-report['accepted']
                report['status']=('repaired' if mask.any() else
                                  'neighbors_invalid' if not neighbors.any() else
                                  'consensus_rejected' if not agreement.any() else
                                  'local_context_rejected')
                replacement=(vals[0][mask]+vals[1][mask])*.5
                out[:,:,:3][mask]=(1-strength)*original[:,:,:3][mask]+strength*replacement
    out=apply_non_dust(out,plan,strength)
    return out,mask,report

def repair_center(frames,plan,strength):
    out,mask,_=repair_center_report(frames,plan,strength)
    return out,mask
