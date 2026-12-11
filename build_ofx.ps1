param([Parameter(Mandatory=$true)][string]$OfxSdk)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$Sdk=(Resolve-Path $OfxSdk).Path
cmake -S ofx -B build -A x64 "-DOFX_SDK=$Sdk"
if ($LASTEXITCODE) { throw 'CMake configuration failed' }
cmake --build build --config Release
if ($LASTEXITCODE) { throw 'Compilation failed' }
ctest --test-dir build -C Release --output-on-failure
if ($LASTEXITCODE) {throw 'Native OFX tests failed'}
cmake --install build --config Release --prefix "$PSScriptRoot\dist"
if ($LASTEXITCODE) { throw 'Packaging failed' }
Write-Host 'Bundle created under dist. Close Resolve before copying to the system OFX folder.'
