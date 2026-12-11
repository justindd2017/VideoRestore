"""Loopback binary endpoint. Run one worker; no uploads to cloud."""
import hashlib, json, logging, os, threading
from collections import OrderedDict
import numpy as np
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import Response
from restore import rule_plan, repair, validate_plan
from planning import approved_plan, create_draft, approve, profiles

app=FastAPI(title='Universal Restore prototype',version='0.1.0')
MAX_BYTES=256*1024*1024
CACHE_LIMIT=128*1024*1024
cache=OrderedDict(); cache_bytes=0; lock=threading.Lock()
@app.get('/health')
def health(): return {'status':'ok','protocol':1,'engines':['conservative_cpu'],'color':'normalized display-referred straight RGBA32F'}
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
        if mode not in ('image','mask'): raise ValueError('Unknown output mode')
        if w<=0 or h<=0 or w*h*16>MAX_BYTES or len(prompt)>4096: raise ValueError('Invalid dimensions or prompt length')
        raw=bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw)>w*h*16: raise ValueError('Too many bytes')
        if len(raw)!=w*h*16: raise ValueError('Wrong frame length')
        plan=approved_plan(prompt,profile)
        if plan['unsupported'] and not allow_partial: raise ValueError('Unsupported operations: '+', '.join(plan['unsupported']))
        key=hashlib.sha256(json.dumps([w,h,s,plan,mode],sort_keys=True).encode()+raw).hexdigest()
        with lock:
            result=cache.get(key)
            if result is not None: cache.move_to_end(key)
        if result is None:
            src=np.frombuffer(raw,dtype='<f4').reshape(h,w,4)
            out,mask=repair(src,plan,s)
            if mode=='mask':
                out=np.ones_like(src); out[:,:,:3]=mask[:,:,None]
            result=out.astype('<f4',copy=False).tobytes()
            if len(result)<=CACHE_LIMIT:
                with lock:
                    if key not in cache:
                        while cache and cache_bytes+len(result)>CACHE_LIMIT:
                            _,v=cache.popitem(last=False); cache_bytes-=len(v)
                        cache[key]=result; cache_bytes+=len(result)
        return Response(result,media_type='application/octet-stream',headers={'X-Operations':','.join(plan['operations']),'X-Unsupported':','.join(plan['unsupported'])})
    except (KeyError,ValueError,TypeError,UnicodeError) as e: raise HTTPException(422,str(e))
