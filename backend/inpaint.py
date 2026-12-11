"""Opt-in masked ProPainter inference; only composite selected pixels into source float32."""
import pathlib,subprocess,tempfile,numpy as np,cv2
from model_runner import verified_checkout
from temporal import validate,recover
def composite(source,generated,masks,strength=1):
    validate(source)
    if generated.shape!=source.shape[:3]+(3,) or not np.isfinite(generated).all() or masks.shape!=source.shape[:3] or masks.dtype!=np.bool_ or not 0<=strength<=1:raise ValueError('Invalid generated RGB/masks/strength')
    out=source.copy();rgb=out[:,:,:,:3]
    good=masks&(source[:,:,:,3]>=.999)&np.all((rgb>=0)&(rgb<=1),axis=3)
    rgb[good]=(1-strength)*rgb[good]+strength*np.clip(generated[good],0,1)
    return out
def propainter(frames,masks,root,revision,python,*,confirm=False,fp16=True,subvideo=24):
    if not confirm:raise ValueError('Explicit opt-in to generated repair and license review required')
    validate(frames)
    if masks.shape!=frames.shape[:3] or masks.dtype!=np.bool_ or not 8<=subvideo<=80:raise ValueError('Invalid masks/window')
    if np.any((frames[:,:,:,:3]<0)|(frames[:,:,:,:3]>1)) or np.any(frames[:,:,:,3]<.999):raise ValueError('Use opaque normalized display-referred material')
    if not masks.any():return frames.copy(),np.zeros_like(masks)
    root=verified_checkout(root,revision);exe=pathlib.Path(python).resolve();script=root/'inference_propainter.py'
    if not exe.is_file() or not script.is_file():raise ValueError('Missing interpreter or script')
    # First prefer actual recorded details. The model sees only remaining masked areas.
    observed,repaired=recover(frames,masks);remaining=masks&~repaired
    if not remaining.any():return observed,remaining
    with tempfile.TemporaryDirectory(prefix='videorestore_') as work:
        d=pathlib.Path(work);images=d/'input';maskdir=d/'masks';output=d/'out';images.mkdir();maskdir.mkdir()
        for i,(f,m) in enumerate(zip(observed,remaining)):
            rgb=np.rint(np.clip(f[:,:,:3],0,1)*255).astype(np.uint8)
            if not cv2.imwrite(str(images/f'{i:06}.png'),rgb[:,:,::-1]) or not cv2.imwrite(str(maskdir/f'{i:06}.png'),m.astype(np.uint8)*255):raise OSError('PNG staging failed')
        cmd=[str(exe),str(script),'--video',str(images),'--mask',str(maskdir),'--output',str(output),'--save_frames','--mask_dilation','0','--subvideo_length',str(subvideo)]
        if fp16:cmd.append('--fp16')
        subprocess.run(cmd,cwd=root,check=True)
        paths=sorted((output/'input'/'frames').glob('*.png'))
        if len(paths)!=len(frames):raise RuntimeError('Unexpected output frame count')
        result=[]
        for path in paths:
            im=cv2.imread(str(path),cv2.IMREAD_COLOR)
            if im is None or im.shape!=frames.shape[1:3]+(3,):raise RuntimeError('Unexpected output geometry')
            result.append(im[:,:,::-1].astype(np.float32)/255)
        return composite(observed,np.stack(result),remaining),remaining
