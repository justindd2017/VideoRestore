param([Parameter(Mandatory=$true)][string]$Python,[Parameter(Mandatory=$true)][string]$Cache)
$ErrorActionPreference='Stop'
# User-level, shared across development builds. Never modify the base venv.
# A missing/incompatible driver or failed optional dependency install must not
# prevent the existing CPU backend from starting.
if ($env:VIDEORESTORE_SKIP_CUDA_SETUP -eq '1') {return}
$smi=Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue | Select-Object -First 1
if (!$smi) {
  $candidate=Join-Path $env:ProgramFiles 'NVIDIA Corporation\NVSMI\nvidia-smi.exe'
  if (Test-Path -LiteralPath $candidate) {$smi=Get-Item -LiteralPath $candidate}
}
if (!$smi) {Write-Host 'VR CUDA setup: NVIDIA driver not detected; CPU remains available.';return}
try {
  $probe=& $smi.Source --query-gpu=name --format=csv,noheader 2>$null
  if ($LASTEXITCODE -ne 0 -or !$probe) {throw 'NVIDIA driver probe failed'}
} catch {
  # FileInfo from the legacy NVIDIA path has FullName instead of Source.
  try {
    if (!$smi.FullName) {throw}
    $probe=& $smi.FullName --query-gpu=name --format=csv,noheader 2>$null
    if ($LASTEXITCODE -ne 0 -or !$probe) {throw 'NVIDIA driver probe failed'}
  } catch {Write-Warning 'VR CUDA setup: NVIDIA probe failed; CPU remains available.';return}
}
$target=Join-Path $Cache 'cuda12-cupy14.2.0'
$marker=Join-Path $target 'READY'
if (Test-Path -LiteralPath $marker -PathType Leaf) {
  $env:VIDEORESTORE_CUDA_DIR=$target
  Write-Host 'VR CUDA setup: reusing shared CUDA runtime.'
  return
}
$stage=$target+'-stage-'+[Guid]::NewGuid().ToString('N')
try {
  Write-Host 'VR CUDA setup: installing optional CUDA 12 runtime for NVIDIA GPU (first use only).'
  & $Python -m pip install --disable-pip-version-check --only-binary=:all: --retries 2 --timeout 30 --target $stage 'cupy-cuda12x[ctk]==14.2.0'
  if ($LASTEXITCODE -ne 0) {throw 'Optional CUDA dependency installation failed'}
  # Probe import and compile a tiny actual GPU kernel, not only driver presence.
  $env:VIDEORESTORE_CUDA_DIR=$stage
  & $Python -c "import os,sys; sys.path.append(os.environ['VIDEORESTORE_CUDA_DIR']); import cupy as cp; from cupyx.scipy.ndimage import median_filter; a=cp.ones((3,3),dtype=cp.float32); assert float(median_filter(a,size=3).sum().get())==9.; print('CUDA kernel self-test passed')"
  if ($LASTEXITCODE -ne 0) {throw 'Optional CUDA kernel self-test failed'}
  Set-Content -LiteralPath (Join-Path $stage 'READY') -Value 'cupy-cuda12x 14.2.0' -Encoding ascii
  if (Test-Path -LiteralPath $target) {Remove-Item -LiteralPath $target -Recurse -Force}
  Move-Item -LiteralPath $stage -Destination $target
  $env:VIDEORESTORE_CUDA_DIR=$target
  Write-Host 'VR CUDA setup: ready.'
} catch {
  Remove-Item Env:\VIDEORESTORE_CUDA_DIR -ErrorAction SilentlyContinue
  Write-Warning "VR CUDA setup unavailable: $($_.Exception.Message). Continuing with CPU."
} finally {
  if (Test-Path -LiteralPath $stage) {Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue}
}
