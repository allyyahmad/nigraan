# DEMO ONLY (demo/README.md). ONCE per laptop: Docker services, keys, database, Bahria Town estate.
#   powershell -ExecutionPolicy Bypass -File demo\scripted\setup_demo.ps1
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\demo_env.ps1"

"1/5  Docker: Postgres, Redis, MinIO and the video server"
Push-Location $R
cmd /c "$Compose up -d --wait postgres redis minio 2>&1"
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "the Docker services did not start (is Docker Desktop running?)" }
Pop-Location

Push-Location $B
"2/5  Keys (JWT signing pair, camera-address key) in demo\scripted\work\keys"
& $Py -m app.auth.keys ensure
& $Py -m app.core.crypto ensure
"3/5  Database migrations"
& $Py -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "migrations failed" }
"4/5  Seed data (accounts, cameras; skipped if the database already has data)"
& $Py -m app.seed
"5/5  The Bahria Town demo estate"
& $Py "$S\setup_bahria.py"
Pop-Location
""
"Setup done. Next: build the demo videos (once):  powershell -ExecutionPolicy Bypass -File demo\scripted\build_demo.ps1"
