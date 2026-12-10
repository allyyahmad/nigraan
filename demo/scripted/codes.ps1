# DEMO ONLY (demo/README.md): the admin / security-command sign-in code, refreshed every second.
#   powershell -ExecutionPolicy Bypass -File demo\scripted\codes.ps1
$Py = (Resolve-Path "$PSScriptRoot\..\..\nigraan-backend\.venv\Scripts\python.exe").Path
while ($true) {
    $code = (& $Py "$PSScriptRoot\totp_now.py" admin@nigraan.example | Select-Object -Last 1)
    $left = 30 - ([int][double]::Parse((Get-Date -UFormat %s)) % 30)
    Clear-Host
    "Admin and Security command sign-in code:   $code"
    "Valid for $left more seconds"
    Start-Sleep -Seconds 1
}
