"""Offline DART runner for confirmed monochrome archival footage."""
import pathlib,subprocess,json
from model_runner import verified_checkout
def run_dart(source,output,root,revision,python,*,monochrome=False,confirm=False,chunk=5):
    if not monochrome or not confirm:raise ValueError('Confirm monochrome footage, local code and license')
    if not 1<=chunk<=7:raise ValueError('Chunk size 1..7')
    root=verified_checkout(root,revision);src=pathlib.Path(source).resolve();dst=pathlib.Path(output).resolve();exe=pathlib.Path(python).resolve()
    script=root/'scripts'/'inference.py'
    if not src.exists() or dst.exists() or not exe.is_file() or not script.is_file():raise ValueError('Invalid input, interpreter, output or checkout')
    subprocess.run([str(exe),str(script),'--input',str(src),'--output',str(dst),'--save-masks','--save-video','--chunk-size',str(chunk)],cwd=root,check=True)
    frames=dst/'frames';masks=dst/'masks'
    if not frames.is_dir() or not masks.is_dir() or not list(frames.glob('*.png')):raise RuntimeError('Missing expected DART output')
    report={'engine':'DART','revision':revision,'monochrome':True,'frames':len(list(frames.glob('*.png'))),'masks':len(list(masks.glob('*.png'))),'validated':False}
    (dst/'videorestore-manifest.json').write_text(json.dumps(report,indent=2));return report
