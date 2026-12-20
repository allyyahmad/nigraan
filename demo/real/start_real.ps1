# REAL-model demo (demo/real/README.md). Starts everything with the crime models ON. Wait ~2 minutes.
#   powershell -ExecutionPolicy Bypass -File demo\real\start_real.ps1
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\real_env.ps1"
if (-not (Test-Path "$RW\quad\quad.mp4")) { throw "No reel yet: run demo\real\build_real.ps1 first." }
# Either demo may be running: stop both (ports, leftovers).
& "$S\stop_demo.ps1" | Out-Null
& "$RS\stop_real.ps1" | Out-Null

cmd /c "docker info >nul 2>nul"
if ($LASTEXITCODE -ne 0) {
    Start-Process "C:\Program Files\Docker\Docker\Docker Desktop.exe"
    for ($i = 0; $i -lt 60; $i++) { Start-Sleep 5; cmd /c "docker info >nul 2>nul"; if ($LASTEXITCODE -eq 0) { break } }
}
Push-Location $R
# The video server is re-created with this demo's reel and config.
cmd /c "$Compose up -d --wait postgres redis minio rtsp 2>&1"
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "the Docker services did not start" }
cmd /c "docker restart nigraan-rtsp-1 >nul 2>nul"
Pop-Location
# The models judge every 3rd frame, as in the replay measurements (every 6th missed the first shooting).
docker exec nigraan-postgres-1 psql -U nigraan -d nigraan -q -c "update cameras set frame_skip = 3 where is_active;" | Out-Null

$services = @(
    @{ n = "api";      exe = "cmd.exe"; a = "/c set DEBUG=true&& `"$Py`" -m uvicorn app.main:app --host 0.0.0.0 --port 8000"; d = $B },
    @{ n = "triage";   exe = $Py; a = "-m app.incidents.triage_consumer"; d = $B },
    @{ n = "worker";   exe = $Py; a = "-m celery -A app.tasks.celery_app worker --loglevel=info --pool=solo"; d = $B },
    @{ n = "worker2";  exe = $Py; a = "-m celery -A app.tasks.celery_app worker --loglevel=info --pool=solo -n worker2@%h"; d = $B },
    @{ n = "beat";     exe = $Py; a = "-m celery -A app.tasks.celery_app beat --loglevel=info --schedule=`"$RW\celerybeat-schedule`""; d = $B },
    @{ n = "guards";   exe = $Py; a = "`"$RS\guard_positions.py`""; d = $B },
    @{ n = "pipeline"; exe = "powershell.exe"; a = "-NoProfile -File `"$S\keep_pipeline.ps1`" `"$Py`" `"$RW\logs`""; d = $B },
    @{ n = "frontend"; exe = "cmd.exe"; a = "/c pnpm dev --host 127.0.0.1 --port 5173"; d = $F },
    @{ n = "mobile";   exe = "cmd.exe"; a = "/c npx expo start --web --port 8081 --clear"; d = $G }
)
$pids = @{}
foreach ($s in $services) {
    $p = Start-Process -FilePath $s.exe -ArgumentList $s.a -WorkingDirectory $s.d -WindowStyle Hidden `
        -RedirectStandardOutput "$RW\logs\$($s.n).out.log" -RedirectStandardError "$RW\logs\$($s.n).err.log" -PassThru
    $pids[$s.n] = $p.Id
    "{0,-9} pid {1}" -f $s.n, $p.Id
}
$pids | ConvertTo-Json | Set-Content "$RW\pids.json" -Encoding utf8
""
"Started with the REAL models. Wait about 2 minutes (the models load), then open:"
"  Operator dashboard  http://localhost:5173   operator@nigraan.example / nigraan-dev-1234"
"When ready to record:  powershell -ExecutionPolicy Bypass -File demo\real\real.ps1 go"
