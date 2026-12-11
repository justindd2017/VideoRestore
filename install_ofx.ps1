param([ValidateSet('Install','Rollback','Uninstall')][string]$Action='Install',
      [string]$Bundle=(Join-Path $PSScriptRoot 'dist\UniversalRestore.ofx.bundle'),
      [string]$Destination=(Join-Path $env:CommonProgramFiles 'OFX\Plugins'))
$ErrorActionPreference='Stop'
if (Get-Process Resolve,Fusion -ErrorAction SilentlyContinue) { throw 'Close Resolve and Fusion before continuing.' }
$root=[IO.Path]::GetFullPath($Destination)
$target=Join-Path $root 'UniversalRestore.ofx.bundle'
$backup=Join-Path $root 'UniversalRestore.ofx.bundle.backup'
$stage=Join-Path $root ('VideoRestore-stage-'+[Guid]::NewGuid().ToString('N'))
if ($Action -eq 'Install') {
  $src=(Resolve-Path -LiteralPath $Bundle).Path
  if (!(Test-Path -LiteralPath (Join-Path $src 'Contents\Win64\UniversalRestore.ofx') -PathType Leaf)) {throw 'Build Windows x64 OFX first.'}
  if ($src -eq $target -or $src -eq $backup) {throw 'Source must be separate from installed bundle.'}
  if ((Test-Path -LiteralPath $target) -and (Test-Path -LiteralPath $backup)) {throw 'Existing backup: preserve or move it before another install.'}
  New-Item -ItemType Directory -Force -Path $root | Out-Null
  Copy-Item -LiteralPath $src -Destination $stage -Recurse
  try {
    if (Test-Path -LiteralPath $target) {Move-Item -LiteralPath $target -Destination $backup}
    Move-Item -LiteralPath $stage -Destination $target
  } catch {
    if (!(Test-Path -LiteralPath $target) -and (Test-Path -LiteralPath $backup)) {Move-Item -LiteralPath $backup -Destination $target}
    throw
  } finally {if (Test-Path -LiteralPath $stage) {Remove-Item -LiteralPath $stage -Recurse -Force}}
} elseif ($Action -eq 'Rollback') {
  if (!(Test-Path -LiteralPath $backup)) {throw 'No previous installation backup.'}
  if (Test-Path -LiteralPath $target) {Move-Item -LiteralPath $target -Destination $stage}
  try {Move-Item -LiteralPath $backup -Destination $target}
  catch {if (Test-Path -LiteralPath $stage) {Move-Item -LiteralPath $stage -Destination $target};throw}
  if (Test-Path -LiteralPath $stage) {Move-Item -LiteralPath $stage -Destination $backup}
} else {
  if (Test-Path -LiteralPath $target) {
    if (Test-Path -LiteralPath $backup) {throw 'Existing backup: move it before uninstalling.'}
    Move-Item -LiteralPath $target -Destination $backup
  }
}
Write-Host "Operation $Action complete. Restart Resolve and verify on a duplicate project."
