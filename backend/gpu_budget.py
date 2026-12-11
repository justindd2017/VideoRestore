"""Cooperative local GPU admission control for VideoRestore workers only."""
import contextlib,subprocess,threading
def inventory():
    r=subprocess.run(['nvidia-smi','--query-gpu=index,memory.total,memory.free','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
    return [{'index':int(i),'total_mib':int(t),'free_mib':int(f)} for i,t,f in (map(str.strip,line.split(',')) for line in r.stdout.splitlines() if line.strip())]
class GPUAdmission:
    def __init__(self,index=0,reserve_mib=4096,probe=inventory):
        if index<0 or reserve_mib<0:raise ValueError('Invalid GPU budget')
        self.index=index;self.reserve=reserve_mib;self.probe=probe;self._lock=threading.Lock()
    @contextlib.contextmanager
    def acquire(self,required_mib,*,timeout=30):
        if required_mib<=0:raise ValueError('Positive memory estimate required')
        if not self._lock.acquire(timeout=timeout):raise TimeoutError('GPU worker busy')
        try:
            gpu=next((g for g in self.probe() if g['index']==self.index),None)
            if not gpu or gpu['free_mib']<required_mib+self.reserve:raise MemoryError('Insufficient available VRAM; unload other models or use smaller chunks')
            yield gpu
        finally:self._lock.release()
