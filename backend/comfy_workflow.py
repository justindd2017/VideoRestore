"""Run an explicitly reviewed ComfyUI API workflow with an input image and retrieve its output."""
import json,time,uuid,urllib.request,urllib.parse,pathlib
def request(port,route,data=None,headers=None,limit=64*1024*1024):
    req=urllib.request.Request(f'http://127.0.0.1:{int(port)}'+route,data,headers or {})
    with urllib.request.urlopen(req,timeout=60) as r:
        out=r.read(limit+1)
        if len(out)>limit: raise ValueError('Response too large')
        return out
def run_image(workflow,image,output,input_node,output_node,*,confirm=False,port=8188,timeout=900):
    if not confirm: raise ValueError('Explicit approval of trusted workflow required')
    src=pathlib.Path(image); dst=pathlib.Path(output)
    if dst.exists() or dst.suffix.lower()!='.png' or src.suffix.lower()!='.png' or not src.is_file() or src.stat().st_size>64*1024*1024: raise ValueError('Use existing PNG and new PNG output')
    graph=json.loads(pathlib.Path(workflow).read_text(encoding='utf8'))
    if graph.get(str(input_node),{}).get('class_type')!='LoadImage' or graph.get(str(output_node),{}).get('class_type')!='SaveImage': raise ValueError('Select LoadImage and SaveImage node IDs')
    boundary=uuid.uuid4().hex; name='videorestore_'+uuid.uuid4().hex+'.png'
    payload=(f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\nContent-Type: image/png\r\n\r\n'.encode()+src.read_bytes()+f'\r\n--{boundary}--\r\n'.encode())
    upload=json.loads(request(port,'/upload/image',payload,{'Content-Type':'multipart/form-data; boundary='+boundary}))
    graph[str(input_node)]['inputs']['image']='/'.join(x for x in (upload.get('subfolder'),upload['name']) if x)
    ticket=json.loads(request(port,'/prompt',json.dumps({'prompt':graph,'client_id':str(uuid.uuid4())}).encode(),{'Content-Type':'application/json'}))['prompt_id']
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        history=json.loads(request(port,'/history/'+urllib.parse.quote(ticket,safe='')))
        if ticket in history:
            item=history[ticket]; images=item.get('outputs',{}).get(str(output_node),{}).get('images',[])
            if len(images)!=1: raise RuntimeError('Expected one output image; inspect workflow history')
            meta=images[0]; data=request(port,'/view?'+urllib.parse.urlencode({k:meta.get(k,'') for k in ('filename','subfolder','type')}))
            if not data.startswith(b'\x89PNG\r\n\x1a\n'): raise ValueError('Expected PNG')
            with dst.open('xb') as f: f.write(data)
            return ticket
        time.sleep(1)
    raise TimeoutError('ComfyUI job timed out; inspect local queue (not automatically cancelled)')
