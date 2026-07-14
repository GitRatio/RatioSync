# Build a double-clickable Windows EXE (GUI).
# Usage (from repo root):
#   powershell -ExecutionPolicy Bypass -File scripts\build-exe.ps1
#
# Output: dist\iSyncLocal.exe

$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

Write-Host "Installing build dependencies..."
python -m pip install -e ".[build]" -q

Write-Host "Cleaning previous build..."
Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue

Write-Host "Running PyInstaller..."
python -m PyInstaller --noconfirm iPhonePhotoSync.spec

$exe = Join-Path (Get-Location) "dist\iSyncLocal.exe"
if (-not (Test-Path $exe)) {
    Write-Error "Build failed: $exe not found"
    exit 1
}

$sizeMB = [math]::Round((Get-Item $exe).Length / 1MB, 1)
Write-Host ""
Write-Host "OK: $exe ($sizeMB MB)"
Write-Host "Double-click to open the GUI."
Write-Host "First-time USB: open the app -> USB setup"
