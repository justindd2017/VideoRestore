"""Optional CUDA single-frame restoration. Never required for CPU operation.

CuPy is installed separately from the small, offline-capable base package.
Only the supported operations run on CUDA; unsupported plans use CPU in full.
"""
import contextlib
import importlib
import json
from pathlib import Path
import logging
import os
import sys
import threading
import time
import cv2
import numpy as np
from restore import repair, validate_plan

SUPPORTED=frozenset({'dust','color_balance','sharpen'})
_lock=threading.Lock()
_probe_lock=threading.Lock()
_probe=None
_probe_time=0.0

def _config():
    # Default reserve is deliberately generous for Resolve, Neat Video and the OS.
    return max(0,int(os.environ.get('VIDEORESTORE_CUDA_DEVICE','0'))),max(0,int(os.environ.get('VIDEORESTORE_VRAM_RESERVE_MIB','4096')))

def _runtime():
    path=os.environ.get('VIDEORESTORE_CUDA_DIR')
    if path and os.path.isdir(path) and path not in sys.path:
        sys.path.append(path)
    cp=importlib.import_module('cupy')
    nd=importlib.import_module('cupyx.scipy.ndimage')
    return cp,nd

def _device_info(cp,index):
    if index>=cp.cuda.runtime.getDeviceCount():
        raise RuntimeError('configured CUDA device unavailable')
    with cp.cuda.Device(index):
        free,total=cp.cuda.runtime.memGetInfo()
        props=cp.cuda.runtime.getDeviceProperties(index)
    name=props.get('name','CUDA device')
    if isinstance(name,bytes):name=name.decode('utf8','replace')
    return {'device':index,'name':name,'total_mib':int(total//1048576),
            'free_mib':int(free//1048576),'compute_capability':str(props.get('major','?'))+'.'+str(props.get('minor','?'))}

def capabilities(*,refresh=False):
    global _probe,_probe_time
    with _probe_lock:
        now=time.monotonic()
        if not refresh and _probe is not None and now-_probe_time<10:
            return dict(_probe)
        result={'available':False,'supported_operations':sorted(SUPPORTED),
                'temporal_engine':'cpu','reason':'unavailable','python':sys.executable}
        status_path=os.environ.get('VIDEORESTORE_CUDA_STATUS')
        if status_path:
            try:result['setup']=json.loads(Path(status_path).read_text(encoding='utf-8-sig'))
            except (OSError,ValueError):pass
        try:
            index,reserve=_config()
            result.update(device=index,reserve_mib=reserve)
            cp,_=_runtime()
            result.update(_device_info(cp,index))
            result.update(available=True,reason='cuda_runtime_available',cupy_version=cp.__version__,temporal_engine='cuda_optional')
        except Exception as exc:
            result['reason']=type(exc).__name__
            result['detail']=str(exc)[:2048]
        _probe=dict(result);_probe_time=now
        return result

def required_mib(shape):
    # Conservative bound for full-resolution arrays, workspaces and transfers.
    # CUDA's runtime allocations outside the custom pool are covered by headroom.
    h,w=shape[:2]
    return max(256,(int(h)*int(w)*128+1048575)//1048576+128)

def _cuda_pixels(img,plan,strength,cp,nd):
    # Keep connected-component classification on the CPU to retain the existing
    # small-component rule exactly. Median, pixel differences and blends use CUDA.
    original=cp.asarray(img[:,:,:3])
    alpha=cp.asarray(img[:,:,3])
    rgb=original.copy()
    valid=cp.all((original>=0)&(original<=1),axis=2)&(alpha>=.999)
    mask=cp.zeros(img.shape[:2],dtype=cp.float32)
    for op in plan['operations']:
        if op=='dust':
            med=nd.median_filter(rgb,size=(3,3,1),mode='nearest')
            diff=cp.max(cp.abs(rgb-med),axis=2)
            candidate=cp.asnumpy((diff>.17).astype(cp.uint8))
            n,labels,stats,_=cv2.connectedComponentsWithStats(candidate,8)
            keep=np.flatnonzero((stats[:,cv2.CC_STAT_AREA]<=5)&(np.arange(n)>0))
            selected=cp.asarray(np.isin(labels,keep))&valid
            rgb=cp.where(selected[:,:,None],med,rgb)
            mask=cp.maximum(mask,selected.astype(cp.float32))
        elif op=='color_balance':
            count=int(cp.count_nonzero(valid).item())
            if count:
                means=cp.sum(cp.where(valid[:,:,None],rgb,0),axis=(0,1),dtype=cp.float32)/count
                gain=cp.clip(means.mean()/cp.maximum(means,1e-3),.85,1.15)
                rgb=rgb*gain
        elif op=='sharpen':
            # OpenCV's float32 automatic Gaussian kernel for sigma .8 is 7 taps.
            kernel=cp.asarray(cv2.getGaussianKernel(7,.8,cv2.CV_32F).ravel())
            blur=nd.correlate1d(nd.correlate1d(rgb,kernel,axis=0,mode='mirror'),
                                 kernel,axis=1,mode='mirror')
            rgb=rgb+.25*(rgb-blur)
        rgb=cp.where(valid[:,:,None],cp.clip(rgb,0,1),original).astype(cp.float32)
    out=img.copy()
    out[:,:,:3]=cp.asnumpy(original+strength*(rgb-original))
    return out,cp.asnumpy(mask)

def run_bounded_cuda(shape,work,*,temporal=False):
    cp,nd=_runtime()
    index,reserve=_config()
    if not _lock.acquire(blocking=False):
        return None,'gpu_busy'
    try:
        needed=temporal_required_mib(shape) if temporal else required_mib(shape)
        with cp.cuda.Device(index):
            free,_=cp.cuda.runtime.memGetInfo()
            if free<(needed+reserve)*1048576:
                return None,'vram_reserve'
            pool=cp.cuda.MemoryPool()
            pool.set_limit(size=needed*1048576)
            try:
                with cp.cuda.using_allocator(pool.malloc):
                    result=work(cp,nd)
                    cp.cuda.get_current_stream().synchronize()
                return result,'cuda'
            finally:
                if temporal:
                    cp.fft.config.get_plan_cache().clear()
                pool.free_all_blocks()
                cp.get_default_pinned_memory_pool().free_all_blocks()
    finally:
        _lock.release()

def temporal_required_mib(shape):
    h,w=shape[:2]
    # Three full frames, FFT scratch, masks, local context and output arrays.
    return max(512,(int(h)*int(w)*512+1048575)//1048576+512)

def _run_cuda(img,plan,strength):
    return run_bounded_cuda(img.shape,lambda cp,nd:_cuda_pixels(img,plan,strength,cp,nd))

def dispatch(img,plan,strength,engine='cpu'):
    if engine not in ('cpu','cuda','auto'):raise ValueError('Unknown restoration engine')
    plan=validate_plan(plan)
    if img.ndim!=3 or img.shape[2]!=4 or img.dtype!=np.float32 or not np.isfinite(img).all() or not 0<=strength<=1:
        raise ValueError('Expected finite RGBA float32 and strength 0..1')
    reason='cpu_requested'
    if engine!='cpu':
        if strength==0:reason='zero_strength'
        elif not set(plan['operations'])<=SUPPORTED:reason='unsupported_cuda_operations'
        elif not capabilities()['available']:reason='cuda_unavailable'
        else:
            try:
                result,reason=_run_cuda(img,plan,strength)
                if result is not None:return *result,'cuda',reason
            except Exception as exc:
                reason='cuda_failure_'+type(exc).__name__
                logging.getLogger('uvicorn.error').warning('VR CUDA fallback: %s',reason)
    out,mask=repair(img,plan,strength)
    return out,mask,'cpu',reason
