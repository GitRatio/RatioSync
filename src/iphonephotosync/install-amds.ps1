<#
Repair Apple Mobile Device Support using the newest locally cached Apple installer.
Requires elevation. No third-party driver downloads and no automatic reboot.
#>
$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Security\Microsoft.PowerShell.Security.psd1') -ErrorAction Stop
try {
    $svc = Get-Service -Name 'Apple Mobile Device Service' -ErrorAction SilentlyContinue
    $cache = Join-Path $env:ProgramData 'Apple\Installer Cache'
    $msi = Get-ChildItem -LiteralPath $cache -Recurse -Filter 'AppleMobileDeviceSupport64.msi' -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $svc -or $svc.Status -ne 'Running') {
        if ($msi) {
            $signature = Get-AuthenticodeSignature -LiteralPath $msi.FullName
            if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'O=Apple Inc\.') {
                throw 'The cached installer does not have a valid Apple signature.'
            }
            $log = Join-Path $env:TEMP 'iSyncLocal-AppleUSB-install.log'
            $p = Start-Process -FilePath 'msiexec.exe' -ArgumentList @('/i', "`"$($msi.FullName)`"", '/qn', '/norestart', '/L*v', "`"$log`"") -Wait -PassThru -WindowStyle Hidden
            if ($p.ExitCode -eq 3010) { Write-Host 'Apple USB support installed. Restart Windows to finish.'; exit 3010 }
            if ($p.ExitCode -ne 0) { throw "Installer failed ($($p.ExitCode)). Log: $log" }
        } elseif (-not $svc) {
            throw 'Apple USB support is missing. Install Apple Devices or iTunes from Apple/Microsoft Store, then run USB setup again. No cached Apple installer was found.'
        }
    }
    $svc = Get-Service -Name 'Apple Mobile Device Service' -ErrorAction Stop
    Set-Service -Name $svc.Name -StartupType Automatic
    if ($svc.Status -ne 'Running') { Start-Service -Name $svc.Name }
    $svc.WaitForStatus('Running', [TimeSpan]::FromSeconds(20))
    Write-Host 'Apple USB service is running. Unlock your iPhone and accept Trust This Computer.'
    exit 0
} catch {
    Write-Error $_ -ErrorAction Continue
    exit 1
}
