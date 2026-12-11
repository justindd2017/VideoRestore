"""Loopback binary endpoint. Run one worker; no uploads to cloud."""
import hashlib, json, logging, os, threading, time
from pathlib import Path
from collections import OrderedDict
import numpy as np
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import Response
from restore import rule_plan, repair, validate_plan
from planning import approved_plan, create_draft, approve, profiles
from gpu_restore import capabilities, dispatch
from starlette.concurrency import run_in_threadpool

app=FastAPI(title='Universal Restore prototype',version='1.1.0rc5')
MAX_BYTES=256*1024*1024
CACHE_LIMIT=128*1024*1024
cache=OrderedDict(); cache_bytes=0; lock=threading.Lock()
TEMPORAL_CACHE_LIMIT=384*1024*1024
temporal_cache=OrderedDict(); temporal_cache_bytes=0; temporal_lock=threading.Lock()
def log_frame_diagnostic(request,route,w,h):
    # This header is optional for older plugins. Strip control characters and
    # bound its size; never log prompt text or pixel data.
    detail=request.headers.get('x-vr-diagnostic')
    if detail is None: return
    detail=''.join(ch if 32<=ord(ch)<127 else '?' for ch in detail[:2048])
    logging.getLogger('uvicorn.error').info('VR temporal route=%s size=%dx%d %s',route,w,h,detail)

@app.get('/health')
def health():
    build_file=Path(__file__).resolve().parents[1]/'BUILD_ID'
    build=build_file.read_text(encoding='ascii').strip() if build_file.is_file() else None
    return {'status':'ok','protocol':2,'version':'1.1.0-rc.5','build_id':build,
            'engines':['conservative_cpu','temporal_dust','optional_cuda','optional_cuda_temporal'],
            'color':'normalized display-referred straight RGBA32F'}
@app.get('/gpu')
async def gpu():
    return await run_in_threadpool(capabilities,refresh=True)
@app.post('/plan')
async def plan(request:Request):
    p=await request.json()
    try: return rule_plan(p['prompt'],p['profile'])
    except (KeyError,ValueError,TypeError) as e: raise HTTPException(422,str(e))
@app.get('/profiles')
def list_profiles(): return profiles()
@app.post('/draft')
async def draft(request:Request):
    from starlette.concurrency import run_in_threadpool
    try: return await run_in_threadpool(create_draft, await request.json())
    except (ValueError,TypeError,KeyError,OSError) as e: raise HTTPException(422,str(e))
@app.post('/approve')
async def approve_draft(request:Request):
    try: return approve(await request.json())
    except (ValueError,TypeError,KeyError,OSError) as e: raise HTTPException(422,str(e))
@app.post('/frame')
async def frame(request:Request):
    global cache_bytes
    try:
        w=int(request.headers['x-width']); h=int(request.headers['x-height']); s=float(request.headers['x-strength'])
        prompt=bytes.fromhex(request.headers['x-prompt-hex']).decode('utf-8'); profile=request.headers['x-profile']
        mode=request.headers.get('x-output','image'); allow_partial=request.headers.get('x-allow-partial','0')=='1'
        engine=request.headers.get('x-engine','cpu')
        if engine not in ('cpu','cuda','auto'): raise ValueError('Unknown restoration engine')
        if mode not in ('image','mask'): raise ValueError('Unknown output mode')
        if w<=0 or h<=0 or w*h*16>MAX_BYTES or len(prompt)>4096: raise ValueError('Invalid dimensions or prompt length')
        log_frame_diagnostic(request,'/frame',w,h)
        raw=bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw)>w*h*16: raise ValueError('Too many bytes')
        if len(raw)!=w*h*16: raise ValueError('Wrong frame length')
        plan=approved_plan(prompt,profile)
        if plan['unsupported'] and not allow_partial: raise ValueError('Unsupported operations: '+', '.join(plan['unsupported']))
        # Only explicit CPU requests use the existing cache. Never cache a
        # temporary CUDA fallback and accidentally suppress future GPU attempts.
        key=hashlib.sha256(json.dumps([w,h,s,plan,mode],sort_keys=True).encode()+raw).hexdigest() if engine=='cpu' else None
        result=None;actual='cpu';reason='cpu_cache'
        if key is not None:
            with lock:
                result=cache.get(key)
                if result is not None: cache.move_to_end(key)
        if result is None:
            src=np.frombuffer(raw,dtype='<f4').reshape(h,w,4)
            out,mask,actual,reason=await run_in_threadpool(dispatch,src,plan,s,engine)
            if mode=='mask':
                out=np.ones_like(src); out[:,:,:3]=mask[:,:,None]
            result=out.astype('<f4',copy=False).tobytes()
            if key is not None and len(result)<=CACHE_LIMIT:
                with lock:
                    if key not in cache:
                        while cache and cache_bytes+len(result)>CACHE_LIMIT:
                            _,v=cache.popitem(last=False); cache_bytes-=len(v)
                        cache[key]=result; cache_bytes+=len(result)
        if engine!='cpu':
            logging.getLogger('uvicorn.error').info('VR engine requested=%s actual=%s reason=%s size=%dx%d',engine,actual,reason,w,h)
        return Response(result,media_type='application/octet-stream',headers={'X-Operations':','.join(plan['operations']),'X-Unsupported':','.join(plan['unsupported']),'X-Engine':actual,'X-Engine-Reason':reason})
    except (KeyError,ValueError,TypeError,UnicodeError) as e: raise HTTPException(422,str(e))

@app.post('/temporal')
async def temporal_frame(request:Request):
    """Three contiguous full progressive frames: previous, current, next; return current only."""
    from temporal_cuda import dispatch_temporal
    global temporal_cache_bytes
    start=time.perf_counter()
    try:
        w=int(request.headers['x-width']); h=int(request.headers['x-height']); s=float(request.headers['x-strength'])
        prompt=bytes.fromhex(request.headers['x-prompt-hex']).decode('utf8'); profile=request.headers['x-profile']
        mode=request.headers.get('x-output','image')
        engine=request.headers.get('x-engine','cpu')
        if engine not in ('cpu','cuda','auto'): raise ValueError('Unknown restoration engine')
        sensitivity=float(request.headers.get('x-dust-sensitivity','.5'))
        if not 0<=sensitivity<=1:raise ValueError('Dust sensitivity must be 0..1')
        expected=w*h*16*3
        if min(w,h)<8 or expected>512*1024*1024 or len(prompt)>4096 or not 0<=s<=1 or mode not in ('image','mask'): raise ValueError('Invalid temporal request')
        log_frame_diagnostic(request,'/temporal',w,h)
        raw=bytearray()
        async for chunk in request.stream():
            if len(raw)+len(chunk)>expected: raise ValueError('Too many bytes')
            raw.extend(chunk)
        if len(raw)!=expected: raise ValueError('Wrong temporal frame length')
        plan=approved_plan(prompt,profile)
        if plan['unsupported']: raise ValueError('Unsupported operations: '+', '.join(plan['unsupported']))
        # Hash actual pixels and all restoration inputs, never timeline time alone.
        digest=hashlib.sha256(json.dumps([w,h,s,plan,mode,engine,sensitivity],sort_keys=True).encode())
        digest.update(raw);key=digest.hexdigest()
        with temporal_lock:
            entry=temporal_cache.get(key)
            if entry is not None:temporal_cache.move_to_end(key)
        hit=entry is not None
        if hit:
            result,report=entry
        else:
            frames=np.frombuffer(raw,dtype='<f4').reshape(3,h,w,4)
            out,mask,report=await run_in_threadpool(dispatch_temporal,frames,plan,s,engine,sensitivity)
            if mode=='mask':
                out=np.ones_like(out);out[:,:,:3]=mask[:,:,None]
            result=out.astype('<f4',copy=False).tobytes()
            # Do not cache transient GPU fallback. A later request can retry CUDA.
            if len(result)<=TEMPORAL_CACHE_LIMIT and (engine=='cpu' or report['engine']=='cuda'):
                with temporal_lock:
                    if key not in temporal_cache:
                        while temporal_cache and temporal_cache_bytes+len(result)>TEMPORAL_CACHE_LIMIT:
                            _,(old,_)=temporal_cache.popitem(last=False);temporal_cache_bytes-=len(old)
                        temporal_cache[key]=(result,report);temporal_cache_bytes+=len(result)
        logging.getLogger('uvicorn.error').info('VR temporal result status=%s candidates=%d valid_neighbors=%d consensus=%d context_rejected=%d accepted=%d',report['status'],report['candidates'],report['valid_neighbors'],report['consensus'],report['context_rejected'],report['accepted'])
        elapsed=round((time.perf_counter()-start)*1000,2)
        logging.getLogger('uvicorn.error').info('VR temporal engine requested=%s actual=%s reason=%s sensitivity=%.2f cache=%s processing_ms=%.2f request_ms=%.2f estimated_gpu_mib=%d',engine,report['engine'],report['engine_reason'],sensitivity,'hit' if hit else 'miss',0 if hit else report['processing_ms'],elapsed,report['estimated_gpu_mib'])
        return Response(result,media_type='application/octet-stream',headers={'X-Operations':','.join(plan['operations']),'X-Temporal':'three-frame-dust-consensus','X-Temporal-Status':report['status'],'X-Temporal-Accepted':str(report['accepted']),'X-Engine':report['engine'],'X-Engine-Reason':report['engine_reason'],'X-Temporal-Cache':'hit' if hit else 'miss','X-Processing-Ms':str(0 if hit else report['processing_ms']),'X-Request-Ms':str(elapsed)})
    except (KeyError,ValueError,TypeError,UnicodeError) as e: raise HTTPException(422,str(e))
