"""Explicit offline utilities. Never overwrite source files. FFmpeg required on PATH."""
import argparse, subprocess, pathlib

def main():
 p=argparse.ArgumentParser(); sp=p.add_subparsers(dest='action',required=True)
 d=sp.add_parser('deinterlace'); d.add_argument('source'); d.add_argument('output'); d.add_argument('--parity',choices=['tff','bff','auto'],required=True)
 a=sp.add_parser('audio'); a.add_argument('source'); a.add_argument('output'); a.add_argument('--hum',type=int,choices=[50,60]); a.add_argument('--hiss',action='store_true'); a.add_argument('--declick',action='store_true')
 args=p.parse_args(); src=pathlib.Path(args.source); dst=pathlib.Path(args.output)
 if not src.is_file() or src.resolve()==dst.resolve() or dst.exists(): p.error('Source must exist; output must be a new file')
 cmd=['ffmpeg','-nostdin','-n','-i',str(src)]
 if args.action=='deinterlace':
  if dst.suffix.lower()!='.mkv': p.error('Use MKV for lossless output')
  cmd+=['-map','0:v:0','-map','0:a?','-vf',f'bwdif=mode=send_field:parity={args.parity}:deint=all','-c:v','ffv1','-level','3','-c:a','copy',str(dst)]
 else:
  if dst.suffix.lower()!='.wav': p.error('Use WAV output')
  filters=[]
  if args.hum: filters += [f'equalizer=f={args.hum*i}:t=q:w=12:g=-12' for i in range(1,4)]
  if args.declick: filters+=['adeclick']
  if args.hiss: filters+=['afftdn=nr=6']
  if not filters: p.error('Choose at least one filter')
  cmd+=['-map','0:a:0','-af',','.join(filters),'-c:a','pcm_s24le',str(dst)]
 subprocess.run(cmd,check=True)
if __name__=='__main__': main()
