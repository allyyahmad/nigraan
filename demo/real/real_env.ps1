# REAL-model demo (demo/real/README.md): the shared environment (database, keys, models) of the demos,
# with the deployed crime models ON. Dot-source it:  . "$PSScriptRoot\real_env.ps1"
. "$PSScriptRoot\..\scripted\demo_env.ps1"      # database, keys and model paths are shared by both demos
$RS = $PSScriptRoot                              # demo/real
$RW = "$RS\work"
foreach ($d in "logs", "quad") { New-Item -ItemType Directory -Force "$RW\$d" | Out-Null }
$Compose = "docker compose -p nigraan -f docker-compose.yml -f demo/real/compose.real.yml"
# The real cascade: Tier-1 screens every camera, Tier-2 names the crime; nothing is scripted.
$env:DEMO_MODE = "false"
$env:LEARNED_PATH_PUBLISH = "auto"
$env:RECORDING_MODE = "true"
# This laptop is slower than the edge box Tier-2's 4 s budget assumes.
$env:TIER2_TIMEOUT_SECONDS = "20"
$env:TIER2_INTRA_OP_THREADS = "2"
