"""Offline audio analysis and conservative repair. Preserve sources and channel count."""
import pathlib,subprocess,wave,numpy as np
from media_tools import probe
def read_pcm(path):
    with wave.open(str(path),'rb') as w:
        n=w.getnframes();rate=w.getframerate();ch=w.getnchannels();width=w.getsampwidth()
        if width not in (2,3,4):raise ValueError('Use signed PCM 16/24/32-bit WAV')
        data=w.readframes(n)
    if width==2:x=np.frombuffer(data,'<i2').astype(np.float64)/32768
    elif width==4:x=np.frombuffer(data,'<i4').astype(np.float64)/2147483648
    else:
        b=np.frombuffer(data,np.uint8).reshape(-1,3).astype(np.int32);v=b[:,0]|(b[:,1]<<8)|(b[:,2]<<16);v=(v^0x800000)-0x800000;x=v.astype(np.float64)/8388608
    return rate,x.reshape(-1,ch)
def silence_candidates(samples,rate,threshold_db=-75,min_ms=80):
    if samples.ndim!=2 or rate<=0 or not 1<=min_ms<=10000:raise ValueError('Invalid audio')
    block=max(1,rate//100);n=len(samples)//block
    if n==0:return []
    rms=np.sqrt(np.mean(samples[:n*block].reshape(n,block,-1)**2,axis=(1,2)))
    silent=rms<10**(threshold_db/20);edges=np.flatnonzero(np.diff(np.r_[False,silent,False].astype(np.int8)))
    return [{'start_s':a*block/rate,'end_s':b*block/rate} for a,b in zip(edges[::2],edges[1::2]) if (b-a)*block/rate>=min_ms/1000]
def sync_report(source):
    streams=probe(source).get('streams',[])
    v=next((s for s in streams if s.get('codec_type')=='video'),None);a=next((s for s in streams if s.get('codec_type')=='audio'),None)
    if not v or not a:return {'status':'missing_stream','requires_review':True}
    def f(x):
        try:return float(x)
        except (TypeError,ValueError):return None
    vs,au,vd,ad=map(f,(v.get('start_time'),a.get('start_time'),v.get('duration'),a.get('duration')))
    return {'audio_minus_video_start_s':None if None in (vs,au) else au-vs,'audio_minus_video_duration_s':None if None in (vd,ad) else ad-vd,'requires_review':True}
def offset_wav(source,output,seconds):
    src=pathlib.Path(source);dst=pathlib.Path(output)
    if not src.is_file() or dst.exists() or dst.suffix.lower()!='.wav' or abs(seconds)>30 or not np.isfinite(seconds):raise ValueError('Use new WAV and explicit bounded offset')
    # Positive offset delays audio; negative trims its beginning. No automatic drift correction.
    filt=f'adelay={round(seconds*1000)}:all=1' if seconds>=0 else f'atrim=start={-seconds},asetpts=PTS-STARTPTS'
    subprocess.run(['ffmpeg','-nostdin','-n','-i',str(src),'-map','0:a:0','-af',filt,'-c:a','pcm_s24le',str(dst)],check=True)
