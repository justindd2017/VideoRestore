# Optional example; requires VapourSynth, FFMS2, vsjetpack's QTGMC dependencies.
# vspipe -c y4m -a source=input.mkv -a tff=1 qtgmc.vpy - | ffmpeg -i - -c:v ffv1 out.mkv
# Use only on correctly identified interlaced video; separately mux original audio.
import vapoursynth as vs
from vsdeinterlace import QTGMC
core=vs.core
src=core.ffms2.Source(source=source)
if tff not in ('0','1'): raise ValueError('Specify tff=0 or 1 after verifying field order')
QTGMC(src,TFF=(tff=='1')).set_output()
