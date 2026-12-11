"""Deterministic offline frame sequence processing and provenance reports."""
import pathlib,json,hashlib,numpy as np
from restore import repair
from planning import approved_plan
from temporal_live import repair_center_report,apply_non_dust
def run_sequence(source,output,prompt,profile,strength=.5,*,temporal=False):
    src=pathlib.Path(source);dst=pathlib.Path(output)
    if not src.is_file() or dst.exists() or not 0<=strength<=1:raise ValueError('Existing NPY source and new output directory required')
    plan=approved_plan(prompt,profile)
    if plan['unsupported']:raise ValueError('Unsupported operations in plan')
    frames=np.load(src,mmap_mode='r',allow_pickle=False)
    if frames.dtype!=np.float32 or frames.ndim!=4 or frames.shape[-1]!=4 or not len(frames):raise ValueError('Expected T,H,W,4 float32 NPY')
    if temporal and min(frames.shape[1:3])<8:raise ValueError('Temporal frames must be at least 8x8')
    dst.mkdir(parents=True)
    target=np.lib.format.open_memmap(dst/'restored.npy',mode='w+',dtype=np.float32,shape=frames.shape)
    masks=np.lib.format.open_memmap(dst/'masks.npy',mode='w+',dtype=np.bool_,shape=frames.shape[:3])
    changes=[]
    try:
        for i,frame in enumerate(frames):
            detail=None
            if not temporal:
                out,m=repair(frame,plan,strength)
            elif i==0 or i==len(frames)-1:
                if not np.isfinite(frame).all():raise ValueError('Non-finite input frame')
                # No fabricated or repeated neighbors. Other operations still run.
                out=apply_non_dust(frame,plan,strength)
                m=np.zeros(frame.shape[:2],bool)
                detail={'status':'clip_boundary','accepted':0}
            else:
                # Read only the three original frames; no recursive repaired inputs.
                out,m,detail=repair_center_report(frames[i-1:i+2],plan,strength)
            target[i]=out;masks[i]=m>0
            entry={'frame':i,'masked_pixels':int(np.count_nonzero(m)),'changed_pixels':int(np.count_nonzero(np.any(out!=frame,axis=2)))}
            if detail is not None:entry['temporal']=detail
            changes.append(entry)
        target.flush();masks.flush()
        digest=hashlib.sha256()
        with src.open('rb') as f:
            for block in iter(lambda:f.read(1024*1024),b''):digest.update(block)
        report={'source':str(src.resolve()),'source_sha256':digest.hexdigest(),'plan':plan,'strength':strength,'mode':'temporal' if temporal else 'single_frame','shape':list(frames.shape),'frames':changes,'complete':True}
        (dst/'report.json').write_text(json.dumps(report,indent=2));return report
    except Exception:
        (dst/'INCOMPLETE').write_text('Processing failed; do not use partial output.')
        raise
