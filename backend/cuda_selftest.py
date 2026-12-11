"""Driver and actual CUDA restoration kernel probe, before enabling GPU backend."""
import ctypes
import json
from pathlib import Path
import sys
import traceback

def driver_info():
    if sys.platform!='win32':
        raise RuntimeError('Windows NVIDIA driver probe only')
    dll=ctypes.WinDLL('nvcuda.dll',winmode=0x800)
    status=dll.cuInit(0)
    if status:raise RuntimeError(f'cuInit returned {status}')
    count=ctypes.c_int()
    status=dll.cuDeviceGetCount(ctypes.byref(count))
    if status or count.value<1:raise RuntimeError(f'cuDeviceGetCount={status}, count={count.value}')
    version=ctypes.c_int()
    status=dll.cuDriverGetVersion(ctypes.byref(version))
    if status:raise RuntimeError(f'cuDriverGetVersion={status}')
    return {'devices':count.value,'driver_api_version':version.value}

def selftest():
    import cupy as cp
    from cupyx.scipy.ndimage import median_filter
    from cuda.pathfinder import find_nvidia_header_directory
    # Check the actual runtime environment rather than a staging directory.
    print('CUDA Python:',sys.executable,flush=True)
    print('CUDA headers:',find_nvidia_header_directory('cudart'),flush=True)
    cp.show_config()
    a=cp.ones((3,3),dtype=cp.float32)
    assert float(median_filter(a,size=3).sum().get())==9.
    from server import health
    assert health()['protocol']==2
    print('CUDA kernel and backend self-test passed',flush=True)

if __name__=='__main__':
    try:
        if '--driver-only' in sys.argv:
            print(json.dumps(driver_info()),flush=True)
        else:
            selftest()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
