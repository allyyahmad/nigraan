# REAL-model demo (demo/real/README.md): start a clean take.
#   powershell -ExecutionPolicy Bypass -File demo\real\real.ps1 go
# Dismisses the alerts still open (recorded in the audit log), then plays the reel from 0:00:
# the first SHOOTING is on screen about 1:20 later (after a quiet minute). The models decide everything.
param([Parameter(Mandatory)][ValidateSet("go")][string]$Action)
docker exec nigraan-postgres-1 psql -U nigraan -d nigraan -q -c "with gone as (update incidents set status='DISMISSED', dismissal_reason='OTHER' where status in ('PENDING_VERIFICATION','VERIFIED','DISPATCHED','ACKNOWLEDGED','ON_SCENE') returning incident_id) insert into audit_logs (log_id, user_id, action, ip_address, ts, details) select gen_random_uuid(), null, 'BULK_DISMISS_TEST_DATA', 'localhost', now(), jsonb_build_object('count', count(*), 'reason', 'new recording take') from gone having count(*) > 0;" | Out-Null
docker exec nigraan-postgres-1 psql -U nigraan -d nigraan -q -c "update users set duty_status='ON_DUTY' where duty_status='ON_SCENE';" | Out-Null
docker exec nigraan-redis-1 redis-cli SET demo:restarting 1 EX 60 | Out-Null   # the video blink is not a camera failure
docker exec nigraan-rtsp-1 sh -c "pkill ffmpeg" | Out-Null
"Queue cleared and the reel restarting. The first minute is quiet (the cameras settle). Then, as the models"
"see them: SHOOTING on Phase 6 ~1:40, SHOOTING on Phase 7 ~2:35, FIGHTING on Phase 4 ~3:35, ROBBERY on Phase 5 ~4:35."
