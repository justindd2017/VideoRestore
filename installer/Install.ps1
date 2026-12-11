param([switch]$Uninstall,[switch]$Rollback,[switch]$BackendOnly,
  [string]$Root=(Join-Path $env:ProgramData 'VideoRestore'),
  [string]$OfxDestination=(Join-Path $env:CommonProgramFiles 'OFX\Plugins'))
$ErrorActionPreference='Stop'
if ($Uninstall -and $Rollback) {throw 'Choose one action'}
if (Get-Process Resolve,Fusion -ErrorAction SilentlyContinue) {throw 'Close Resolve and Fusion first.'}
# Accept a release ZIP (flat layout) or the Git source tree (installer/).
$launcherScript=Join-Path $PSScriptRoot 'Launch.ps1'
$package=$PSScriptRoot
$sourceLayout=$false
if (!(Test-Path -LiteralPath (Join-Path $package 'VERSION') -PathType Leaf)) {
  $parent=Split-Path -Parent $PSScriptRoot
  if (!(Test-Path -LiteralPath (Join-Path $parent 'VERSION') -PathType Leaf)) {
    throw 'Cannot locate VERSION. Extract the full release ZIP or run installer\Install.ps1 from a complete VideoRestore source checkout.'
  }
  $package=$parent
  $sourceLayout=$true
}
$version=(Get-Content -LiteralPath (Join-Path $package 'VERSION') -Raw).Trim()
if ($version -notmatch '^[0-9]+\.[0-9]+\.[0-9]+(?:-rc\.[0-9]+)?$') {throw 'Invalid package version'}
$nativeBinary=Join-Path $package 'dist\UniversalRestore.ofx.bundle\Contents\Win64\UniversalRestore.ofx'
$localWheelhouse=Join-Path $package 'wheelhouse'
# Development builds arrive via git pull, never via a GitHub release.
# CI commits the validated ZIP, checksum and source-tree manifest into dev-package/.
if ($sourceLayout -and !$Uninstall -and !$Rollback -and ((Test-Path -LiteralPath (Join-Path $package '.git')) -or !(Test-Path -LiteralPath $nativeBinary -PathType Leaf) -or !(Test-Path -LiteralPath $localWheelhouse -PathType Container))) {
  $assets=Join-Path $package 'dev-package'
  $asset="VideoRestore-$version-Windows-x64.zip"
  $zip=Join-Path $assets $asset
  $sumFile="$zip.sha256"
  $sourceFile=Join-Path $assets 'SOURCE_COMMIT'
  $treeFile=Join-Path $assets 'SOURCE_TREE'
  foreach ($required in @($zip,$sumFile,$sourceFile,$treeFile)) {
    if (!(Test-Path -LiteralPath $required -PathType Leaf)) {
      throw 'The matching development build is not present. Check the branch CI result and git pull after its build commit is published.'
    }
  }
  $source=(Get-Content -LiteralPath $sourceFile -Raw).Trim()
  if ($source -notmatch '^(?:[0-9a-f]{40}|[0-9a-f]{64})$') {throw 'Invalid development source commit'}
  $actualTree=@(& git -C $package ls-tree HEAD)
  if ($LASTEXITCODE -ne 0) {throw 'Cannot read Git checkout source tree'}
  $actualTree=($actualTree | Where-Object {$_ -notmatch '\tdev-package$'}) -join ([string][char]10)
  $expectedTree=(Get-Content -LiteralPath $treeFile -Raw).TrimEnd([char[]]@([char]13,[char]10))
  if ($actualTree -cne ($expectedTree.Replace(([string][char]13+[char]10),[string][char]10))) {throw 'Development package is stale for this source revision. CI must build the current source before installation.'}
  & git -C $package diff --quiet HEAD -- . ':(exclude)dev-package'
  if ($LASTEXITCODE -ne 0) {throw 'Tracked source files differ from the CI-validated checkout; commit your changes or restore them before installation.'}
  $parts=(Get-Content -LiteralPath $sumFile -Raw).Trim() -split '\s+',2
  if ($parts.Count -ne 2 -or $parts[0] -notmatch '^[0-9a-fA-F]{64}$' -or $parts[1] -cne $asset) {throw 'Invalid development package checksum file'}
  if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ine $parts[0]) {throw 'Development package checksum mismatch'}
  $temp=Join-Path ([IO.Path]::GetTempPath()) ('VideoRestore-dev-'+[Guid]::NewGuid().ToString('N'))
  New-Item -ItemType Directory -Path $temp | Out-Null
  try {
    Expand-Archive -LiteralPath $zip -DestinationPath $temp
    if ((Get-Content -LiteralPath (Join-Path $temp 'VERSION') -Raw).Trim() -cne $version) {throw 'Development package version mismatch'}
    if ((Get-Content -LiteralPath (Join-Path $temp 'BUILD_ID') -Raw).Trim() -cne $source) {throw 'Development package source revision mismatch'}
    Write-Host "Installing CI-validated development build $source (no release download)."
    & (Join-Path $temp 'Install.ps1') -Root $Root -OfxDestination $OfxDestination -BackendOnly:$BackendOnly
    $expectedVersion=$version+'-dev.'+$source.Substring(0,12)
    $pointer=Join-Path $Root 'current.txt'
    $installedDir=Join-Path (Join-Path $Root 'versions') $expectedVersion
    if (!(Test-Path -LiteralPath $pointer -PathType Leaf) -or (Get-Content -LiteralPath $pointer -Raw).Trim() -cne $expectedVersion) {
      throw "Installation did not activate expected development build $expectedVersion."
    }
    if (!(Test-Path -LiteralPath (Join-Path $installedDir 'BUILD_ID') -PathType Leaf) -or (Get-Content -LiteralPath (Join-Path $installedDir 'BUILD_ID') -Raw).Trim() -cne $source) {
      throw 'Installed development build identifier does not match the validated package.'
    }
    if (!$BackendOnly) {
      $installedPlugin=Join-Path $OfxDestination 'UniversalRestore.ofx.bundle\Contents\Win64\UniversalRestore.ofx'
      $expectedPlugin=Join-Path $temp 'dist\UniversalRestore.ofx.bundle\Contents\Win64\UniversalRestore.ofx'
      if (!(Test-Path -LiteralPath $installedPlugin -PathType Leaf) -or (Get-FileHash -LiteralPath $installedPlugin -Algorithm SHA256).Hash -cne (Get-FileHash -LiteralPath $expectedPlugin -Algorithm SHA256).Hash) {
        throw 'Active OFX binary does not match the validated development package.'
      }
    }
    Write-Host "Verified active development build $expectedVersion."
    return
  } finally {
    if (Test-Path -LiteralPath $temp) {Remove-Item -LiteralPath $temp -Recurse -Force}
  }
}
$principal=[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if (!$BackendOnly -and !$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  function Quote-PS([string]$s) {return "'" + $s.Replace("'","''") + "'"}
  $command='& '+(Quote-PS $PSCommandPath)+' -Root '+(Quote-PS $Root)+' -OfxDestination '+(Quote-PS $OfxDestination)
  if ($Uninstall) {$command+=' -Uninstall'}
  if ($Rollback) {$command+=' -Rollback'}
  $command='$ErrorActionPreference=''Stop''; try { '+$command+'; exit 0 } catch { Write-Host $_; exit 1 }'
  $encoded=[Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($command))
  Write-Host 'Requesting administrator permissions for OFX installation.'
  $child=Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-EncodedCommand',$encoded) -Wait -PassThru
  if ($child.ExitCode -ne 0) {throw "Elevated installer exited with code $($child.ExitCode)."}
  return
}
$buildId=$null
$buildFile=Join-Path $package 'BUILD_ID'
if (Test-Path -LiteralPath $buildFile -PathType Leaf) {
  $buildId=(Get-Content -LiteralPath $buildFile -Raw).Trim()
  if ($buildId -notmatch '^(?:[0-9a-f]{40}|[0-9a-f]{64})$') {throw 'Invalid development build identifier'}
  $version=$version+'-dev.'+$buildId.Substring(0,12)
}
$Root=[IO.Path]::GetFullPath($Root)
$versions=Join-Path $Root 'versions'
$current=Join-Path $Root 'current.txt'
$previous=Join-Path $Root 'previous.txt'
function Read-Pointer($Path) {
  if (!(Test-Path -LiteralPath $Path)) {return $null}
  $v=(Get-Content -LiteralPath $Path -Raw).Trim()
  if ($v -notmatch '^[0-9]+\.[0-9]+\.[0-9]+(?:-rc\.[0-9]+)?(?:-dev\.[0-9a-f]{12})?$') {throw 'Invalid installed version pointer'}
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
if ($buildId) {$packageMatches=$packageMatches -and (Test-SameFile (Join-Path $dir 'BUILD_ID') $buildFile)}
if ($packageMatches -and (Test-InstalledBackend $dir)) {
  Write-Host "VideoRestore $version backend is already installed; skipping Python and dependency installation."
  if (!(Test-SameFile (Join-Path $Root 'Launch.ps1') $launcherScript)) {
    Copy-Item -LiteralPath $launcherScript -Destination (Join-Path $Root 'Launch.ps1') -Force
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
foreach($name in @('backend','presets','dist','VERSION','models.example.json','docs','README.md','wheelhouse')){
  if (!(Test-Path -LiteralPath (Join-Path $package $name))) {throw "Package is incomplete: $name"}
}
if (!(Test-Path -LiteralPath $launcherScript -PathType Leaf)) {throw 'Package launcher script missing.'}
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
  if ($buildId) {Copy-Item -LiteralPath $buildFile -Destination $dir}
  & $python -m venv (Join-Path $dir 'venv')
  if ($LASTEXITCODE) {throw 'Virtual environment creation failed'}
  $exe=Join-Path $dir 'venv\Scripts\python.exe'
  & $exe -m pip install --no-index --find-links (Join-Path $package 'wheelhouse') -r (Join-Path $dir 'backend\requirements.txt')
  if ($LASTEXITCODE) {throw 'Offline dependency installation failed'}
  if (!(Test-InstalledBackend $dir)) {throw 'Backend import smoke test failed'}
  Copy-Item -LiteralPath $launcherScript -Destination (Join-Path $Root 'Launch.ps1') -Force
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
