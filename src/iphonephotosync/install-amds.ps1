"""Install classic Apple Mobile Device Support (persistent Windows service).

Run elevated (UAC):

  powershell -ExecutionPolicy Bypass -File scripts\install-amds.ps1

Or:

  iphonephotosync setup

Store iTunes only starts usbmux while iTunes is open. This MSI installs
Apple Mobile Device Service so USB works with iTunes closed.
"""

$ErrorActionPreference = "Stop"

$msi = Get-ChildItem "C:\ProgramData\Apple\Installer Cache" -Recurse -Filter "AppleMobileDeviceSupport64.msi" -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1

if (-not $msi) {
    Write-Host "AppleMobileDeviceSupport64.msi not found under C:\ProgramData\Apple\Installer Cache"
    Write-Host "Install Microsoft Store iTunes once (it caches the MSI), then re-run this script."
    exit 1
}

Write-Host "Installing $($msi.FullName) ..."
$p = Start-Process -FilePath "msiexec.exe" -ArgumentList @("/i", "`"$($msi.FullName)`"", "/qn", "/norestart") -Wait -PassThru
if ($p.ExitCode -ne 0 -and $p.ExitCode -ne 3010) {
    Write-Host "msiexec exit code: $($p.ExitCode)"
    exit $p.ExitCode
}

$svcName = "Apple Mobile Device Service"
$svc = Get-Service -Name $svcName -ErrorAction SilentlyContinue
if (-not $svc) {
    $svc = Get-Service | Where-Object { $_.DisplayName -match "Apple Mobile Device" } | Select-Object -First 1
}

if ($svc) {
    try {
        Set-Service -Name $svc.Name -StartupType Automatic -ErrorAction SilentlyContinue
    } catch {}
    Start-Service $svc.Name -ErrorAction SilentlyContinue
    Start-Sleep 2
    Write-Host "Service: $($svc.DisplayName) -> $((Get-Service $svc.Name).Status)"
} else {
    Write-Host "Installed, but service name not found. Reboot once, then retry sync."
}

$exe = "C:\Program Files\Common Files\Apple\Mobile Device Support\AppleMobileDeviceService.exe"
if (Test-Path $exe) {
    Write-Host "OK: $exe"
} else {
    Write-Host "Warning: expected service EXE not found yet."
}

Write-Host "Done. Close iTunes if open — USB sync should work standalone."
