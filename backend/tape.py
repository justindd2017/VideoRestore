"""Conservative analog-tape tools on decoded progressive frames or explicitly separated fields."""
import re,subprocess,numpy as np,cv2
from temporal import gray
def field_report(source,frames=500):
    if not 10<=frames<=10000:raise ValueError('Invalid sample length')
    p=subprocess.run(['ffmpeg','-hide_banner','-nostdin','-i',str(source),'-an','-vf','idet','-frames:v',str(frames),'-f','null','-'],capture_output=True,text=True,check=True)
    matches=re.findall(r'Multi frame detection:\s*TFF:\s*(\d+)\s*BFF:\s*(\d+)\s*Progressive:\s*(\d+)\s*Undetermined:\s*(\d+)',p.stderr)
    if not matches:raise RuntimeError('No idet output')
    counts=dict(zip(('tff','bff','progressive','undetermined'),map(int,matches[-1])))
    best=max(('tff','bff','progressive'),key=counts.get);total=sum(counts.values())
    return {'counts':counts,'suggestion':best if total and counts[best]/total>=.8 else 'uncertain','requires_review':True}
def chroma_shift(frame,dx=0,dy=0,strength=1):
    if max(abs(dx),abs(dy))>16 or not 0<=strength<=1:raise ValueError('Invalid shift')
    x=frame.copy();rgb=x[:,:,:3];valid=np.all((rgb>=0)&(rgb<=1),axis=2)&(x[:,:,3]>=.999)
    ycc=cv2.cvtColor(rgb,cv2.COLOR_RGB2YCrCb);h,w=rgb.shape[:2];m=np.float32([[1,0,dx],[0,1,dy]])
    for c in (1,2):
        shifted=cv2.warpAffine(ycc[:,:,c],m,(w,h),borderMode=cv2.BORDER_REPLICATE)
        ycc[:,:,c]=(1-strength)*ycc[:,:,c]+strength*shifted
    out=np.clip(cv2.cvtColor(ycc,cv2.COLOR_YCrCb2RGB),0,1);rgb[valid]=out[valid];return x
def dropout_mask(frame,reference,threshold=.22,min_run=12):
    # Candidate horizontal anomalies relative to a verified aligned clean reference.
    if frame.shape!=reference.shape or min_run<2 or min_run>frame.shape[1]:raise ValueError('Invalid reference or run')
    d=np.max(np.abs(frame[:,:,:3]-reference[:,:,:3]),axis=2)
    m=(d>threshold).astype(np.uint8)
    return cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((1,min_run),np.uint8)).astype(bool)
def correct_rows(frame,reference,max_shift=8):
    # Explicit aligned same-scene reference; no cross-field mixing. Leave uncertain rows intact.
    if frame.shape!=reference.shape or not 1<=max_shift<=16 or frame.shape[1]<=2*max_shift+8:raise ValueError('Invalid reference/shift')
    a,b=gray(frame),gray(reference);out=frame.copy();w=a.shape[1];s=max_shift;shifts=np.zeros(a.shape[0],int)
    for y in range(a.shape[0]):
        target=b[y,s:w-s]
        if np.std(target)<.025:continue
        errors=[np.mean(np.abs(a[y,s+d:w-s+d]-target)) for d in range(-s,s+1)]
        best=int(np.argmin(errors));d=best-s
        if d and errors[best]<.65*errors[s] and errors[best]<.08:
            out[y,s:w-s]=frame[y,s+d:w-s+d];shifts[y]=d
    return out,shifts
