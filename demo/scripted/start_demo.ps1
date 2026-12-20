# DEMO ONLY (demo/README.md). Starts everything for the scripted demo. Wait ~2 minutes after it returns.
#   powershell -ExecutionPolicy Bypass -File demo\scripted\start_demo.ps1
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\demo_env.ps1"
if (-not (Test-Path "$W\quad\quad.mp4")) { throw "No demo reel yet: run demo\scripted\build_demo.ps1 first." }

# Whatever an earlier start left running would keep the ports and serve stale code.
& "$S\stop_demo.ps1" | Out-Null

# 1. Docker (starting Docker Desktop if needed).
cmd /c "docker info >nul 2>nul"
if ($LASTEXITCODE -ne 0) {
    Start-Process "C:\Program Files\Docker\Docker\Docker Desktop.exe"
    for ($i = 0; $i -lt 60; $i++) { Start-Sleep 5; cmd /c "docker info >nul 2>nul"; if ($LASTEXITCODE -eq 0) { break } }
}
Push-Location $R
cmd /c "$Compose up -d --wait postgres redis minio rtsp 2>&1"
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "the Docker services did not start" }
# The video server reads the reel when it starts: restart it so it plays the current one.
cmd /c "docker restart nigraan-rtsp-1 >nul 2>nul"
Pop-Location

# 2. The services, each in the background with its log in work\logs.
$services = @(
    @{ n = "api";      exe = "cmd.exe"; a = "/c set DEBUG=true&& `"$Py`" -m uvicorn app.main:app --host 0.0.0.0 --port 8000"; d = $B },
    @{ n = "triage";   exe = $Py; a = "-m app.incidents.triage_consumer"; d = $B },
    @{ n = "worker";   exe = $Py; a = "-m celery -A app.tasks.celery_app worker --loglevel=info --pool=solo"; d = $B },
    @{ n = "worker2";  exe = $Py; a = "-m celery -A app.tasks.celery_app worker --loglevel=info --pool=solo -n worker2@%h"; d = $B },
    @{ n = "beat";     exe = $Py; a = "-m celery -A app.tasks.celery_app beat --loglevel=info --schedule=`"$W\celerybeat-schedule`""; d = $B },
    @{ n = "director"; exe = $Py; a = "`"$S\director.py`""; d = $B },
    @{ n = "pipeline"; exe = "powershell.exe"; a = "-NoProfile -File `"$S\keep_pipeline.ps1`" `"$Py`" `"$W\logs`""; d = $B },
    @{ n = "frontend"; exe = "cmd.exe"; a = "/c pnpm dev --host 127.0.0.1 --port 5173"; d = $F },
    @{ n = "mobile";   exe = "cmd.exe"; a = "/c npx expo start --web --port 8081 --clear"; d = $G }
)
$pids = @{}
foreach ($s in $services) {
    $p = Start-Process -FilePath $s.exe -ArgumentList $s.a -WorkingDirectory $s.d -WindowStyle Hidden `
        -RedirectStandardOutput "$W\logs\$($s.n).out.log" -RedirectStandardError "$W\logs\$($s.n).err.log" -PassThru
    $pids[$s.n] = $p.Id
    "{0,-9} pid {1}" -f $s.n, $p.Id
}
$pids | ConvertTo-Json | Set-Content "$W\pids.json" -Encoding utf8
""
"Started. Wait about 2 minutes, then open:"
"  Operator dashboard  http://localhost:5173   operator@nigraan.example / nigraan-dev-1234"
"  Guard app           http://localhost:8081   guard@nigraan.example (Imran Shah) / nigraan-dev-1234"
"When ready to record:  powershell -ExecutionPolicy Bypass -File demo\scripted\demo.ps1 go"
