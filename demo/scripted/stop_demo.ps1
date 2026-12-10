# DEMO ONLY (demo/README.md). Stops the demo's services. Add -Docker to stop the containers too.
#   powershell -ExecutionPolicy Bypass -File demo\scripted\stop_demo.ps1
param([switch]$Docker)
# "Process not found" for something already gone is not an error worth stopping a start for.
$ErrorActionPreference = "Continue"
$S = $PSScriptRoot
$W = "$S\work"
if (Test-Path "$W\pids.json") {
    $pids = Get-Content "$W\pids.json" -Raw | ConvertFrom-Json
    foreach ($p in $pids.PSObject.Properties) { taskkill /PID $p.Value /T /F 2>$null | Out-Null }
    Remove-Item "$W\pids.json"
}
# Anything from an earlier start whose ids are lost: an old director kept overwriting the live one's
# state, and an old bundler kept the port and served stale code.
Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='cmd.exe' OR Name='powershell.exe' OR Name='node.exe'" |
    Where-Object { $_.CommandLine -match 'scripted\\director\.py|app\.incidents\.triage_consumer|celery -A app\.tasks|keep_pipeline\.ps1|uvicorn app\.main|nigraan-mobile.*expo|nigraan-frontend.*vite' } |
    ForEach-Object { taskkill /PID $_.ProcessId /T /F 2>$null | Out-Null }
foreach ($port in 5173, 8081, 8000) {
    Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
        ForEach-Object { taskkill /PID $_.OwningProcess /T /F 2>$null | Out-Null }
}
if ($Docker) {
    Push-Location (Resolve-Path "$S\..\..").Path
    cmd /c "docker compose -p nigraan -f docker-compose.yml -f demo/scripted/compose.demo.yml stop 2>&1"
    Pop-Location
}
"Stopped."
