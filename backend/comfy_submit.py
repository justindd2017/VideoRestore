"""Submit an explicitly user-selected ComfyUI API workflow to localhost. No automatic code generation."""
import argparse,json,urllib.request,uuid

def main():
 p=argparse.ArgumentParser();p.add_argument('workflow');p.add_argument('--port',type=int,default=8188);a=p.parse_args()
 with open(a.workflow,encoding='utf-8') as f: workflow=json.load(f)
 if not isinstance(workflow,dict) or not workflow or any(not isinstance(v,dict) or 'class_type' not in v for v in workflow.values()):p.error('Export in ComfyUI API format, not UI graph format')
 body=json.dumps({'prompt':workflow,'client_id':str(uuid.uuid4())}).encode()
 req=urllib.request.Request(f'http://127.0.0.1:{a.port}/prompt',body,{'Content-Type':'application/json'})
 with urllib.request.urlopen(req,timeout=30) as r: print(json.dumps(json.load(r),indent=2))
if __name__=='__main__':main()
