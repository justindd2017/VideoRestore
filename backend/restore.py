"""Conservative float32 RGB(A) restoration primitives; no generative AI."""
import json, hashlib, re
import numpy as np
import cv2

OPERATIONS = {'dust','chroma_noise','chroma_bleed','color_balance','luma_noise','sharpen'}
PROFILES = {'auto','super8','regular8','vhs','vhs-c','svhs','video8','hi8','digital8','minidv','betamax','film_on_tape'}
TAPE = {'vhs','vhs-c','svhs','video8','hi8','betamax'}

def rule_plan(prompt, profile):
    if profile not in PROFILES: raise ValueError('Unknown source profile')
    # This is deliberately a limited vocabulary, not free-form AI interpretation.
    p=prompt.lower(); ops=[]
    patterns={'dust':r'\b(dust|specks|dirt)\b','chroma_noise':r'\b(chroma noise|color noise|colour noise)\b','chroma_bleed':r'\b(chroma bleed|color bleed|colour bleed|color smearing)\b','color_balance':r'\b(faded colors|faded colours|color balance|colour balance|color cast|colour cast)\b','luma_noise':r'\b(luma noise|luminance noise|denoise)\b','sharpen':r'\b(sharpen|sharpness)\b'}
    for name,pat in patterns.items():
        for m in re.finditer(pat,p):
            # Conservative local negation handling; complex instructions need reviewed LLM plan.
            prefix=p[max(0,m.start()-32):m.start()]
            if re.search(r'(?:\b(?:no|not|avoid|preserve|without|never)\b)[^,.!?;]*$',prefix): continue
            ops.append(name); break
    unsupported=[]
    for name,pat in {'scratch repair':r'\bscratch(?:es)?\b','emulsion repair':r'\bemulsion\b','tracking/timing repair':r'\b(tracking|jitter|timing|warping)\b','dropout repair':r'\bdropouts?\b','deinterlacing':r'\bdeinterlac\w*\b','flicker repair':r'\bflicker\b','face reconstruction':r'\b(facial|face) (recovery|reconstruction|enhancement)\b','upscaling':r'\b(upscal\w*|4k)\b','audio':r'\baudio\b','generative repair':r'\b(inpaint\w*|generative|reconstruct\w*)\b'}.items():
        if re.search(pat,p): unsupported.append(name)
    if not p.strip(): raise ValueError('Enter a prompt or explicit plan')
    if not ops: raise ValueError('No implemented operation recognized; use dust, chroma noise, chroma bleed, color balance, luma noise, or sharpen')
    return {'profile':profile,'operations':ops,'unsupported':unsupported}

def validate_plan(plan):
    if not isinstance(plan,dict) or plan.get('profile') not in PROFILES: raise ValueError('Invalid profile')
    ops=plan.get('operations')
    if not isinstance(ops,list) or not ops or any(not isinstance(o,str) or o not in OPERATIONS for o in ops): raise ValueError('Unknown or empty operations')
    if len(ops)!=len(set(ops)): raise ValueError('Duplicate operations')
    return {'profile':plan['profile'],'operations':ops,'unsupported':plan.get('unsupported',[])}

def repair(img, plan, strength):
    plan=validate_plan(plan)
    if not 0<=strength<=1 or img.ndim!=3 or img.shape[2]!=4 or not np.isfinite(img).all(): raise ValueError('Expected finite RGBA float32 and strength 0..1')
    if strength==0: return img.copy(),np.zeros(img.shape[:2],np.float32)
    # Host must provide straight-alpha, display-referred RGB. Preserve alpha and avoid editing transparent pixels.
    rgb=img[:,:,:3].copy(); original=rgb.copy(); mask=np.zeros(rgb.shape[:2],np.float32)
    # Effects only blend valid normalized pixels; out-of-range original RGB retained unchanged.
    valid=np.all((original>=0)&(original<=1),axis=2)&(img[:,:,3]>=0.999)
    for op in plan['operations']:
        if op=='dust':
            # Small isolated impulses only. Avoid broad scratches and facial/edge reconstruction.
            med=cv2.medianBlur(rgb,3); d=np.max(np.abs(rgb-med),axis=2)
            candidate=(d>0.17).astype(np.uint8)
            n,labels,stats,_=cv2.connectedComponentsWithStats(candidate,8)
            keep=np.flatnonzero((stats[:,cv2.CC_STAT_AREA]<=5)&(np.arange(n)>0))
            m=np.isin(labels,keep)&valid
            rgb[m]=med[m]; mask=np.maximum(mask,m.astype(np.float32))
        elif op in ('chroma_noise','chroma_bleed','luma_noise'):
            ycc=cv2.cvtColor(rgb,cv2.COLOR_RGB2YCrCb)
            if op=='chroma_noise':
                for c in (1,2): ycc[:,:,c]=cv2.medianBlur(ycc[:,:,c],3)
            elif op=='chroma_bleed':
                # Mild edge-aware smoothing of chroma; not true inverse bleed reconstruction.
                for c in (1,2): ycc[:,:,c]=cv2.bilateralFilter(ycc[:,:,c],5,0.045,2)
            else: ycc[:,:,0]=cv2.bilateralFilter(ycc[:,:,0],5,0.035,2)
            rgb=cv2.cvtColor(ycc,cv2.COLOR_YCrCb2RGB)
        elif op=='color_balance':
            # Conservative gray-world correction; can be wrong for strongly colored scenes.
            sample=rgb[valid]
            if sample.size:
                means=sample.mean(axis=0); gain=np.clip(means.mean()/np.maximum(means,1e-3),0.85,1.15)
                rgb=rgb*gain
        elif op=='sharpen': rgb=rgb+0.25*(rgb-cv2.GaussianBlur(rgb,(0,0),0.8))
        rgb=np.where(valid[:,:,None],np.clip(rgb,0,1),original).astype(np.float32)
    out=img.copy(); out[:,:,:3]=original+strength*(rgb-original)
    return out,mask
