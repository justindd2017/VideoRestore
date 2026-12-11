"""Optional CUDA three-frame restoration with bounded allocation and CPU fallback.

Uses integer global translation estimated by FFT phase correlation on CUDA.
No optical-flow or generative reconstruction is claimed. Component area
classification remains on CPU; all dense candidate, validity, context,
consensus and blend calculations run on CUDA.
"""
import logging
import time
import cv2
import numpy as np
import gpu_restore as gpu
from temporal import cuts, validate
from temporal_live import dust_settings, repair_center_report, apply_non_dust
from restore import validate_plan

def _gray(cp,frame):
    rgb=cp.clip(frame[:,:,:3],0,1)
    return (rgb[:,:,0]*.299+rgb[:,:,1]*.587+rgb[:,:,2]*.114).astype(cp.float32)

def _valid(cp,frame):
    return (frame[:,:,3]>=.999)&cp.all((frame[:,:,:3]>=0)&(frame[:,:,:3]<=1),axis=2)

def _candidates(cp,nd,frame,settings):
    threshold,area,kernel=settings
    gray=_gray(cp,frame)
    delta=cp.abs(gray-nd.median_filter(gray,size=kernel,mode='nearest'))
    binary=cp.asnumpy((delta>threshold).astype(cp.uint8))
    n,labels,stats,_=cv2.connectedComponentsWithStats(binary,connectivity=8)
    keep=np.flatnonzero((stats[:,cv2.CC_STAT_AREA]<=area)&(np.arange(n)>0))
    return cp.asarray(np.isin(labels,keep))

def _shift(cp,reference,neighbor,max_shift=16):
    a,b=_gray(cp,reference),_gray(cp,neighbor)
    h,w=a.shape
    if float(cp.std(a).item())<.005 or float(cp.std(b).item())<.005:
        return (0,0) if float(cp.mean(cp.abs(a-b)).item())<.08 else None
    win=cp.hanning(h).astype(cp.float32)[:,None]*cp.hanning(w).astype(cp.float32)[None,:]
    # Correlation peak is the displacement of neighbor relative to reference.
    fa=cp.fft.rfft2(a*win);fb=cp.fft.rfft2(b*win)
    cross=fb*cp.conj(fa)
    mag=cp.abs(cross)
    cross=cp.where(mag>1e-12,cross/cp.maximum(mag,1e-12),0)
    corr=cp.fft.irfft2(cross,s=(h,w))
    idx=int(cp.argmax(corr).item());dy,dx=divmod(idx,w)
    dy=dy-h if dy>h//2 else dy;dx=dx-w if dx>w//2 else dx
    # A sharp unambiguous peak is required. A conservative integer alignment
    # avoids interpolating new samples, with a separate local context gate.
    peak=float(corr[idx//w,idx%w].item())
    if not np.isfinite(peak) or peak<.12 or max(abs(dx),abs(dy))>max_shift:return None
    return dy,dx

def _aligned(cp,frame,valid,shift):
    h,w=valid.shape
    if shift is None:return frame,cp.zeros((h,w),dtype=cp.bool_)
    dy,dx=shift
    out=cp.roll(frame,(-dy,-dx),axis=(0,1))
    good=cp.roll(valid,(-dy,-dx),axis=(0,1))
    if dy>0:good[-dy:,:]=False
    elif dy<0:good[:-dy,:]=False
    if dx>0:good[:,-dx:]=False
    elif dx<0:good[:,:-dx]=False
    return out,good

def _context(cp,nd,reference,neighbor,support):
    delta=cp.max(cp.abs(reference[:,:,:3]-neighbor[:,:,:3]),axis=2)
    kernel=cp.ones((5,5),dtype=cp.float32)
    count=nd.convolve(support.astype(cp.float32),kernel,mode='constant',cval=0)
    total=nd.convolve(cp.where(support,delta,0).astype(cp.float32),kernel,mode='constant',cval=0)
    return (count>=8)&(total<=.045*count)

def cuda_center(frames,plan,strength,sensitivity,cp,nd):
    report={'status':'not_requested','candidates':0,'valid_neighbors':0,
            'consensus':0,'context_rejected':0,'accepted':0,'alignment_shifts':[]}
    original=frames[1];mask=np.zeros(original.shape[:2],bool);out=original.copy()
    if strength==0:
        report['status']='zero_strength';return out,mask,report
    if 'dust' not in plan['operations']:
        return apply_non_dust(out,plan,strength),mask,report
    if cuts(frames)!=[0,3]:
        report['status']='scene_boundary';return apply_non_dust(out,plan,strength),mask,report
    settings=dust_settings(sensitivity)
    ref=cp.asarray(original);valid=_valid(cp,ref)
    center_mask=_candidates(cp,nd,ref,settings);candidate=center_mask&valid
    count=lambda x:int(cp.count_nonzero(x).item())
    report['candidates']=count(candidate)
    if not report['candidates']:
        report['status']='no_candidates';return apply_non_dust(out,plan,strength),mask,report
    vals=[];valids=[];contexts=[]
    for j in (0,2):
        f=cp.asarray(frames[j])
        good=_valid(cp,f)&~_candidates(cp,nd,f,settings)
        shift=_shift(cp,ref,f)
        report['alignment_shifts'].append(list(shift) if shift is not None else None)
        warped,good=_aligned(cp,f,good,shift)
        good=good&_valid(cp,warped)
        vals.append(warped[:,:,:3]);valids.append(good)
        contexts.append(_context(cp,nd,ref,warped,valid&~center_mask&good))
    neighbors=candidate&valids[0]&valids[1]
    agreement=neighbors&(cp.max(cp.abs(vals[0]-vals[1]),axis=2)<=.06)
    selected=agreement&contexts[0]&contexts[1]
    report.update(valid_neighbors=count(neighbors),consensus=count(agreement),accepted=count(selected))
    report['context_rejected']=report['consensus']-report['accepted']
    report['status']=('repaired' if report['accepted'] else
                      'neighbors_invalid' if not report['valid_neighbors'] else
                      'consensus_rejected' if not report['consensus'] else 'local_context_rejected')
    rgb=ref[:,:,:3]
    replacement=(vals[0]+vals[1])*.5
    out[:,:,:3]=cp.asnumpy(cp.where(selected[:,:,None],(1-strength)*rgb+strength*replacement,rgb))
    mask=cp.asnumpy(selected)
    return apply_non_dust(out,plan,strength),mask,report

def dispatch_temporal(frames,plan,strength,engine='cpu',sensitivity=.5):
    validate(frames);plan=validate_plan(plan);dust_settings(sensitivity)
    if len(frames)!=3 or min(frames.shape[1:3])<8 or not 0<=strength<=1:
        raise ValueError('Expected three frames of at least 8x8 and strength 0..1')
    if engine not in ('cpu','cuda','auto'):raise ValueError('Unknown restoration engine')
    start=time.perf_counter()
    reason='cpu_requested';actual='cpu';result=None
    if engine!='cpu':
        if strength==0:reason='zero_strength'
        elif 'dust' not in plan['operations']:reason='no_temporal_dust_operation'
        elif not gpu.capabilities()['available']:reason='cuda_unavailable'
        else:
            try:
                result,reason=gpu.run_bounded_cuda(frames[1].shape,
                    lambda cp,nd:cuda_center(frames,plan,strength,sensitivity,cp,nd),temporal=True)
                if result is not None:actual='cuda'
            except Exception as exc:
                reason='cuda_failure_'+type(exc).__name__
                logging.getLogger('uvicorn.error').warning('VR temporal CUDA fallback: %s: %s',reason,str(exc)[:500])
    if result is None:result=repair_center_report(frames,plan,strength,sensitivity)
    out,mask,report=result
    report=dict(report,engine=actual,engine_reason=reason,processing_ms=round((time.perf_counter()-start)*1000,2),
                sensitivity=sensitivity,estimated_gpu_mib=gpu.temporal_required_mib(frames[1].shape) if engine!='cpu' else 0)
    return out,mask,report
