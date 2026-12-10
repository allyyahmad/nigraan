# DEMO ONLY: keeps the pipeline running (compose's `restart: always`, for the native demo).
param([string]$Py, [string]$Logs)
while ($true) {
    & $Py -m app.pipeline.runner
    "$(Get-Date -Format o) pipeline.runner exited with $LASTEXITCODE; restarting in 3 s" | Add-Content "$Logs\pipeline.restarts.log"
    Start-Sleep 3
}
