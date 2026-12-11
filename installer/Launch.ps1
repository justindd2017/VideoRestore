$ErrorActionPreference='Stop'
$version=(Get-Content (Join-Path $PSScriptRoot 'current.txt') -Raw).Trim()
if ($version -notmatch '^[0-9]+\.[0-9]+\.[0-9]+(?:-rc\.[0-9]+)?$') {throw 'Invalid version pointer'}
$dir=Join-Path (Join-Path $PSScriptRoot 'versions') $version
$python=Join-Path $dir 'venv\Scripts\python.exe'
$cache=Join-Path $env:LOCALAPPDATA 'VideoRestore'
New-Item -ItemType Directory -Force -Path $cache | Out-Null
$env:VIDEORESTORE_PLAN_DIR=Join-Path $cache 'plans'
Set-Location $cache
& $python -m uvicorn server:app --app-dir (Join-Path $dir 'backend') --host 127.0.0.1 --port 8765 --workers 1 --no-use-colors
if ($LASTEXITCODE) {throw 'Backend exited with an error; check port 8765 and logs.'}
