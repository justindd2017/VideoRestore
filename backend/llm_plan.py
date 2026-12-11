"""Optional local LLM plan generator. Review JSON before use; never executes model code."""
import argparse,json,urllib.request
from restore import OPERATIONS,PROFILES,validate_plan

def main():
 p=argparse.ArgumentParser(); p.add_argument('prompt'); p.add_argument('--profile',required=True,choices=sorted(PROFILES)); p.add_argument('--model',required=True); p.add_argument('--port',type=int,default=1234); a=p.parse_args()
 schema={'type':'object','properties':{'profile':{'type':'string','enum':[a.profile]},'operations':{'type':'array','items':{'type':'string','enum':sorted(OPERATIONS)}},'unsupported':{'type':'array','items':{'type':'string'}}},'required':['profile','operations','unsupported'],'additionalProperties':False}
 body={'model':a.model,'messages':[{'role':'system','content':'Return a conservative restoration plan using only the listed operations. Report other requests in unsupported. Do not reinterpret preservation requests as processing operations. Never propose generative changes. Output JSON.'},{'role':'user','content':a.prompt}],'temperature':0,'response_format':{'type':'json_schema','json_schema':{'name':'restore_plan','strict':True,'schema':schema}}}
 req=urllib.request.Request(f'http://127.0.0.1:{a.port}/v1/chat/completions',json.dumps(body).encode(),{'Content-Type':'application/json'})
 with urllib.request.urlopen(req,timeout=120) as r: obj=json.load(r)
 plan=validate_plan(json.loads(obj['choices'][0]['message']['content'])); print(json.dumps(plan,indent=2))
if __name__=='__main__': main()
