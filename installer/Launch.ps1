param([string]$Root,[switch]$CheckOnly)
$ErrorActionPreference='Stop'
if (!$Root) {
  if (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'current.txt')) {$Root=$PSScriptRoot}
  else {$Root=Join-Path $env:ProgramData 'VideoRestore'}
}
# A source-checkout launcher must not silently start an earlier installed release.
$checkout=Split-Path -Parent $PSScriptRoot
$sourceFile=Join-Path $checkout 'dev-package\SOURCE_COMMIT'
$sourceVersionFile=Join-Path $checkout 'VERSION'
$pointer=Join-Path $Root 'current.txt'
if ((Split-Path -Leaf $PSScriptRoot) -eq 'installer' -and (Test-Path -LiteralPath $sourceVersionFile -PathType Leaf)) {
  if (!(Test-Path -LiteralPath $sourceFile -PathType Leaf)) {throw 'No validated development package in checkout. Pull the completed rc5 CI build before launching.'}
  $source=(Get-Content -LiteralPath $sourceFile -Raw).Trim()
  $sourceVersion=(Get-Content -LiteralPath $sourceVersionFile -Raw).Trim()
  if ($source -notmatch '^(?:[0-9a-f]{40}|[0-9a-f]{64})$' -or $sourceVersion -notmatch '^[0-9]+\.[0-9]+\.[0-9]+(?:-rc\.[0-9]+)?$') {throw 'Invalid checkout build identity'}
  $treeFile=Join-Path $checkout 'dev-package\SOURCE_TREE'
  $actualTree=@(& git -C $checkout ls-tree HEAD)
  if ($LASTEXITCODE -ne 0) {throw 'Cannot verify checkout Git tree'}
  $actualTree=($actualTree | Where-Object {$_ -notmatch '\tdev-package$'}) -join ([string][char]10)
  $expectedTree=(Get-Content -LiteralPath $treeFile -Raw).TrimEnd([char[]]@([char]13,[char]10))
  if ($actualTree -cne ($expectedTree.Replace(([string][char]13+[char]10),[string][char]10))) {throw 'Checkout has changed since its package was built. Pull after CI finishes.'}
  & git -C $checkout diff --quiet HEAD -- . ':(exclude)dev-package'
  if ($LASTEXITCODE -ne 0) {throw 'Tracked source files differ from the CI-validated checkout.'}
  $expected=$sourceVersion+'-dev.'+$source.Substring(0,12)
  $expectedDir=Join-Path (Join-Path $Root 'versions') $expected
  $buildFile=Join-Path $expectedDir 'BUILD_ID'
  function Test-ExpectedBuild {
    return ((Test-Path -LiteralPath $pointer -PathType Leaf) -and
      ((Get-Content -LiteralPath $pointer -Raw).Trim() -ceq $expected) -and
      (Test-Path -LiteralPath $buildFile -PathType Leaf) -and
      ((Get-Content -LiteralPath $buildFile -Raw).Trim() -ceq $source) -and
      (Test-Path -LiteralPath (Join-Path $expectedDir 'venv\Scripts\python.exe') -PathType Leaf) -and
      (Test-Path -LiteralPath (Join-Path $expectedDir 'backend\server.py') -PathType Leaf))
  }
  if (!(Test-ExpectedBuild)) {
    $active=if (Test-Path -LiteralPath $pointer) {(Get-Content -LiteralPath $pointer -Raw).Trim()} else {'none'}
    if ($CheckOnly) {throw "Active build $active does not match checkout $expected"}
    Write-Host "Active build $active does not match checkout $expected. Running installer."
    & (Join-Path $PSScriptRoot 'Install.ps1') -Root $Root
    if (!(Test-ExpectedBuild)) {throw "Installation failed to activate $expected; refusing to launch $active."}
  }
}
$version=(Get-Content -LiteralPath $pointer -Raw).Trim()
if ($version -notmatch '^[0-9]+\.[0-9]+\.[0-9]+(?:-rc\.[0-9]+)?(?:-dev\.[0-9a-f]{12})?$') {throw 'Invalid version pointer'}
$dir=Join-Path (Join-Path $Root 'versions') $version
Write-Host "Launching VideoRestore $version"
$python=Join-Path $dir 'venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python -PathType Leaf)) {throw "Installed Python missing for $version"}
$backend=Join-Path $dir 'backend'
if (!(Test-Path -LiteralPath (Join-Path $backend 'server.py') -PathType Leaf)) {throw "Installed backend missing for $version"}
if ($CheckOnly) {Write-Host "Verified launch target $version";return}
$cache=Join-Path $env:LOCALAPPDATA 'VideoRestore'
New-Item -ItemType Directory -Force -Path $cache | Out-Null
$env:VIDEORESTORE_PLAN_DIR=Join-Path $cache 'plans'
$env:VIDEORESTORE_BACKEND_PYTHON=$python
$cudaSetup=Join-Path $dir 'backend\Setup-Cuda.ps1'
if (Test-Path -LiteralPath $cudaSetup) {
  try {& $cudaSetup -Python $python -Cache $cache}
  catch {Write-Warning "Optional CUDA setup failed: $($_.Exception.Message). Continuing with CPU."}
}
$backendPython=$env:VIDEORESTORE_BACKEND_PYTHON
if (!$backendPython -or !(Test-Path -LiteralPath $backendPython -PathType Leaf)) {$backendPython=$python}
Write-Host "Backend Python: $backendPython"
Set-Location $cache
& $backendPython -m uvicorn server:app --app-dir (Join-Path $dir 'backend') --host 127.0.0.1 --port 8765 --workers 1 --no-use-colors
if ($LASTEXITCODE) {throw 'Backend exited with an error; check port 8765 and logs.'}
