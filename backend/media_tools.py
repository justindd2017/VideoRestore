"""Offline clip inspection, field-aware export and trusted VapourSynth execution."""
import json,pathlib,subprocess
def probe(source):
    p=pathlib.Path(source)
    if not p.is_file(): raise ValueError('Source missing')
    run=subprocess.run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(p)],check=True,capture_output=True,text=True)
    return json.loads(run.stdout)
def new_output(source,output):
    src=pathlib.Path(source); dst=pathlib.Path(output)
    if not src.is_file() or dst.exists() or src.resolve()==dst.resolve() or dst.suffix.lower()!='.mkv': raise ValueError('Use an existing input and a new MKV output')
    return src,dst
def inverse_telecine(source,output,parity):
    src,dst=new_output(source,output)
    if parity not in ('tff','bff'): raise ValueError('Confirm field order')
    subprocess.run(['ffmpeg','-nostdin','-n','-i',str(src),'-map','0:v:0','-map','0:a?','-vf',f'fieldmatch=order={parity},decimate','-c:v','ffv1','-c:a','copy',str(dst)],check=True)
def vapoursynth_export(source,output,script,tff):
    src,dst=new_output(source,output); script=pathlib.Path(script)
    if not script.is_file() or tff not in (0,1): raise ValueError('Trusted local script and confirmed field order required')
    # Script is explicitly supplied by local operator, never LLM generated.
    producer=subprocess.Popen(['vspipe','-c','y4m','-a',f'source={src.resolve()}','-a',f'tff={tff}',str(script),'-'],stdout=subprocess.PIPE)
    try:
        result=subprocess.run(['ffmpeg','-nostdin','-n','-i','pipe:0','-i',str(src),'-map','0:v:0','-map','1:a?','-c:v','ffv1','-c:a','copy',str(dst)],stdin=producer.stdout)
        producer.stdout.close()
        if result.returncode or producer.wait(): raise RuntimeError('Export failed; inspect partial output')
    finally:
        if producer.poll() is None: producer.kill(); producer.wait()
