"""Review-only marker planning and explicitly approved marker creation."""
from resolve_bridge import current
def project_info(project=None):
    p=project if project is not None else current();t=p.GetCurrentTimeline()
    return {'project':p.GetName(),'timeline':None if t is None else t.GetName(),'start_frame':None if t is None else t.GetStartFrame(),'end_frame':None if t is None else t.GetEndFrame()}
def marker_plan(report,min_pixels=1,clip_offset=0):
    if not report.get('complete') or min_pixels<1 or clip_offset<0:raise ValueError('Completed report and valid offset required')
    return [{'frame':clip_offset+int(f['frame']),'name':'VideoRestore review','note':f"{f['masked_pixels']} candidate defect pixels"} for f in report['frames'] if f['masked_pixels']>=min_pixels]
def add_markers(markers,*,confirm=False,project=None):
    if not confirm:raise ValueError('Explicit marker approval required')
    p=project if project is not None else current();t=p.GetCurrentTimeline()
    if t is None:raise RuntimeError('No current timeline')
    end=t.GetEndFrame()-t.GetStartFrame();existing=t.GetMarkers() or {};results=[]
    for m in markers:
        f=m['frame']
        if type(f) is not int or not 0<=f<end or f in existing:
            results.append({'frame':f,'added':False,'reason':'out of range or existing marker'});continue
        ok=bool(t.AddMarker(f,'Yellow',m['name'],m['note'],1,'VideoRestore'))
        if ok:existing[f]=True
        results.append({'frame':f,'added':ok})
    return results
