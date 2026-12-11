param([string]$Root)
$ErrorActionPreference='Stop'
if (!$Root) {
  if (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'current.txt')) {$Root=$PSScriptRoot}
  else {$Root=Join-Path $env:ProgramData 'VideoRestore'}
}
$version=(Get-Content (Join-Path $Root 'current.txt') -Raw).Trim()
if ($version -notmatch '^[0-9]+\.[0-9]+\.[0-9]+(?:-rc\.[0-9]+)?(?:-dev\.[0-9a-f]{12})?$') {throw 'Invalid version pointer'}
$dir=Join-Path (Join-Path $Root 'versions') $version
Write-Host "Launching VideoRestore $version"
$python=Join-Path $dir 'venv\Scripts\python.exe'
$cache=Join-Path $env:LOCALAPPDATA 'VideoRestore'
New-Item -ItemType Directory -Force -Path $cache | Out-Null
$env:VIDEORESTORE_PLAN_DIR=Join-Path $cache 'plans'
$cudaSetup=Join-Path $dir 'backend\Setup-Cuda.ps1'
if (Test-Path -LiteralPath $cudaSetup) {
  try {& $cudaSetup -Python $python -Cache $cache}
  catch {Write-Warning "Optional CUDA setup failed: $($_.Exception.Message). Continuing with CPU."}
}
Set-Location $cache
& $python -m uvicorn server:app --app-dir (Join-Path $dir 'backend') --host 127.0.0.1 --port 8765 --workers 1 --no-use-colors
if ($LASTEXITCODE) {throw 'Backend exited with an error; check port 8765 and logs.'}
