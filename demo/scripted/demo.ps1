# DEMO ONLY (demo/README.md). Controls the running demo (same as Admin > System > Scripted demo).
#   powershell -ExecutionPolicy Bypass -File demo\scripted\demo.ps1 go       clear the queue + play from 0:00 (fight ~30 s later)
#   powershell -ExecutionPolicy Bypass -File demo\scripted\demo.ps1 reset    clear the queue, trail and lookouts
#   powershell -ExecutionPolicy Bypass -File demo\scripted\demo.ps1 status   where the demo is
param([Parameter(Mandatory)][ValidateSet("go", "start", "reset", "status")][string]$Action)
if ($Action -eq "status") { docker exec nigraan-redis-1 redis-cli GET demo:state; exit }
if ($Action -eq "go") {
    docker exec nigraan-redis-1 redis-cli RPUSH demo:commands reset | Out-Null
    Start-Sleep 3
    docker exec nigraan-redis-1 redis-cli RPUSH demo:commands start | Out-Null
    "Queue cleared and the video restarting. Start recording: the FIGHT comes in about 30 seconds,"
    "the suspect walks the other cameras for the next minute, and the ROBBERY comes at about 3:40."
    exit
}
docker exec nigraan-redis-1 redis-cli RPUSH demo:commands $Action | Out-Null
"Sent '$Action'. The director's log: demo\scripted\work\logs\director.log"
