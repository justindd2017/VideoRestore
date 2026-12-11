param([switch]$Uninstall,[switch]$Rollback,[switch]$BackendOnly,
  [string]$Root=(Join-Path $env:ProgramData 'VideoRestore'),
  [string]$OfxDestination=(Join-Path $env:CommonProgramFiles 'OFX\Plugins'))
$ErrorActionPreference='Stop'
if ($Uninstall -and $Rollback) {throw 'Choose one action'}
$principal=[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if (!$BackendOnly -and !$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  function Quote-PS([string]$s) {return "'" + $s.Replace("'","''") + "'"}
  $command='& '+(Quote-PS $PSCommandPath)+' -Root '+(Quote-PS $Root)+' -OfxDestination '+(Quote-PS $OfxDestination)
  if ($Uninstall) {$command+=' -Uninstall'}
  if ($Rollback) {$command+=' -Rollback'}
  $command+='; if (!$?) {exit 1}'
  $encoded=[Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($command))
  Write-Host 'Requesting administrator permissions for OFX installation.'
  $child=Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-EncodedCommand',$encoded) -Wait -PassThru
  if ($child.ExitCode -ne 0) {throw "Elevated installer exited with code $($child.ExitCode)."}
  return
}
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
function Test-Python([string]$exe,[string[]]$prefix=@()) {
  if (!$exe) {return $null}
  try {
    $out=& $exe @prefix -c "import sys,sysconfig; assert sys.version_info[:2]==(3,12) and sysconfig.get_platform().lower()=='win-amd64'; print(sys.executable)" 2>$null
    if ($LASTEXITCODE -eq 0 -and $out) {
      $path=[string]($out | Select-Object -Last 1)
      if (Test-Path -LiteralPath $path -PathType Leaf) {return $path}
    }
  } catch { }
  return $null
}
function Find-Python {
  $candidates=@()
  foreach ($key in @('HKLM:\SOFTWARE\Python\PythonCore\3.12\InstallPath','HKCU:\SOFTWARE\Python\PythonCore\3.12\InstallPath')) {
    $item=Get-Item -LiteralPath $key -ErrorAction SilentlyContinue
    if ($item) {
      $path=$item.GetValue('ExecutablePath')
      if (!$path -and $item.GetValue('')) {$path=Join-Path ($item.GetValue('')) 'python.exe'}
      if ($path) {$candidates+=$path}
    }
  }
  $candidates+=Join-Path $env:ProgramFiles 'Python312\python.exe'
  if ($env:LOCALAPPDATA) {$candidates+=Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'}
  foreach ($name in @('python.exe','python3.12.exe')) {
    $candidates+=@(Get-Command $name -CommandType Application -All -ErrorAction SilentlyContinue | ForEach-Object {$_.Source})
  }
  foreach ($candidate in ($candidates | Select-Object -Unique)) {
    if (!$candidate -or !(Test-Path -LiteralPath $candidate -PathType Leaf) -or $candidate -like '*\Microsoft\WindowsApps\*') {continue}
    $valid=Test-Python $candidate
    if ($valid) {return $valid}
  }
  foreach ($name in @('py.exe','pymanager.exe')) {
    $launcher=Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($launcher) {
      $valid=Test-Python $launcher.Source @('-3.12')
      if ($valid) {return $valid}
    }
  }
  return $null
}
function Ensure-Python {
  $python=Find-Python
  if ($python) {Write-Host "Python 3.12 x64 already available: $python";return $python}
  if ($BackendOnly) {throw 'CI requires preinstalled Python 3.12 x64; automatic download disabled in backend-only mode.'}
  Write-Host 'Python 3.12 x64 is missing; installing the prerequisite.'
  # Prefer the official Python install manager when present; the older py launcher
  # cannot install runtimes. Fall back to the official Python WinGet package.
  foreach ($name in @('pymanager.exe','py.exe')) {
    $manager=Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (!$manager) {continue}
    try {
      & $manager.Source install 3.12 | Out-Host
      if ($LASTEXITCODE -eq 0) {
        $python=Find-Python
        if ($python) {return $python}
      }
    } catch {Write-Warning "Python install manager unavailable: $($_.Exception.Message)"}
  }
  $winget=Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($winget) {
    & $winget.Source install --id Python.Python.3.12 --exact --source winget --scope machine --architecture x64 --accept-package-agreements --accept-source-agreements --disable-interactivity | Out-Host
    $python=Find-Python
    if ($python) {return $python}
  }
  throw 'Automatic Python 3.12 x64 installation failed. Check internet access, Python Install Manager or WinGet availability, then rerun this installer.'
}
function Test-InstalledBackend([string]$Dir) {
  $exe=Join-Path $Dir 'venv\Scripts\python.exe'
  $backend=Join-Path $Dir 'backend'
  if (!(Test-Path -LiteralPath $exe -PathType Leaf) -or !(Test-Path -LiteralPath $backend -PathType Container)) {return $false}
  if (!(Test-Python $exe)) {return $false}
  Push-Location $backend
  try {
    & $exe -c "from server import health; assert health()['protocol']==2" 2>$null | Out-Null
    return ($LASTEXITCODE -eq 0)
  } catch {return $false} finally {Pop-Location}
}
function Test-SameFile([string]$A,[string]$B) {
  if (!(Test-Path -LiteralPath $A -PathType Leaf) -or !(Test-Path -LiteralPath $B -PathType Leaf)) {return $false}
  return ((Get-FileHash -LiteralPath $A -Algorithm SHA256).Hash -eq (Get-FileHash -LiteralPath $B -Algorithm SHA256).Hash)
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
$dir=Join-Path $versions $version
$old=Read-Pointer $current
$relativePlugin='dist\UniversalRestore.ofx.bundle\Contents\Win64\UniversalRestore.ofx'
$packagePlugin=Join-Path $package $relativePlugin
$installedPlugin=Join-Path $OfxDestination 'UniversalRestore.ofx.bundle\Contents\Win64\UniversalRestore.ofx'
$versionFile=Join-Path $dir 'VERSION'
$packageMatches=(Test-SameFile $versionFile (Join-Path $package 'VERSION')) -and (Test-SameFile (Join-Path $dir $relativePlugin) $packagePlugin) -and (Test-SameFile (Join-Path $dir 'backend\server.py') (Join-Path $package 'backend\server.py'))
if ($packageMatches -and (Test-InstalledBackend $dir)) {
  Write-Host "VideoRestore $version backend is already installed; skipping Python and dependency installation."
  if (!(Test-SameFile (Join-Path $Root 'Launch.ps1') (Join-Path $package 'Launch.ps1'))) {
    Copy-Item -LiteralPath (Join-Path $package 'Launch.ps1') -Destination (Join-Path $Root 'Launch.ps1') -Force
  }
  if ($old -eq $version -and ($BackendOnly -or (Test-SameFile $installedPlugin $packagePlugin))) {
    Write-Host "VideoRestore $version is already installed and active. Nothing to reinstall."
    return
  }
  Select-Version $version
  if ($old -and $old -ne $version) {Set-Content -LiteralPath $previous -Value $old -Encoding ascii}
  Write-Host "Activated existing VideoRestore $version."
  return
}
# Check prerequisites and package contents BEFORE changing installation directories.
foreach($name in @('backend','presets','dist','VERSION','models.example.json','docs','README.md','wheelhouse','Launch.ps1')){
  if (!(Test-Path -LiteralPath (Join-Path $package $name))) {throw "Package is incomplete: $name"}
}
if (!(Test-Path -LiteralPath $packagePlugin -PathType Leaf)) {throw 'Package OFX binary missing.'}
$python=Ensure-Python
New-Item -ItemType Directory -Force -Path $versions | Out-Null
$preserved=$null
if (Test-Path -LiteralPath $dir) {
  $preserved=Join-Path $versions ($version+'-incomplete-'+[Guid]::NewGuid().ToString('N'))
  Move-Item -LiteralPath $dir -Destination $preserved
  Write-Host "Preserved interrupted installation: $preserved"
}
$activated=$false
try {
  New-Item -ItemType Directory -Path $dir | Out-Null
  foreach ($name in @('backend','presets','dist','VERSION','models.example.json','docs','README.md')) {
    Copy-Item -LiteralPath (Join-Path $package $name) -Destination $dir -Recurse
  }
  & $python -m venv (Join-Path $dir 'venv')
  if ($LASTEXITCODE) {throw 'Virtual environment creation failed'}
  $exe=Join-Path $dir 'venv\Scripts\python.exe'
  & $exe -m pip install --no-index --find-links (Join-Path $package 'wheelhouse') -r (Join-Path $dir 'backend\requirements.txt')
  if ($LASTEXITCODE) {throw 'Offline dependency installation failed'}
  if (!(Test-InstalledBackend $dir)) {throw 'Backend import smoke test failed'}
  Copy-Item -LiteralPath (Join-Path $package 'Launch.ps1') -Destination (Join-Path $Root 'Launch.ps1') -Force
  Select-Version $version
  $activated=$true
  if ($old -and $old -ne $version) {Set-Content -LiteralPath $previous -Value $old -Encoding ascii}
  Write-Host "Installed VideoRestore $version. Start backend with: powershell -NoProfile -ExecutionPolicy Bypass -File $(Join-Path $Root 'Launch.ps1')"
} catch {
  if (!$activated -and $old -eq $version -and $preserved -and (Test-Path -LiteralPath $preserved)) {
    if (Test-Path -LiteralPath $dir) {Move-Item -LiteralPath $dir -Destination (Join-Path $versions ($version+'-failed-'+[Guid]::NewGuid().ToString('N')))}
    Move-Item -LiteralPath $preserved -Destination $dir
  }
  Write-Warning 'Install interrupted. Existing data is retained; rerun this installer to retry.'
  throw
}
