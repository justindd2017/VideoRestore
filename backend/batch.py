"""Deterministic offline frame sequence processing and provenance reports."""
import pathlib,json,hashlib,numpy as np
from restore import repair
from planning import approved_plan
def run_sequence(source,output,prompt,profile,strength=.5):
    src=pathlib.Path(source);dst=pathlib.Path(output)
    if not src.is_file() or dst.exists() or not 0<=strength<=1:raise ValueError('Existing NPY source and new output directory required')
    plan=approved_plan(prompt,profile)
    if plan['unsupported']:raise ValueError('Unsupported operations in plan')
    frames=np.load(src,mmap_mode='r',allow_pickle=False)
    if frames.dtype!=np.float32 or frames.ndim!=4 or frames.shape[-1]!=4 or not len(frames):raise ValueError('Expected T,H,W,4 float32 NPY')
    dst.mkdir(parents=True)
    target=np.lib.format.open_memmap(dst/'restored.npy',mode='w+',dtype=np.float32,shape=frames.shape)
    masks=np.lib.format.open_memmap(dst/'masks.npy',mode='w+',dtype=np.bool_,shape=frames.shape[:3])
    changes=[]
    try:
        for i,frame in enumerate(frames):
            out,m=repair(frame,plan,strength);target[i]=out;masks[i]=m>0
            changes.append({'frame':i,'masked_pixels':int(np.count_nonzero(m)),'changed_pixels':int(np.count_nonzero(np.any(out!=frame,axis=2)))})
        target.flush();masks.flush()
        digest=hashlib.sha256()
        with src.open('rb') as f:
            for block in iter(lambda:f.read(1024*1024),b''):digest.update(block)
        report={'source':str(src.resolve()),'source_sha256':digest.hexdigest(),'plan':plan,'strength':strength,'shape':list(frames.shape),'frames':changes,'complete':True}
        (dst/'report.json').write_text(json.dumps(report,indent=2));return report
    except Exception:
        (dst/'INCOMPLETE').write_text('Processing failed; do not use partial output.')
        raise
