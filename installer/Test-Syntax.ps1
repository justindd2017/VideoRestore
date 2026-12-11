param([string]$Root=(Join-Path $PSScriptRoot '..'))
$ErrorActionPreference='Stop'
$Root=(Resolve-Path -LiteralPath $Root).Path
$files=@(Get-ChildItem -LiteralPath $Root -Recurse -File -Filter '*.ps1' | Where-Object {$_.FullName -notmatch '[\\/](sdk|build|dist|release|\.venv|venv)[\\/]'})
if (!$files.Count) {throw 'No PowerShell files found'}
$failures=0
foreach ($file in $files) {
  $tokens=$null;$errors=$null
  $null=[System.Management.Automation.Language.Parser]::ParseFile($file.FullName,[ref]$tokens,[ref]$errors)
  foreach($err in $errors) {
    Write-Host "$($file.FullName):$($err.Extent.StartLineNumber): $($err.Message)"
    $failures++
  }
}
if ($failures) {throw "$failures PowerShell syntax errors"}
Write-Host "Parsed $($files.Count) PowerShell files successfully with PowerShell $($PSVersionTable.PSVersion)."
