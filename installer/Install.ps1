param([switch]$Uninstall,[switch]$Rollback,[switch]$BackendOnly,
  [string]$Root=(Join-Path $env:ProgramData 'VideoRestore'),
  [string]$OfxDestination=(Join-Path $env:CommonProgramFiles 'OFX\Plugins'))
$ErrorActionPreference='Stop'
if ($Uninstall -and $Rollback) {throw 'Choose one action'}
$principal=[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if (!$BackendOnly -and !$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {throw 'Run the installer in an elevated PowerShell window.'}
if (Get-Process Resolve,Fusion -ErrorAction SilentlyContinue) {throw 'Close Resolve and Fusion first.'}
$package=$PSScriptRoot
$version=(Get-Content (Join-Path $package 'VERSION') -Raw).Trim()
if ($version -notmatch '^[0-9]+\.[0-9]+\.[0-9]+(?:-rc\.[0-9]+)?$') {throw 'Invalid package version'}
$Root=[IO.Path]::GetFullPath($Root)
$versions=Join-Path $Root 'versions'
$current=Join-Path $Root 'current.txt'
$previous=Join-Path $Root 'previous.txt'
function Read-Pointer($Path) {
  if (!(Test-Path -LiteralPath $Path)) {return $null}
  $v=(Get-Content -LiteralPath $Path -Raw).Trim()
  if ($v -notmatch '^[0-9]+\.[0-9]+\.[0-9]+(?:-rc\.[0-9]+)?$') {throw 'Invalid installed version pointer'}
  return $v
}
function Select-Version($v) {
  $dir=Join-Path $versions $v
  if (!(Test-Path -LiteralPath (Join-Path $dir 'venv\Scripts\python.exe'))) {throw 'Selected backend installation missing'}
  $bundle=Join-Path $dir 'dist\UniversalRestore.ofx.bundle'
  if (!$BackendOnly) {
    $plugin=Join-Path $bundle 'Contents\Win64\UniversalRestore.ofx'
    if (!(Test-Path -LiteralPath $plugin -PathType Leaf)) {throw 'Selected OFX binary missing'}
    New-Item -ItemType Directory -Force -Path $OfxDestination | Out-Null
    $dest=Join-Path $OfxDestination 'UniversalRestore.ofx.bundle'
    $stage=Join-Path $OfxDestination ('VideoRestore-stage-'+[Guid]::NewGuid().ToString('N'))
    $backup=Join-Path $Root ('ofx-backup-'+[Guid]::NewGuid().ToString('N'))
    Copy-Item -LiteralPath $bundle -Destination $stage -Recurse
    $oldMoved=$false;$newMoved=$false
    try {
      if (Test-Path -LiteralPath $dest) {Move-Item -LiteralPath $dest -Destination $backup;$oldMoved=$true}
      Move-Item -LiteralPath $stage -Destination $dest;$newMoved=$true
      Set-Content -LiteralPath $current -Value $v -Encoding ascii
    } catch {
      if ($newMoved -and (Test-Path -LiteralPath $dest)) {Remove-Item -LiteralPath $dest -Recurse -Force}
      if ($oldMoved -and (Test-Path -LiteralPath $backup)) {Move-Item -LiteralPath $backup -Destination $dest}
      throw
    } finally {
      if (Test-Path -LiteralPath $stage) {Remove-Item -LiteralPath $stage -Recurse -Force}
    }
  } else {Set-Content -LiteralPath $current -Value $v -Encoding ascii}
}
if ($Uninstall) {
  if ($BackendOnly) {throw 'Backend-only installation is intended for CI, not uninstall.'}
  $dest=Join-Path $OfxDestination 'UniversalRestore.ofx.bundle'
  if (Test-Path -LiteralPath $dest) {
    $saved=Join-Path $Root ('uninstalled-ofx-'+[Guid]::NewGuid().ToString('N'))
    Move-Item -LiteralPath $dest -Destination $saved
  }
  if (Test-Path -LiteralPath $current) {Remove-Item -LiteralPath $current}
  Write-Host 'OFX disabled; backend versions, backups and user cache retained.'
  return
}
if ($Rollback) {
  $old=Read-Pointer $current;$v=Read-Pointer $previous
  if (!$v) {throw 'No prior unified installation to restore'}
  Select-Version $v
  if ($old) {Set-Content -LiteralPath $previous -Value $old -Encoding ascii}
  else {Remove-Item -LiteralPath $previous -ErrorAction SilentlyContinue}
  Write-Host "Restored version $v"
  return
}
New-Item -ItemType Directory -Force -Path $versions | Out-Null
$dir=Join-Path $versions $version
if (Test-Path -LiteralPath $dir) {throw 'This version directory already exists. Use a different release or remove the incomplete version after inspection.'}
$old=Read-Pointer $current
New-Item -ItemType Directory -Path $dir | Out-Null
try {
  foreach ($name in @('backend','presets','dist','VERSION','models.example.json','docs','README.md')) {
    Copy-Item -LiteralPath (Join-Path $package $name) -Destination $dir -Recurse
  }
  # Python 3.12 x64 must be installed separately; dependencies are bundled wheels.
  & py -3.12 -c "import sys,struct; assert sys.version_info[:2]==(3,12) and struct.calcsize('P')==8"
  if ($LASTEXITCODE) {throw 'Python 3.12 x64 with the py launcher is required.'}
  & py -3.12 -m venv (Join-Path $dir 'venv')
  if ($LASTEXITCODE) {throw 'Virtual environment creation failed'}
  $exe=Join-Path $dir 'venv\Scripts\python.exe'
  & $exe -m pip install --no-index --find-links (Join-Path $package 'wheelhouse') -r (Join-Path $dir 'backend\requirements.txt')
  if ($LASTEXITCODE) {throw 'Offline dependency installation failed'}
  Push-Location (Join-Path $dir 'backend')
  try {& $exe -c "from server import health; assert health()['protocol']==2";if ($LASTEXITCODE) {throw 'Backend import smoke test failed'}}
  finally {Pop-Location}
  Copy-Item -LiteralPath (Join-Path $package 'Launch.ps1') -Destination (Join-Path $Root 'Launch.ps1') -Force
  Select-Version $version
  if ($old) {Set-Content -LiteralPath $previous -Value $old -Encoding ascii}
  Write-Host "Installed VideoRestore $version. Start backend with: powershell -NoProfile -ExecutionPolicy Bypass -File $(Join-Path $Root 'Launch.ps1')"
} catch {
  Write-Warning "Install interrupted. Inspect $dir before retry; prior version is retained where possible."
  throw
}
