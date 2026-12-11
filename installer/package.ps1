param([string]$Output=(Join-Path $PSScriptRoot '..\release'),[string]$BuildId='')
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$v=(Get-Content (Join-Path $root 'VERSION') -Raw).Trim()
if ($v -notmatch '^[0-9]+\.[0-9]+\.[0-9]+(?:-rc\.[0-9]+)?$') {throw 'Invalid version'}
$Output=[IO.Path]::GetFullPath($Output)
New-Item -ItemType Directory -Force -Path $Output | Out-Null
$stage=Join-Path $Output "VideoRestore-$v-Windows-x64"
if (Test-Path -LiteralPath $stage) {throw 'Package staging directory already exists'}
New-Item -ItemType Directory -Path $stage | Out-Null
foreach($name in @('backend','presets','dist','VERSION','models.example.json','docs','README.md')){
  Copy-Item -LiteralPath (Join-Path $root $name) -Destination $stage -Recurse
}
foreach($name in @('Install.ps1','Install.cmd','Launch.ps1')){
  Copy-Item -LiteralPath (Join-Path $PSScriptRoot $name) -Destination $stage
}
$installedVersion=$v
if ($BuildId) {
  if ($BuildId -notmatch '^(?:[0-9a-f]{40}|[0-9a-f]{64})$') {throw 'Invalid build ID'}
  Set-Content -LiteralPath (Join-Path $stage 'BUILD_ID') -Value $BuildId -Encoding ascii
  $installedVersion=$v+'-dev.'+$BuildId.Substring(0,12)
}
Get-ChildItem -LiteralPath $stage -Filter '__pycache__' -Recurse -Directory | Remove-Item -Recurse -Force
$wheelhouse=Join-Path $stage 'wheelhouse'
& python -m pip download --only-binary=:all: -r (Join-Path $root 'backend\requirements.txt') -d $wheelhouse
if ($LASTEXITCODE) {throw 'Wheelhouse download failed'}
$tempRoot=if($env:RUNNER_TEMP){$env:RUNNER_TEMP}else{[IO.Path]::GetTempPath()}
$testRoot=Join-Path $tempRoot ('VideoRestore-smoke-'+[Guid]::NewGuid().ToString('N'))
try {
  # CI smoke-test installation without touching system OFX plugin directory.
  $partial=Join-Path (Join-Path $testRoot 'versions') $installedVersion
  New-Item -ItemType Directory -Force -Path $partial | Out-Null
  Set-Content (Join-Path $partial 'interrupted.txt') 'CI simulates interrupted install'
  & (Join-Path $stage 'Install.ps1') -BackendOnly -Root $testRoot
  $backups=@(Get-ChildItem (Join-Path $testRoot 'versions') -Directory -Filter "$installedVersion-incomplete-*")
  if ($backups.Count -ne 1 -or !(Test-Path (Join-Path $backups[0].FullName 'interrupted.txt'))) {throw 'Interrupted-install preservation test failed'}
  $venv=Join-Path $partial 'venv\pyvenv.cfg'
  $stamp=(Get-Item -LiteralPath $venv).LastWriteTimeUtc
  & (Join-Path $stage 'Install.ps1') -BackendOnly -Root $testRoot
  if ((Get-Item -LiteralPath $venv).LastWriteTimeUtc -ne $stamp) {throw 'Idempotency test failed: venv recreated'}
  if (@(Get-ChildItem (Join-Path $testRoot 'versions') -Directory -Filter "$installedVersion-incomplete-*").Count -ne 1) {throw 'Idempotency test failed: extra backups'}
  Write-Host 'Interrupted-install recovery and repeat-install skip tests passed.'
  # Exercise repository layout: VERSION is in the parent, not installer/.
  $sourceInstaller=Join-Path $stage 'installer'
  New-Item -ItemType Directory -Path $sourceInstaller | Out-Null
  try {
    Copy-Item -LiteralPath (Join-Path $stage 'Install.ps1') -Destination $sourceInstaller
    Copy-Item -LiteralPath (Join-Path $stage 'Launch.ps1') -Destination $sourceInstaller
    & (Join-Path $sourceInstaller 'Install.ps1') -BackendOnly -Root $testRoot
    if ((Get-Item -LiteralPath $venv).LastWriteTimeUtc -ne $stamp) {throw 'Source-layout retry recreated venv'}
    Write-Host 'Source-layout installer test passed.'
  } finally {Remove-Item -LiteralPath $sourceInstaller -Recurse -Force}

} finally {if(Test-Path -LiteralPath $testRoot){Remove-Item -LiteralPath $testRoot -Recurse -Force}}
$zip=Join-Path $Output "VideoRestore-$v-Windows-x64.zip"
if (Test-Path -LiteralPath $zip) {throw 'Output archive already exists'}
Compress-Archive -Path (Join-Path $stage '*') -DestinationPath $zip
$sum=(Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash.ToLowerInvariant()
Set-Content -LiteralPath "$zip.sha256" -Value "$sum  $([IO.Path]::GetFileName($zip))" -Encoding ascii
Write-Host "Packaged $zip"
