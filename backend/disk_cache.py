"""Content-addressed lossless NumPy cache with integrity checks and a size ceiling."""
import hashlib,json,pathlib,os,tempfile,time
import numpy as np
class DiskCache:
    def __init__(self,directory,max_bytes=8*1024**3):
        self.root=pathlib.Path(directory);self.root.mkdir(parents=True,exist_ok=True);self.max_bytes=int(max_bytes)
        if self.max_bytes<=0: raise ValueError('Invalid cache budget')
    def key(self,frames,parameters):
        x=np.ascontiguousarray(frames)
        h=hashlib.sha256(json.dumps({'schema':1,'shape':x.shape,'dtype':str(x.dtype),'params':parameters},sort_keys=True).encode());h.update(memoryview(x).cast('B'));return h.hexdigest()
    def _path(self,key):
        if len(key)!=64 or any(c not in '0123456789abcdef' for c in key):raise ValueError('Bad key')
        return self.root/(key+'.npz')
    def get(self,key):
        p=self._path(key)
        try:
            with np.load(p,allow_pickle=False) as z:
                arr=z['array'];digest=str(z['digest'].item())
            if hashlib.sha256(np.ascontiguousarray(arr).tobytes()).hexdigest()!=digest:return None
            os.utime(p,None);return arr
        except (OSError,ValueError,KeyError):return None
    def put(self,key,array):
        p=self._path(key)
        if array.nbytes>self.max_bytes:return False
        with tempfile.NamedTemporaryFile(dir=self.root,suffix='.npz',delete=False) as f:temp=pathlib.Path(f.name)
        try:
            np.savez(temp,array=array,digest=hashlib.sha256(np.ascontiguousarray(array).tobytes()).hexdigest())
            if temp.stat().st_size>self.max_bytes:return False
            os.replace(temp,p)
            files=sorted(self.root.glob('*.npz'),key=lambda x:x.stat().st_mtime);total=sum(x.stat().st_size for x in files)
            for x in files:
                if total<=self.max_bytes:break
                total-=x.stat().st_size;x.unlink()
            return p.exists()
        finally:temp.unlink(missing_ok=True)
