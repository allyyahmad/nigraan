# REAL-model demo (demo/real/README.md): stops its services (and anything left on the demo ports).
$ErrorActionPreference = "Continue"
$RS = $PSScriptRoot
if (Test-Path "$RS\work\pids.json") {
    $pids = Get-Content "$RS\work\pids.json" -Raw | ConvertFrom-Json
    foreach ($p in $pids.PSObject.Properties) { taskkill /PID $p.Value /T /F 2>$null | Out-Null }
    Remove-Item "$RS\work\pids.json"
}
Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object { $_.CommandLine -match 'real\\guard_positions\.py' } |
    ForEach-Object { taskkill /PID $_.ProcessId /T /F 2>$null | Out-Null }
& "$RS\..\scripted\stop_demo.ps1" | Out-Null
"Stopped."
