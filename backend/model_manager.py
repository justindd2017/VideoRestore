"""Local model manifest and checksum verification; never automatically install third-party code."""
import json,hashlib,pathlib,re
def digest(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def verify_manifest(manifest,root):
    root=pathlib.Path(root).resolve();obj=json.loads(pathlib.Path(manifest).read_text(encoding='utf8'))
    if not isinstance(obj,dict) or not isinstance(obj.get('models'),list):raise ValueError('Invalid model manifest')
    results=[];seen=set()
    for model in obj['models']:
        if not isinstance(model,dict) or not all(k in model for k in ('id','source','license_reviewed','files','revision')) or not isinstance(model['files'],list) or not model['files']:raise ValueError('Invalid model entry')
        ident=model['id']
        if not isinstance(ident,str) or not ident or ident in seen:raise ValueError('Duplicate or invalid model ID')
        seen.add(ident);issues=[]
        if model['license_reviewed'] is not True:issues.append('License review required')
        if not isinstance(model['revision'],str) or not re.fullmatch('[0-9a-f]{40}',model['revision']):issues.append('Exact upstream revision required')
        for entry in model['files']:
            p=(root/entry['path']).resolve();expected=entry['sha256']
            if not p.is_relative_to(root) or not re.fullmatch('[0-9a-f]{64}',expected):raise ValueError('Invalid path or hash')
            if not p.is_file():issues.append('Missing: '+entry['path'])
            elif digest(p)!=expected:issues.append('Checksum mismatch: '+entry['path'])
        results.append({'id':ident,'verified':not issues,'issues':issues})
    return results
