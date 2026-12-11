param([Parameter(Mandatory=$true)][string]$Python,[Parameter(Mandatory=$true)][string]$Cache)
$ErrorActionPreference='Stop'
# This is a normal, non-relocated venv. NVIDIA's pathfinder discovers CUDA
# libraries and headers under its actual site-packages, not a pip --target path.
# Never change the versioned CPU environment. Only a verified GPU venv is used.
$env:VIDEORESTORE_BACKEND_PYTHON=$Python
Remove-Item Env:\VIDEORESTORE_CUDA_DIR -ErrorAction SilentlyContinue
$statusFile=Join-Path $Cache 'cuda-setup.json'
$logFile=Join-Path $Cache 'cuda-setup.log'
$env:VIDEORESTORE_CUDA_STATUS=$statusFile
function Save-CudaStatus([string]$state,[string]$detail) {
  @{status=$state;detail=$detail;log=$logFile} | ConvertTo-Json -Compress | Set-Content -LiteralPath $statusFile -Encoding UTF8
  Write-Host "VR CUDA setup: $state - $detail"
}
if ($env:VIDEORESTORE_SKIP_CUDA_SETUP -eq '1') {Save-CudaStatus 'skipped' 'Disabled by environment';return}
$backend=$PSScriptRoot
$requirements=Join-Path $backend 'requirements.txt'
$reqHash=(Get-FileHash -LiteralPath $requirements -Algorithm SHA256).Hash.Substring(0,12).ToLowerInvariant()
$target=Join-Path $Cache "cuda12-cupy14.2.0-venv-$reqHash"
$gpuPython=Join-Path $target 'Scripts\python.exe'
$marker=Join-Path $target 'READY'
$lockFile=Join-Path $Cache 'cuda-setup.lock'
$lock=$null
function Invoke-Logged([string]$exe,[string[]]$arguments) {
  # Native stderr should be logged, not converted into a terminating PS5 error.
  $saved=$ErrorActionPreference
  try {
    $ErrorActionPreference='Continue'
    & $exe @arguments 2>&1 | ForEach-Object { $line=$_.ToString(); Add-Content -LiteralPath $logFile -Value $line -Encoding UTF8; Write-Host $line }
    return $LASTEXITCODE
  } finally {$ErrorActionPreference=$saved}
}
function Test-CudaKernel {
  if (!(Test-Path -LiteralPath $gpuPython -PathType Leaf)) {return $false}
  $result=Invoke-Logged $gpuPython @((Join-Path $backend 'cuda_selftest.py'))
  return ($result -eq 0)
}
try {
  # Probe the installed driver directly, independent of nvidia-smi/PATH.
  $driver=Invoke-Logged $Python @((Join-Path $backend 'cuda_selftest.py'),'--driver-only')
  if ($driver -ne 0) {Save-CudaStatus 'driver_unavailable' 'NVIDIA CUDA driver probe failed; see cuda-setup.log';return}
  $lock=[IO.File]::Open($lockFile,[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
  if ((Test-Path -LiteralPath $marker -PathType Leaf) -and (Test-CudaKernel)) {
    $env:VIDEORESTORE_BACKEND_PYTHON=$gpuPython
    Save-CudaStatus 'ready' 'Reusing verified shared CUDA virtual environment'
    return
  }
  if (Test-Path -LiteralPath $target) {
    $backup=$target+'-failed-'+[Guid]::NewGuid().ToString('N')
    Move-Item -LiteralPath $target -Destination $backup
    Write-Host "VR CUDA setup: preserved previous incomplete runtime at $backup"
  }
  Save-CudaStatus 'installing' 'Creating shared CUDA virtual environment and installing NVIDIA component wheels'
  if ((Invoke-Logged $Python @('-m','venv',$target)) -ne 0) {throw 'CUDA virtual environment creation failed'}
  # Match the CPU backend's requirements, with CuPy and its CUDA 12 components
  # installed into the actual venv site-packages in the same resolver pass.
  if ((Invoke-Logged $gpuPython @('-m','pip','install','--disable-pip-version-check','--only-binary=:all:','--retries','2','--timeout','30','-r',$requirements,'cupy-cuda12x[ctk]==14.2.0')) -ne 0) {
    throw 'CUDA dependency installation failed'
  }
  if (!(Test-CudaKernel)) {throw 'CUDA kernel or backend self-test failed'}
  Set-Content -LiteralPath $marker -Value 'cupy-cuda12x 14.2.0 verified' -Encoding ascii
  $env:VIDEORESTORE_BACKEND_PYTHON=$gpuPython
  Save-CudaStatus 'ready' 'CUDA kernel and backend import verified'
} catch {
  $env:VIDEORESTORE_BACKEND_PYTHON=$Python
  Save-CudaStatus 'failed' $_.Exception.Message
  Write-Warning 'Optional CUDA setup failed; continuing with CPU. Details in cuda-setup.log.'
} finally {
  if ($lock) {$lock.Dispose()}
}
