"""Local LLM proposes a plan; only explicit reviewed plans are rendered."""
import hashlib,json,os,pathlib,re,urllib.request,threading
from restore import OPERATIONS,PROFILES,rule_plan,validate_plan
_LOCK=threading.Lock()
PROFILE_OPERATIONS={'super8':['dust','color_balance'],'regular8':['dust','color_balance'],'vhs':['chroma_noise','chroma_bleed'],'vhs-c':['chroma_noise','chroma_bleed'],'svhs':['chroma_noise'],'video8':['chroma_noise','chroma_bleed'],'hi8':['chroma_noise'],'betamax':['chroma_noise','chroma_bleed'],'digital8':['luma_noise'],'minidv':['luma_noise'],'film_on_tape':['dust','chroma_noise'],'auto':[]}
def profiles():
    return {p:{'suggested_operations':PROFILE_OPERATIONS[p],'auto_detection':False} for p in sorted(PROFILES)}
def checked(plan):
    if not isinstance(plan,dict) or set(plan)!={'profile','operations','unsupported'}: raise ValueError('Expected exact plan schema')
    if not isinstance(plan['unsupported'],list) or any(not isinstance(x,str) or len(x)>256 for x in plan['unsupported']): raise ValueError('Invalid unsupported list')
    return validate_plan(plan)
def create_draft(req):
    profile=req['profile']; prompt=req['prompt']; provider=req.get('provider','rule')
    if profile not in PROFILES or not isinstance(prompt,str) or not 0<len(prompt)<=4096: raise ValueError('Invalid profile or prompt')
    if provider=='rule': return checked(rule_plan(prompt,profile))
    if provider not in ('lmstudio','ollama'): raise ValueError('Unsupported provider')
    model=req['model']
    if not isinstance(model,str) or not model or len(model)>256: raise ValueError('Invalid model')
    port=int(req.get('port',1234 if provider=='lmstudio' else 11434))
    if not 1<=port<=65535: raise ValueError('Invalid port')
    schema={'type':'object','properties':{'profile':{'type':'string','enum':[profile]},'operations':{'type':'array','items':{'type':'string','enum':sorted(OPERATIONS)}},'unsupported':{'type':'array','items':{'type':'string'}}},'required':['profile','operations','unsupported'],'additionalProperties':False}
    msgs=[{'role':'system','content':'Return JSON matching schema. Use supported operations only, list all unsupported requests, respect preservation and negation. Do not execute code.'},{'role':'user','content':prompt}]
    if provider=='lmstudio':
        route='/v1/chat/completions'; body={'model':model,'messages':msgs,'temperature':0,'response_format':{'type':'json_schema','json_schema':{'name':'plan','strict':True,'schema':schema}}}
    else:
        route='/api/chat'; body={'model':model,'messages':msgs,'stream':False,'format':schema,'options':{'temperature':0}}
    request=urllib.request.Request(f'http://127.0.0.1:{port}'+route,json.dumps(body).encode(),{'Content-Type':'application/json'})
    with urllib.request.urlopen(request,timeout=120) as response: data=json.loads(response.read(1024*1024))
    raw=data['choices'][0]['message']['content'] if provider=='lmstudio' else data['message']['content']
    plan=checked(json.loads(raw))
    if plan['profile']!=profile: raise ValueError('Model changed source profile')
    return plan
def store_dir():
    return pathlib.Path(os.environ.get('VIDEORESTORE_PLAN_DIR','cache/plans'))
def encoded(plan): return json.dumps(plan,sort_keys=True,separators=(',',':')).encode()
def approve(req):
    if req.get('confirm') is not True: raise ValueError('Explicit confirmation required')
    plan=checked(req['plan'])
    if plan['unsupported']: raise ValueError('Remove unsupported requests from reviewed plan before approval')
    raw=encoded(plan); ident=hashlib.sha256(raw).hexdigest()
    with _LOCK:
        d=store_dir(); d.mkdir(parents=True,exist_ok=True)
        temp=d/(ident+'.tmp'); temp.write_bytes(raw); os.replace(temp,d/(ident+'.json'))
    return {'id':ident,'prompt':'plan:'+ident,'profile':plan['profile']}
def approved_plan(prompt,profile):
    if not prompt.startswith('plan:'): return rule_plan(prompt,profile)
    ident=prompt[5:]
    if not re.fullmatch('[a-f0-9]{64}',ident): raise ValueError('Invalid plan ID')
    path=store_dir()/(ident+'.json')
    if not path.is_file(): raise ValueError('Unknown approved plan')
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=ident: raise ValueError('Plan content mismatch')
    plan=checked(json.loads(raw))
    if plan['profile']!=profile or plan['unsupported']: raise ValueError('Approved plan/profile mismatch')
    return plan
