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
$smokePath = Join-Path $projectRoot 'build\packaged-self-test.json'
$process = Start-Process -FilePath (Join-Path $projectRoot 'dist\RatioSync.exe') -ArgumentList @('--self-test', ('"' + $smokePath + '"')) -PassThru -WindowStyle Hidden
if (-not $process.WaitForExit(90000)) { Stop-Process -Id $process.Id -ErrorAction SilentlyContinue; throw 'Packaged module check timed out.' }
if ($process.ExitCode -ne 0) { throw 'Packaged module check failed. See build/packaged-self-test.json.' }
if (-not (Test-Path -LiteralPath $smokePath)) { throw 'Packaged module check produced no result.' }
$smoke = Get-Content -LiteralPath $smokePath -Raw | ConvertFrom-Json
if (@($smoke.PSObject.Properties | Where-Object { $_.Value -ne 'OK' }).Count) { throw 'Packaged imports failed. See build/packaged-self-test.json.' }
Invoke-Python -Arguments @('scripts/package-release.py')
Invoke-Python -Arguments @('-m','PyInstaller','--noconfirm','RatioSync-Setup.spec')
Copy-Item -LiteralPath 'dist\RatioSync-Setup.exe' -Destination 'release\RatioSync-Setup.exe' -Force
$hashes = Get-ChildItem -LiteralPath 'release' -File | Where-Object { $_.Name -in @('RatioSync-Setup.exe','RatioSync-source.zip','RatioSync-1.0.0-windows-x64.zip') } | Get-FileHash -Algorithm SHA256
$hashes | ForEach-Object { "$($_.Hash.ToLowerInvariant())  $([IO.Path]::GetFileName($_.Path))" } | Set-Content -LiteralPath 'release\RatioSync-SHA256SUMS.txt' -Encoding ascii
Write-Host 'RatioSync app, installer, portable ZIP, source and SHA-256 sums are ready in release/.'
