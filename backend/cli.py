"""Local CLI for supported offline workflows; invoke from the backend virtual environment."""
import argparse,json,pathlib
from batch import run_sequence
from media_tools import probe,inverse_telecine,vapoursynth_export
from tape import field_report
from audio_restore import sync_report,read_pcm,silence_candidates
from model_manager import verify_manifest
from planning import approve
def main():
    p=argparse.ArgumentParser(prog='videorestore');s=p.add_subparsers(dest='command',required=True)
    for name in ('probe','field-report','sync-report','audio-silence'):
        a=s.add_parser(name);a.add_argument('source')
    a=s.add_parser('batch');a.add_argument('source');a.add_argument('output');a.add_argument('--prompt',required=True);a.add_argument('--profile',required=True);a.add_argument('--strength',type=float,default=.5);a.add_argument('--temporal',action='store_true',help='Use original neighboring frames with conservative temporal dust repair')
    a=s.add_parser('approve-preset');a.add_argument('file');a.add_argument('preset');a.add_argument('--confirm',action='store_true')
    a=s.add_parser('verify-models');a.add_argument('manifest');a.add_argument('root')
    a=s.add_parser('ivtc');a.add_argument('source');a.add_argument('output');a.add_argument('--parity',required=True,choices=['tff','bff'])
    a=s.add_parser('vapoursynth');a.add_argument('source');a.add_argument('output');a.add_argument('script');a.add_argument('--tff',type=int,choices=[0,1],required=True)
    x=p.parse_args()
    if x.command=='probe':r=probe(x.source)
    elif x.command=='field-report':r=field_report(x.source)
    elif x.command=='sync-report':r=sync_report(x.source)
    elif x.command=='audio-silence':
        rate,a=read_pcm(x.source);r=silence_candidates(a,rate)
    elif x.command=='batch':
        report=run_sequence(x.source,x.output,x.prompt,x.profile,x.strength,temporal=x.temporal);r={'complete':report['complete'],'frames':len(report['frames']),'report':str(pathlib.Path(x.output)/'report.json')}
    elif x.command=='approve-preset':
        plan=json.loads(pathlib.Path(x.file).read_text(encoding='utf8'))[x.preset];strength=plan.pop('strength');r=approve({'plan':plan,'confirm':x.confirm});r['strength']=strength
    elif x.command=='verify-models':r=verify_manifest(x.manifest,x.root)
    elif x.command=='ivtc':inverse_telecine(x.source,x.output,x.parity);r={'output':x.output}
    else:vapoursynth_export(x.source,x.output,x.script,x.tff);r={'output':x.output}
    print(json.dumps(r,indent=2))
if __name__=='__main__':main()
