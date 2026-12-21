# DEMO ONLY (demo/README.md): paths and environment shared by setup_demo, build_demo and start_demo.
# Dot-source it:  . "$PSScriptRoot\demo_env.ps1"
# The backend runs natively (its .venv) against Postgres, Redis, MinIO and the video server in Docker.
$S = $PSScriptRoot                                   # demo/scripted
$R = (Resolve-Path "$S\..\..").Path                  # the repository
$W = "$S\work"                                       # everything built or written at run time (not in git)
$M = "$R\models"
$B = "$R\nigraan-backend"
$F = "$R\nigraan-frontend"
$G = "$R\nigraan-mobile"
$Py = "$B\.venv\Scripts\python.exe"
$Compose = "docker compose -p nigraan -f docker-compose.yml -f demo/scripted/compose.demo.yml"
foreach ($d in "keys", "logs", "quad", "exports", "backups") { New-Item -ItemType Directory -Force "$W\$d" | Out-Null }

# The internal passwords: the root .env's when it sets them (setup.py writes random ones on a new machine).
$Pw = @{ POSTGRES_PASSWORD = "nigraan"; NIGRAAN_APP_PASSWORD = "nigraan_app"; NIGRAAN_READONLY_PASSWORD = "nigraan_readonly"
         MINIO_ACCESS_KEY = "minioadmin"; MINIO_SECRET_KEY = "minioadmin" }
if (Test-Path "$R\.env") {
    foreach ($l in Get-Content "$R\.env") { if ($l -match '^\s*([A-Z_]+)=(.+?)\s*$' -and $Pw.ContainsKey($Matches[1])) { $Pw[$Matches[1]] = $Matches[2] } }
}
$env:DATABASE_URL = "postgresql+asyncpg://nigraan_app:$($Pw.NIGRAAN_APP_PASSWORD)@localhost:5432/nigraan"
$env:OWNER_DATABASE_URL = "postgresql+asyncpg://nigraan:$($Pw.POSTGRES_PASSWORD)@localhost:5432/nigraan"
$env:READONLY_DATABASE_URL = "postgresql+asyncpg://nigraan_readonly:$($Pw.NIGRAAN_READONLY_PASSWORD)@localhost:5432/nigraan"
$env:NIGRAAN_APP_PASSWORD = $Pw.NIGRAAN_APP_PASSWORD
$env:NIGRAAN_READONLY_PASSWORD = $Pw.NIGRAAN_READONLY_PASSWORD
$env:MINIO_ACCESS_KEY = $Pw.MINIO_ACCESS_KEY
$env:MINIO_SECRET_KEY = $Pw.MINIO_SECRET_KEY
$env:REDIS_URL = "redis://localhost:6379/0"
$env:MINIO_ENDPOINT = "localhost:9000"
$env:MINIO_PUBLIC_ENDPOINT = "localhost:9000"
$env:JWT_PRIVATE_KEY_PATH = "$W\keys\jwt_private_key.pem"
$env:JWT_PUBLIC_KEY_PATH = "$W\keys\jwt_public_key.pem"
$env:CAMERA_KEY_PATH = "$W\keys\camera_key"
$env:PERSON_MODEL_PATH = "$M\yolov8n.onnx"
$env:FACE_MODEL_PATH = "$M\face_detection_yunet_2023mar.onnx"
$env:REID_MODEL_PATH = "$M\osnet_x0_25_msmt17.onnx"
$env:TIER1_MODEL_PATH = "$M\tier1\tier1_v3.onnx"
$env:TIER2_MODEL_PATH = "$M\tier2\tier2_videomae_int8.onnx"
$env:WEAPON_MODEL_PATH = "$M\weapon\weapon.onnx"
$env:EXPORT_ROOT = "$W\exports"
$env:BACKUP_ROOT = "$W\backups"
$env:DEBUG = "false"
$env:VIDEO_GATEWAY_API = "http://localhost:9997"
$env:VIDEO_GATEWAY_HLS = "http://localhost:8888"
$env:ALLOWED_ORIGINS = '["http://localhost:5173","http://127.0.0.1:5173","http://localhost:8081"]'
$env:EVIDENCE_EXTRACTION_BUDGET_SECONDS = "30"
$env:PIPELINE_RESERVE_MB = "0"
# The scripted demo: no crime models; the director raises the two staged crimes at fixed moments.
$env:DEMO_MODE = "true"
$env:LEARNED_PATH_PUBLISH = "never"
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUNBUFFERED = "1"
# The seed points cameras at the video server; natively that is localhost, not the compose service name.
$env:RTSP_HOST = "localhost:8554"
# The guard app in the browser (Expo web); in demo mode it never locks itself during a recording.
$env:EXPO_PUBLIC_API_URL = "http://localhost:8000/api/v1"
$env:EXPO_PUBLIC_DEMO_MODE = "true"
$env:BROWSER = "none"
$env:CI = "1"
