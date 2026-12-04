[CmdletBinding()]
param([string]$Python = '.venv\Scripts\python.exe')
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $projectRoot
if (-not (Test-Path -LiteralPath $Python)) { throw 'Create the Python 3.13 environment using README.md first.' }
function Invoke-Python {
    param([string[]]$Arguments)
    & $Python @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Python build step failed: $($Arguments -join ' ')" }
}
Invoke-Python -Arguments @('-m','pytest','-q')
Invoke-Python -Arguments @('scripts/generate-notices.py')
Invoke-Python -Arguments @('scripts/fetch-dependency-sources.py')
Invoke-Python -Arguments @('-m','PyInstaller','--noconfirm','RatioSync.spec')
Invoke-Python -Arguments @('scripts/package-release.py')
Invoke-Python -Arguments @('-m','PyInstaller','--noconfirm','RatioSync-Setup.spec')
Copy-Item -LiteralPath 'dist\RatioSync-Setup.exe' -Destination 'release\RatioSync-Setup.exe' -Force
$hashes = Get-ChildItem -LiteralPath 'release' -File | Where-Object { $_.Name -in @('RatioSync-Setup.exe','RatioSync-source.zip','RatioSync-1.0.0-windows-x64.zip') } | Get-FileHash -Algorithm SHA256
$hashes | ForEach-Object { "$($_.Hash.ToLowerInvariant())  $([IO.Path]::GetFileName($_.Path))" } | Set-Content -LiteralPath 'release\RatioSync-SHA256SUMS.txt' -Encoding ascii
Write-Host 'RatioSync app, installer, portable ZIP, source and SHA-256 sums are ready in release/.'
