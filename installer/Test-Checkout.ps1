param([Parameter(Mandatory=$true)][string]$BuildId)
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$v=(Get-Content (Join-Path $root 'VERSION') -Raw).Trim()
$expected=$v+'-dev.'+$BuildId.Substring(0,12)
$test=Join-Path $env:RUNNER_TEMP ('VideoRestore-checkout-'+[Guid]::NewGuid().ToString('N'))
$checkout=Join-Path $test 'checkout'
$installed=Join-Path $test 'installed'
try {
  New-Item -ItemType Directory -Force -Path (Join-Path $checkout 'installer'),(Join-Path $checkout 'dev-package'),$installed | Out-Null
  Copy-Item -LiteralPath (Join-Path $root 'VERSION') -Destination $checkout
  foreach ($name in @('Install.ps1','Launch.ps1')) {Copy-Item -LiteralPath (Join-Path (Join-Path $root 'installer') $name) -Destination (Join-Path $checkout 'installer')}
  & git -C $checkout init --object-format=sha256
  if ($LASTEXITCODE) {throw 'Test git init failed'}
  & git -C $checkout add VERSION installer
  if ($LASTEXITCODE) {throw 'Test git add failed'}
  & git -C $checkout -c user.name=CI -c user.email=ci@example.invalid commit -m 'Test checkout'
  if ($LASTEXITCODE) {throw 'Test git commit failed'}
  $assets=Join-Path $checkout 'dev-package'
  $asset="VideoRestore-$v-Windows-x64.zip"
  Copy-Item -LiteralPath (Join-Path (Join-Path $root 'release') $asset) -Destination $assets
  Copy-Item -LiteralPath (Join-Path (Join-Path $root 'release') "$asset.sha256") -Destination $assets
  Set-Content -LiteralPath (Join-Path $assets 'SOURCE_COMMIT') -Value $BuildId -Encoding ascii
  & git -C $checkout ls-tree HEAD | Set-Content -LiteralPath (Join-Path $assets 'SOURCE_TREE') -Encoding ascii
  if ($LASTEXITCODE) {throw 'Test tree manifest failed'}
  $pointer=Join-Path $installed 'current.txt'
  Set-Content -LiteralPath $pointer -Value '1.1.0-rc.4' -Encoding ascii
  $blocked=$false
  try {& (Join-Path $checkout 'installer\Launch.ps1') -Root $installed -CheckOnly}
  catch {if ($_.Exception.Message -notlike '*does not match checkout*') {throw};$blocked=$true}
  if (!$blocked) {throw 'Stale launcher check did not fail'}
  & (Join-Path $checkout 'installer\Install.ps1') -Root $installed -BackendOnly
  if ((Get-Content -LiteralPath $pointer -Raw).Trim() -cne $expected) {throw 'Checkout installer failed to activate the expected build'}
  & (Join-Path $checkout 'installer\Launch.ps1') -Root $installed -CheckOnly
  $dir=Join-Path (Join-Path $installed 'versions') $expected
  Push-Location (Join-Path $dir 'backend')
  try {
    & (Join-Path $dir 'venv\Scripts\python.exe') -c "from server import health,app; assert health()['build_id']=='$BuildId'; assert '/gpu' in [r.path for r in app.routes]"
    if ($LASTEXITCODE) {throw 'Installed backend identity or GPU endpoint missing'}
  } finally {Pop-Location}
  Write-Host 'Checkout installer and launcher stale-version regression tests passed.'
} finally {
  if (Test-Path -LiteralPath $test) {Remove-Item -LiteralPath $test -Recurse -Force}
}
