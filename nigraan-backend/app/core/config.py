from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    DEBUG: bool = True
    # The browser origins allowed to call the API and open its socket: the dev
    # server, and the Playwright suite's own dev server on 5198. Since F1 the
    # web console reaches the API through its origin's proxy, so CORS barely
    # applies to it; the Socket.IO handshake still checks `Origin` against
    # this list, and that check is half of the defence against cross-site
    # WebSocket hijacking now that the handshake carries a cookie.
    # The console's dev server and its test server, and the guard app's browser
    # build (Expo web, 8081) that its journeys run on. The phone app itself
    # sends no Origin and is not subject to CORS.
    ALLOWED_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://localhost:5198",
        "http://localhost:8081",
    ]
    # **Where people reach this system from outside**, e.g.
    # `https://app.nigraan.example` behind the Cloudflare Tunnel (`deploy/`).
    # Allowed as a browser origin on top of the list above, and the base of
    # every link the system sends out (invitations, password resets). Empty on
    # a machine only used locally.
    PUBLIC_URL: str = ""
    # **The one header that carries the caller's real address**, when the API
    # sits behind a proxy that sets it: `CF-Connecting-IP` behind Cloudflare,
    # which Cloudflare's edge overwrites so a caller cannot forge it. Empty
    # keeps the LAN behaviour (`X-Forwarded-For`, then the socket's peer).
    # The sign-in rate limit is keyed on this address, so behind the tunnel an
    # untrusted header would let every request claim a fresh one.
    CLIENT_IP_HEADER: str = ""

    # ── Email (invitations, password resets, alert emails) ───────────────────
    # Plain SMTP, so any provider works: Mailpit while developing (compose's
    # default, an inbox at localhost:8025 that sends nothing on), Brevo or any
    # relay in a deployment (deploy/README.md). Email is off until both the
    # host and the sender are set; the sign-in page then says to ask an
    # administrator, as before.
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    # `starttls` (port 587), `ssl` (port 465) or `none` (Mailpit only).
    SMTP_SECURITY: str = "starttls"
    #: The sender address. A provider sends only from a domain it has verified.
    MAIL_FROM: str = ""
    MAIL_FROM_NAME: str = "Nigraan"
    # Where a login address's email really goes: `a@x=b@y,c@x=d@y`. The seeded
    # accounts sign in as `…@nigraan.example`, a domain that by definition has no
    # mailbox (RFC 2606), and the tests sign in with those same addresses; this
    # sends their alerts and briefings to a real inbox without changing a login.
    # Kept in `.env`, so nobody's personal address is committed.
    MAIL_REDIRECTS: str = ""
    #: How long a password reset link works. Short, since it is a way in to
    #: the account for whoever holds the mailbox.
    PASSWORD_RESET_MINUTES: int = 30
    #: How long an invitation works: long enough to be read after a weekend.
    INVITATION_HOURS: int = 72
    #: A verified incident of these priorities is emailed to these roles, on
    #: top of the live alerts: people who are often away from a console.
    EMAIL_ALERT_PRIORITIES: list[str] = ["CRITICAL"]
    EMAIL_ALERT_ROLES: list[str] = ["SECURITY_COMMAND", "SOCIETY_MANAGER"]
    #: The 06:00 shift briefing (FR-M12-04) is emailed to the same roles.
    EMAIL_BRIEFING: bool = True

    # ── Push to the guard app (FR-M06-09, FR-M11-01) ──────────────────────────
    # Through Expo's push service, which hands Android messages to FCM with the
    # Firebase credentials uploaded to the Expo project (deploy/README.md), so
    # this server holds no Firebase key. Needs the internet; the LAN socket is
    # the first path either way (BDR-009). False turns push off.
    PUSH_ENABLED: bool = True
    EXPO_PUSH_URL: str = "https://exp.host/--/api/v2/push/send"
    #: Optional: with "enhanced push security" on in the Expo project, only a
    #: sender holding this token can push to its phones.
    EXPO_ACCESS_TOKEN: str = ""

    DATABASE_URL: str = "postgresql+asyncpg://nigraan:nigraan@localhost:5432/nigraan"
    REDIS_URL: str = "redis://localhost:6379/0"

    # ── JWT ───────────────────────────────────────────────────────────────────
    # RS256, not HS256 (D14, NFR-SEC-1, M01-R1). Under a shared secret every
    # component that verifies a token can also mint one; asymmetric signing
    # means only the holder of the private key can issue.
    #
    # There is deliberately no shipped default key here, and no SECRET_KEY any
    # more — it existed only for HS256. A default signing secret in a public
    # repository is a real weakness, and one that anybody who forgot to override
    # it would never notice. Absence fails loudly instead.
    JWT_ALGORITHM: str = "RS256"
    # /run/secrets is Docker's own mount point, so the same paths serve a
    # generated development pair and a real production secret unchanged.
    JWT_PRIVATE_KEY_PATH: str = "/run/secrets/jwt_private_key.pem"
    JWT_PUBLIC_KEY_PATH: str = "/run/secrets/jwt_public_key.pem"
    # FR-M02-05. Same mount, same bootstrap, separate key: a camera
    # credential and a token signing key have different blast radii and
    # rotating one must not invalidate the other.
    CAMERA_KEY_PATH: str = "/run/secrets/camera_key"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # ── Web session cookies (NFR-SEC-4, FR-M01-09; app/auth/cookies.py) ──────
    # The `Secure` flag. Browsers treat http://localhost as a secure context, so
    # development works with it on. A deployment served over plain HTTP on a LAN
    # address must turn it off or the browser silently drops every cookie, and
    # sign-in "succeeds" into a page that is still signed out; the real fix
    # there is TLS (F9), not this flag.
    COOKIE_SECURE: bool = True

    # FR-M01-07: a rotated refresh token is remembered, so presenting it again
    # can be told apart from presenting a token that never existed. Within this
    # many seconds of its rotation that is a benign race (two tabs refreshing
    # at once, and the slower one lost); after it, somebody is replaying a token
    # the owner has already used, and every session for that user is revoked.
    REFRESH_REUSE_GRACE_SECONDS: int = 20

    # ── Session limits (FR-M01-16, FR-M01-17; app/auth/sessions.py) ──────────
    # A session ends this long after the password sign-in that began it, however
    # active, so a page left open cannot renew itself past a shift.
    SESSION_MAX_HOURS: int = 12
    # A desk role's web session (administrator, command, manager) ends after
    # this long without the person touching the page; operators are exempt.
    SESSION_IDLE_MINUTES: int = 15

    # ── Second factor (FR-M01-12; app/auth/totp.py) ──────────────────────────
    # Between the password and the code: how long the half-signed-in state
    # lasts, and how many wrong codes an account may give inside the window
    # before codes are refused until it passes.
    SIGN_IN_PENDING_MINUTES: int = 5
    TOTP_MAX_FAILURES: int = 5
    TOTP_FAILURE_WINDOW_MINUTES: int = 10

    # Bcrypt cost factor (NFR-SEC-1: cost >= 12)
    BCRYPT_ROUNDS: int = 12

    # ── Brute-force defence (FR-M01-04, M01-R2/R3) ────────────────────────────
    # The per-IP limit is evaluated first, on every /auth/* request. It is
    # generous on purpose: the control room sits behind one LAN address, so
    # several operators share an IP, and a tight limit would lock out the room
    # it is meant to protect — the exact denial of service M01-R3 warns about.
    # 30/minute still leaves brute force hopeless against bcrypt at cost 12.
    AUTH_RATE_LIMIT_PER_MINUTE: int = 30

    # Hard lockout applies to every role **except** OPERATOR, which gets a
    # progressive delay instead (see auth/ratelimit.py).
    MAX_FAILED_ATTEMPTS: int = 5
    LOCKOUT_MINUTES: int = 30
    # The window the five failures must fall inside. Enforced by a Redis key's
    # TTL — a column cannot expire, which is why this setting sat unused while
    # failures accumulated forever.
    FAILED_WINDOW_MINUTES: int = 10

    # ── Gatekeeper (FR-M03-02) ────────────────────────────────────────────────
    # The band, carried verbatim from the research script so the two cannot
    # disagree about what a passing frame is.
    MOTION_MIN_RATIO: float = 0.02
    MOTION_MAX_RATIO: float = 0.60
    PERSON_CONF_THRESHOLD: float = 0.25
    # **One thread per inference, not one per core.** ONNX Runtime defaults to
    # `intra_op_num_threads = 0`, which means it spawns a thread per core for
    # *each* `session.run` — and this pipeline runs one camera task per camera,
    # all calling into the same session. On an 8-core host with 8 cameras that
    # is up to 64 threads contending for 8 cores.
    #
    # Parallelism here belongs across cameras, where it is already expressed.
    # Set to 0 to restore the library default.
    PERSON_INTRA_OP_THREADS: int = 1
    # OpenCV's own thread pool, per call, in every camera's loop. Its default of
    # one per core had 4 cameras using 5 of 8 logical cores, and Tier-2's answers
    # took 15 s instead of 2 s (D67).
    PIPELINE_OPENCV_THREADS: int = 1
    # **Frames processed per camera per second, at most.** Every camera is still
    # decoded at its own rate, but the loop only takes what the models can use:
    # Tier-1 resamples to 10 fps, Tier-2 to 8, the evidence buffer to 5. With
    # no cap the loop took whatever it could reach, 40-90 frames a second across
    # five cameras at 30 fps, and each frame cost three thread hand-offs.
    # Frame skip (`cameras.frame_skip`) applies to the frames processed. 0 = no cap.
    PIPELINE_MAX_FPS: float = 15.0
    # D72: RAM the pipeline asks Windows to keep it resident in, in MB; 0 is
    # off. On the demo's 8 GB laptop a browser held 3.7 GB, Windows paged out
    # 900 MB of the pipeline's 1.5 GB, and every Tier-2 call read its model
    # back from disk (9 s against 1.6 s). With a floor, the browser is paged
    # instead. Windows only; elsewhere the pipeline runs on a sized machine.
    PIPELINE_RESERVE_MB: int = 0
    CHAOS_THRESHOLD: float = 0.08

    # ── Low-light enhancement (FR-M03-01, task 5.12) ──────────────────────────
    # On/off is `ai_config.low_light_enabled` (FR-M13-05, hot-reloaded); these
    # are the fixed parameters around it. Mean Y below the threshold switches
    # CLAHE + gamma on, and it stays on until the frame is `HYSTERESIS` grey
    # levels brighter — a scene sitting at the threshold would otherwise flip
    # per frame, and MOG2 reads each flip as the whole frame moving.
    #
    # 60 of 255: dusk under sodium lighting reads ~70-90, a lit gate at night
    # ~40-60, an unlit courtyard under 25. FR-M03-01 fixes gamma to 1.5-2.0.
    LOW_LIGHT_LUMA_THRESHOLD: float = 60.0
    LOW_LIGHT_HYSTERESIS: float = 8.0
    LOW_LIGHT_GAMMA: float = 1.8

    # ── Weapon sub-detector (FR-M03-09/10/11, task 5.9a) ──────────────────────
    # A YOLO export trained on weapon classes, with `weapon_classes.json`
    # beside it naming the class ids. **None exists yet** (task 5.9b is the
    # fine-tune), so when this file is absent the detector falls back to
    # Bouncer 2's COCO YOLOv8n, whose class 43 is `knife` — a real but
    # partial signal: **COCO has no firearm class**, and the log says so.
    WEAPON_MODEL_PATH: str = "/srv/models/weapon/weapon.onnx"
    # **The COCO fallback is opt-in.** It runs a second YOLOv8n pass on every
    # third Bouncer-2 frame and its `knife` class fires on phones, keys and
    # hand poses; a false knife raises an incident one level, and a HIGH
    # raised to CRITICAL is auto-verified and dispatched (FR-M06-02a). Until
    # the 5.9b fine-tune exists, no weapon model means no weapon signal.
    WEAPON_COCO_FALLBACK: bool = False
    WEAPON_CONF_THRESHOLD: float = 0.35
    WEAPON_INTRA_OP_THREADS: int = 1
    # Workflow B3 step 2: a weapon counts only once it persists across this
    # many consecutive detector samples, removing single-frame artefacts
    # (dark objects, hand poses).
    WEAPON_PERSISTENCE_SAMPLES: int = 3

    # Bouncer 2's exported YOLOv8n. **Not committed** — `.gitignore` excludes
    # `*.onnx`, and a 12 MB binary in git is a binary in every clone forever.
    # Absent, the detector reports no people and no Intrusion can fire, which
    # is stated rather than silently degraded.
    PERSON_MODEL_PATH: str = "/srv/models/yolov8n.onnx"

    # ── Zone rules (FR-M03-08, BDR-003) ───────────────────────────────────────
    # **The timezone a zone schedule is written in.**
    #
    # "Restricted 22:00-06:00" means local wall-clock time — an operator setting
    # an overnight window is thinking about when it is dark outside, not about
    # UTC. Evaluating that window against UTC shifts it by five hours on a
    # Karachi site: the zone would arm at 03:00 and disarm at 11:00, producing
    # either constant false intrusions or none at all, and both look like a
    # broken rule engine rather than a timezone bug.
    #
    # This is the same principle `celery_app` already states — times are stored
    # and computed in UTC, and Asia/Karachi is the *schedule* timezone.
    SITE_TIMEZONE: str = "Asia/Karachi"

    # FR-M03-18's correlation window. A zone rule and the classifier firing for
    # one real occurrence must produce one incident, not two.
    ZONE_CORRELATION_WINDOW_SECONDS: int = 30

    # ── Alert priority from the model's confidence (FR-M06-02, D66) ───────────
    # **Set to the trained model's scale, not to FR-M06-02's 90 / 60.** Tier-2
    # chooses among three classes and its own five-fold mean confidence on real
    # events is 0.64 (`cv_summary.json`), so at 0.90 most correct detections
    # were MEDIUM and almost nothing reached HIGH. Measured on the pipeline's
    # replay of the eight test clips (2026-11-04): a right answer's confidence
    # has median 0.88 (25th percentile 0.81), a wrong one's or one on normal
    # footage median 0.55-0.57. At 0.65 / 0.85, every correctly named crime
    # still alerts and 4 of 6 reach HIGH, while alerts on normal footage fall
    # from 28 to 5-6. Tuned on the clips it was checked on, so read as an
    # operating point to confirm on the SC-1 test sets, not as a measurement of
    # them. 0.90 / 0.60 restores the SRS.
    PRIORITY_HIGH_CONFIDENCE: float = 0.85
    PRIORITY_MEDIUM_CONFIDENCE: float = 0.65
    #: After Tier-2 has answered for a camera, its next escalation within this
    #: many seconds is not classified (D66). One Tier-2 runs at a time, 2-3 s
    #: each on CPU, and a camera escalates every few seconds while anything
    #: moves, so without a bound the queue overflowed into timeouts. 0 turns it
    #: off; the replay tool always runs with 0, so it still measures every one.
    TIER2_CAMERA_COOLDOWN_SECONDS: float = 8.0
    # A camera whose last answer was a real one is looked at again sooner: the
    # peak of an incident is the moment the 8 s cooldown would otherwise skip.
    TIER2_HOT_COOLDOWN_SECONDS: float = 2.0
    # D71: a Normal answer below this probability counts as unsure, and keeps the
    # camera on the short cooldown.
    TIER2_UNSURE_NORMAL_BELOW: float = 0.70
    # A Normal the model is sure of (at or above `TIER2_CONFIDENT_NORMAL_AT`)
    # rests the camera longer. Tier-1 flags most ordinary footage, so most of
    # Tier-2's work was confirming nothing: 45 of 65 checks in eight minutes
    # with five cameras were Normal, and every one held the model while other
    # cameras waited. A scene that changes still escalates when the rest ends.
    TIER2_CONFIDENT_NORMAL_AT: float = 0.90
    TIER2_NORMAL_COOLDOWN_SECONDS: float = 15.0
    # How long an escalation waits for Tier-2's clip to fill before it gives up
    # and is raised `clip-not-full`. A camera that stalls for over a second
    # starts its ~3.9 s clip again, and Tier-1 often escalated inside that gap:
    # 15 of 22 unclassified alerts in ten minutes with six cameras (2026-12-08)
    # were raised before the model had anything to look at. One window plus a
    # margin; 0 raises at once, as before.
    TIER2_CLIP_WAIT_SECONDS: float = 5.0
    # D67: this many answers naming the same crime at >= the MEDIUM threshold,
    # each within the window of the last, is HIGH however confident each was.
    PRIORITY_SUSTAINED_ANSWERS: int = 2
    PRIORITY_SUSTAINED_WINDOW_SECONDS: float = 30.0

    # ── LAN discovery (BDR-009, FR-M06-09a) ───────────────────────────────────
    # How a guard's phone finds the edge server without a hard-coded address.
    # BDR-009 permits "mDNS **or** configured host", and the two have very
    # different operational costs — see `app/realtime/discovery.py`.
    #
    # **Off by default, and not out of caution.** A container on Docker's bridge
    # network can join the mDNS group but only reaches the bridge: it would
    # advertise 172.18.0.x, which no phone on the real LAN can route to. Turning
    # this on without host networking produces a service record that resolves to
    # an unreachable address — worse than no record, because the client stops
    # looking.
    MDNS_ENABLED: bool = False
    # The address to advertise: the **host's** LAN address, not the container's.
    # Required when MDNS_ENABLED is true; there is no sane default to guess.
    LAN_HOST: str = ""
    LAN_PORT: int = 8000
    # Shown to a guard so they can tell they are on the right system. Deliberately
    # not the society's legal name by default — this is readable by anyone on the
    # LAN.
    SITE_NAME: str = "Nigraan edge server"

    # ── Escalation timers (FR-M06-04, FR-M06-04a, FR-M06-04b) ─────────────────
    # "A system whose premise is that humans miss things SHALL NOT rely solely
    # on a human noticing." Both thresholds are configurable because they are
    # operational tuning, not design: a busy society may want a shorter fuse.
    ESCALATION_PENDING_SECONDS: int = 60
    ESCALATION_VERIFIED_SECONDS: int = 90
    # How often the sweeps run. Finer than the thresholds, so an incident is
    # escalated close to its deadline rather than up to a full period late.
    ESCALATION_SWEEP_SECONDS: int = 15

    # ── The partition signal (B12, FR-M07-11, NFR-PART-3; app/system/uplink.py) ─
    # Outside services whose answering means the internet link is up: a public
    # address that needs no DNS, and the push provider FR-M06-09's fan-out
    # depends on. A TCP connection is opened and closed; nothing is sent. Empty
    # disables the probe, and the state reads `unknown` rather than `up`.
    UPLINK_PROBE_TARGETS: list[str] = ["1.1.1.1:443", "fcm.googleapis.com:443"]
    UPLINK_PROBE_SECONDS: int = 15
    UPLINK_PROBE_TIMEOUT_SECONDS: float = 3.0
    # One lost probe on a busy link is not a partition.
    UPLINK_DOWN_AFTER_FAILURES: int = 2

    # ── Pipeline implementation selection (plan §3.1) ─────────────────────────
    # Which Tier-1 and Tier-2 implementation the pipeline builds at start-up.
    # `onnx` / `videomae` are the trained models (Tier-1 v3, Tier-2 v4, landed
    # 2026-10-29); `heuristic` / `scripted` are the stubs every non-GPU phase
    # ran on, and remain the fallback.
    #
    # **The trained models are the default, and a checkout without them still
    # starts.** `.onnx` is git-ignored, so a fresh clone or CI has no weights;
    # the factory then falls back to the stubs and says so at WARN. No call
    # site names a concrete implementation (plan §3.1).
    TIER1_IMPL: str = "onnx"
    TIER2_IMPL: str = "videomae"
    # FR-M03-17 / FR-M10-07. Runs the full cascade and the zone rules and
    # publishes nothing, so a candidate configuration can be measured on
    # live footage without putting a single alert on an operator's screen.
    PIPELINE_SHADOW_MODE: bool = False
    # Where Phase 5 drops the exported models. Read only by the ONNX
    # implementations; a missing file falls back to the stub rather than
    # crashing the pipeline, and says so at WARN.
    #
    # Each sits beside the config file its training notebook wrote —
    # `preprocessing.json` and `tier2_config.json` — which carry the recipe the
    # pipeline must rebuild (see `app/pipeline/model_manifest.py`).
    #
    # **Tier-2 defaults to int8** (D62): ~35 % faster here and in top-1
    # agreement with fp32 on 92 % of check windows. The export recommends
    # fp32, but fp32 does not fit the pipeline container's 1 GiB limit beside
    # the other models: measured at 885 MiB with its health check timing out.
    # `tier2/tier2_videomae_fp32.onnx` remains for a box with the memory.
    TIER1_MODEL_PATH: str = "/srv/models/tier1/tier1_v3.onnx"
    TIER2_MODEL_PATH: str = "/srv/models/tier2/tier2_videomae_int8.onnx"
    # One thread per inference, for the reason `PERSON_INTRA_OP_THREADS` gives.
    # Tier-2 gets three. Alone on an 8-core host 4 threads measured 2.7 s per
    # window against 3.0 s for 2, but beside live cameras the cores are taken:
    # with five cameras running, 4 threads timed out on every check (run A,
    # 2026-11-26) and 3 answered all of them (run B, below).
    TIER1_INTRA_OP_THREADS: int = 1
    TIER2_INTRA_OP_THREADS: int = 3
    # FR-M03-17's budget. A Tier-2 call still running at this point is abandoned
    # and the escalation is published as `UNCLASSIFIED` rather than late.
    #
    # **15 s, not the SRS's 1.5 s — drift D62.** Alone, int8 v5 takes ~1.6 s a
    # window; beside live cameras on the 8-core dev laptop it measured a mean
    # 5.4 s running plus 2.8 s waiting for another camera's turn. At 4 s every
    # check timed out (39 of 39 in 8 minutes, run A); at 15 s, with frame skip
    # 6, none did (65 of 65 answered, run B). A late answer beats none: the
    # operator hears in ~8 s rather than never.
    #
    # **25 s since 2026-12-08.** Beside six live cameras and the evidence
    # extractor, a check ran 6-23 s (median 9 s): at 15 s 57 % of checks ran
    # out of time and were raised as UNCLASSIFIED, at 25 s 31 % (5 of 16).
    TIER2_TIMEOUT_SECONDS: float = 25.0
    # Windows averaged per escalation. Validation averaged 5 across 8 s of
    # footage; each window is one more full VideoMAE pass, so 1 is what fits
    # the budget on CPU. Raise it on faster hardware.
    TIER2_EVAL_WINDOWS: int = 1
    # Whether an escalation from the learned path reaches the `detection`
    # stream. `auto` publishes only when Tier-1 is a trained model: the
    # heuristic screener exists to keep the funnel instrumented, and an
    # operator queue filled from it would be the stub output plan §9.1 forbids
    # presenting as detection. `always` / `never` override for demos and soaks.
    LEARNED_PATH_PUBLISH: str = "auto"
    # DEMO ONLY (scripted demo, demo/README.md). When true the pipeline loads no
    # crime models and records no Re-ID; detections come from the demo director
    # (demo/scripted/director.py) at fixed times, every one marked scripted.
    DEMO_MODE: bool = False
    # DEMO ONLY: a recording (either demo in demo/). The guard app then does not
    # lock itself after five idle minutes. True whenever DEMO_MODE is.
    RECORDING_MODE: bool = False
    # FR-M03-17 treats "no loaded model" as Tier-2 unavailable, and
    # `ScriptedClassifier` is not a model — so by default its class is replaced
    # with `UNCLASSIFIED` before publishing. True only for a rehearsed demo
    # that needs a named class from a fixture.
    TIER2_SCRIPTED_PUBLISHES_CLASS: bool = False

    # ── Evidence capture (FR-M02-02/02a, FR-M05-01/01b/04b, task 4.4) ─────────
    # The rolling buffer, per camera. 150 MB is FR-M02-02's ceiling verbatim;
    # measured usage at 640x360 JPEG q75 and 5 fps is ~4 MB, so duration is what
    # actually binds and the cap is the safety net it was meant to be.
    EVIDENCE_BUFFER_MAX_MB: int = 150
    # **The bound that is actually a bound.** NFR-PER-8 asks for the total
    # across all cameras to be bounded and reported at start-up; the per-camera
    # ceiling alone is not that. At eight cameras 150 MB each is **1200 MB** —
    # more than the pipeline container's whole `mem_limit: 1g`, and that is
    # before the ~690 MB OpenCV, ONNX Runtime and eight readers already hold. If
    # frames were ever large enough for the per-camera cap to bind, the
    # container would be OOM-killed long before it did. Found by reading the
    # start-up line this task added against the compose file.
    #
    # 128 MB of payload leaves ~170 MB of headroom on this host and is still
    # **8x** the 15 MB eight cameras actually use. The effective per-camera cap
    # is `min(EVIDENCE_BUFFER_MAX_MB, this / cameras)`, so FR-M02-02's 150 MB
    # ceiling is respected and NFR-PER-8's total is real.
    EVIDENCE_BUFFER_TOTAL_MB: int = 128
    # **75 s, not FR-M02-02a's 30 s floor, and the floor is the reason.** The cut
    # happens `EVIDENCE_EXTRACT_DELAY_SECONDS` after an incident that was itself
    # created 5-7 s after onset, and it reaches back `EVIDENCE_PRE_SECONDS`. That
    # is 45-47 s of history at the moment of the cut; sizing to 30 s would return
    # clips that begin after the event did. See `evidence_buffer.required_retention`.
    EVIDENCE_BUFFER_SECONDS: float = 75.0
    # The SRS's own example rate — and **a ceiling the pipeline does not
    # currently reach**, which is worth stating rather than discovering.
    # Measured live: readers decode at 10.1 fps and the buffer fills at
    # **2.4-3.9 fps**, because `_process` runs the gatekeeper before the next
    # frame is taken and that costs more than the 200 ms this rate asks for
    # (drift item D43 — the detector is 443 ms an inference). So the sampling
    # gate is presently inert: the buffer takes every frame the loop offers it.
    # Nothing is violated — FR-M02-02 says "e.g. 5 fps", the 30 s floor is met
    # at 75 s, and `clip.resample` lays whatever arrives on a true timeline —
    # but the clip is choppier than this number implies.
    EVIDENCE_BUFFER_FPS: float = 5.0
    # 75 is visually clean at 640x360 and half the bytes of 90. Measured: 11 KB
    # a frame, 2.0 ms to encode.
    EVIDENCE_BUFFER_QUALITY: int = 75

    # FR-M05-01's window, anchored on `event_onset_time` (FR-M05-01a).
    EVIDENCE_PRE_SECONDS: float = 20.0
    EVIDENCE_POST_SECONDS: float = 20.0
    # FR-M05-01b: wait this long after incident creation before cutting, so the
    # buffer contains the event and not only its approach. Incident creation,
    # alerting and dispatch never wait on this.
    EVIDENCE_EXTRACT_DELAY_SECONDS: float = 20.0
    # The instant preview: a short blurred clip cut from what the buffer already
    # holds, ready seconds after the alert instead of after the post-roll. It
    # opens this long before the onset and ends at the newest buffered frame.
    # The full clip replaces it once the post-roll has happened. Short and at a lower
    # frame rate on purpose: blurring faces costs about the same per frame whatever the
    # clip is for, and a preview that takes as long as the full clip is not a preview.
    # Off on a host that cannot spare it: the preview is blurred and encoded in
    # the pipeline's own process, beside Tier-2, so it competes with the very
    # check that names the crime. Off, the operator sees the stills until the
    # full clip lands.
    EVIDENCE_PREVIEW_ENABLED: bool = True
    EVIDENCE_PREVIEW_PRE_SECONDS: float = 3.0
    EVIDENCE_PREVIEW_FPS: float = 2.5
    # FR-M05-06's budget, on the edge box it was written for. A slower host sets
    # more: past it a clip is cut to keyframes only (FR-M05-07).
    EVIDENCE_EXTRACTION_BUDGET_SECONDS: float = 10.0

    # FR-M05-04b: originals expire before the blurred copies do, because the
    # unblurred artefact is the larger liability, not the smaller one.
    EVIDENCE_ORIGINAL_RETENTION_DAYS: int = 30
    EVIDENCE_RETENTION_DAYS: int = 90
    # A VERIFIED incident is a case, not a detection: its blurred clip and stills
    # are copied under `cases/`, which the 90-day lifecycle does not touch, and
    # kept this long from verification, so a report weeks later still has its
    # footage. Deleted, and audited, by the nightly sweep (`evidence/retention.py`).
    # **The unblurred original keeps FR-M05-04b's 30 days** even for a case;
    # only an administrator's legal hold, with a stated reason, keeps it longer.
    EVIDENCE_CASE_RETENTION_DAYS: int = 365
    # FR-M05-04 names one hour for the blurred copy, and this was 900 s — a
    # stricter deviation nobody had recorded. Following the requirement, because
    # an undocumented departure from a MUST is the kind of thing that is
    # discovered during an audit rather than explained before one.
    EVIDENCE_URL_TTL: int = 3600
    # The unblurred original gets a shorter link than the blurred copy, on the
    # same reasoning FR-M05-04b applies to its retention: it is the larger
    # liability, not the smaller. A URL that outlives the review it was
    # requested for is an unaudited second copy.
    EVIDENCE_UNMASK_URL_TTL: int = 300

    # FR-M07-08's missed-detection clip, task 4.7. Symmetric around the time
    # the operator gives, which the requirement calls *approximate* — so the
    # window is wider than it is precise, and `resample` keeps the timing true
    # whatever the buffer actually held.
    MISSED_CLIP_PRE_SECONDS: float = 20.0
    MISSED_CLIP_POST_SECONDS: float = 20.0

    # FR-M05-03's face blur, task 4.5. YuNet rather than MediaPipe — see
    # `app/evidence/faces.py` for why that substitution is forced.
    FACE_MODEL_PATH: str = "/srv/models/face_detection_yunet_2023mar.onnx"
    # Detection runs on a copy this wide and the boxes are scaled back up.
    # Measured on four dedicated cores: 47.9 ms per frame at 640 wide against
    # 13.9 ms at 320, which is 9.6 s against 2.8 s for one 201-frame clip —
    # and FR-M05-06's whole budget is 10 s, encoding included.
    FACE_DETECT_WIDTH: int = 320

    # ── M04 Re-ID (task 5.10) ────────────────────────────────────────────────
    #
    # **Still empty after O-25 exported the weights, and this is the finding.**
    # `make weights` now produces `osnet_x0_25.onnx` and it loads, runs and
    # discriminates. It is *not* enabled, because the threshold below does not
    # fit the embedding it produces — and a trail drawn at the wrong threshold
    # links residents who have never met, which is the exact harm
    # `embedder/build_embedder` refuses a stub to avoid. Inert is worse than
    # working; **wrong is worse than inert.**
    #
    # Measured through `OSNetEmbedder` on the exported 512-D graph, synthetic
    # garment-colour crops:
    #
    #     same subject, different noise   0.9686 - 0.9854
    #     different subjects              0.7116 - 0.8560
    #
    # There is real separation — margin **+0.1125** — so the model works. But
    # `REID_SIMILARITY_THRESHOLD` is **0.75**, which falls *inside* the
    # unrelated band: **7 of 10 unrelated pairs clear it.** That is worse than
    # a threshold that is simply too low, because it rejects some strangers
    # and accepts most, so the wrong links look selective rather than uniform.
    #
    # The width is 512 where FR-M04-01 says 128 — a recorded deviation, taken
    # at 3.56 on a measurement: at torch level the 128-D variant scored a
    # margin of +0.0338 against 512-D's +0.0917, because reaching 128 means
    # dropping the `fc` BatchNorm that centres the features. See
    # `models/README.md` and `EMBEDDING_DIM`.
    #
    # Set this once a threshold has been calibrated against real person crops
    # — which is FR-M04-08's accuracy report, and is what O-25 now waits on.
    # Synthetic colour patches are enough to show the distribution is
    # concentrated and not enough to choose a production number.
    REID_MODEL_PATH: str = ""
    #: FR-M04-04's default cosine floor for calling two sightings the same
    #: person. Deliberately high: a missed link loses a trail segment, a wrong
    #: one puts an innocent person at an incident.
    #:
    #: **0.80, measured on real person crops** (2026-11-03): 1,021 embeddings
    #: from the eight test clips through Bouncer 2, the IoU tracker and this
    #: embedder. Different people (pairs across clips, 13,723): median 0.574,
    #: 99th percentile 0.778. Same person (one track, >= 2 s apart, 1,378):
    #: median 0.799. At 0.75, 2.6 % of stranger pairs matched; at 0.80, 0.44 %,
    #: keeping half the same-person pairs. Same-track pairs flatter the model
    #: (one camera, one light), so cross-camera recall is lower than that half.
    #: FR-M04-08's pilot-site pairs remain the number to set this from.
    #:
    #: **0.76 since D69 (2026-11-08), for the Re-ID-trained weights**
    #: (`osnet_x0_25_msmt17.onnx`, the OSNet authors' MSMT17 model). Measured by
    #: `nigraan-ai/evaluation/integration/compare_reid.py` on 280 crops from 28
    #: tracks: the best lookalike among other videos clears 0.747 in 1 % of
    #: searches, and the true person, shown through a simulated different camera,
    #: clears it in 16 % (ImageNet weights: 5.7 %). 0.80 was measured for those
    #: ImageNet weights and is too high for these, whose scores run lower.
    REID_SIMILARITY_THRESHOLD: float = 0.76
    # D68: a stop on the route, above all one on ANOTHER camera, claims the person
    # was there. On the ImageNet weights 0.90 was needed (at 0.80, 32 % of
    # sightings "matched" a camera sharing no footage); on the Re-ID-trained
    # weights (D69) the offline 1 % lookalike rate is 0.747, but live, on the
    # demo's synced feeds, 0.76 drew 21 moves between cameras sharing no footage
    # against 3 true ones; 0.85 drew none of either (2026-11-08). So 0.85: the
    # trail does not claim a move it cannot back. It also finds almost none.
    REID_CROSS_CAMERA_THRESHOLD: float = 0.85
    REID_CROSS_CAMERA_MIN_SIGHTINGS: int = 2
    # D69: a link must beat everyone else in view at that moment by this much.
    REID_DISTINCT_MARGIN: float = 0.0
    # D70: "possibly seen on other cameras". The live model's loose floor for a
    # candidate, how many to show, and the stronger model that re-checks each
    # (too slow to run live) with the cosine it must clear to be offered.
    REID_POSSIBLE_THRESHOLD: float = 0.70
    REID_POSSIBLE_LIMIT: int = 6
    REID_VERIFY_MODEL_PATH: str = ""
    # Measured live (2026-11-08) on 166 possible stops: at 0.75 the check kept
    # 1 of 93 on cameras sharing no footage and 6 of 67 on the pair that does.
    REID_VERIFY_THRESHOLD: float = 0.75
    # Sightings on one camera this close together are one stop on the route.
    REID_STOP_GAP_SECONDS: float = 30.0
    #: One thread per embedding, for the reason `PERSON_INTRA_OP_THREADS` gives.
    REID_INTRA_OP_THREADS: int = 1
    #: FR-M04-04's lookback for a trail.
    REID_TRAIL_MINUTES: int = 30
    #: How many of the people in frame at an alert the system suggests following on
    #: its own (the ones in contact with others); the operator can always pick another.
    REID_AUTO_SUBJECTS: int = 3
    #: FR-M04-06: a gap longer than this is a blind spot rather than a walk.
    REID_BLIND_SPOT_MINUTES: int = 2
    # Well below YuNet's usual 0.6. FR-M05-03 asks for "a conservative
    # threshold that prefers over-blurring": a false positive is a smudge on a
    # wall, a false negative is a bystander's face handed to everyone who can
    # open the incident.
    FACE_SCORE_THRESHOLD: float = 0.3
    # Grow every box by this fraction before blurring. The detector returns the
    # face; the identity includes the hairline, jaw and ears around it.
    FACE_BOX_MARGIN: float = 0.25
    # FR-M05-03's floor, in pixels. The applied sigma scales with the face and
    # never drops below this.
    FACE_BLUR_SIGMA: float = 30.0

    # M12. Above this an assistant query is logged as slow — risk R15 is that
    # the assistant competes with the detection pipeline for CPU, and "it felt
    # slow" is not a number anybody can act on.
    ASSISTANT_SLOW_MS: int = 1500
    # FR-M12-12/13, D21. **Whether a cloud model exists is separate from
    # whether it may be used.** Empty means none is configured, which is the
    # shipped state; `ai_config.cloud_generation_enabled` is the permission, and
    # both are required before a word about an incident leaves the site.
    ASSISTANT_CLOUD_ENDPOINT: str = ""
    # FR-M12-05, task 6.3. A ~3B Q4 GGUF, ~2 GB. Absent by default: the model is
    # not in the repository and `build_narrator` degrades to the rule-based
    # narrator rather than failing, announcing which it chose.
    ASSISTANT_MODEL_PATH: str = "/srv/models/assistant-3b-q4.gguf"
    ASSISTANT_MODEL_CONTEXT: int = 4096
    # **Fewer threads than the host has, on purpose.** R15: the local model
    # competes with the detection pipeline, and a model given every core makes
    # eight cameras stutter while it writes a paragraph nobody is waiting on.
    ASSISTANT_MODEL_THREADS: int = 2
    ASSISTANT_MODEL_MAX_TOKENS: int = 512

    # ── Backup — FR-M13-08/08a, task 6.7 ──────────────────────────────────
    #: The **secondary disk**. A named volume in compose; a different physical
    #: disk in a real deployment, which is the whole point — a backup on the
    #: drive that fails with the database is not a backup.
    # ── M10's active-learning export (task 5.11, FR-M10-09b) ────────────────
    #
    # A separate root from `/backups` on purpose: the backup is the estate's
    # record and the export is a training set, they expire on different clocks
    # (180 days against 7 daily + 4 weekly), and one filling up must not take
    # the other with it.
    EXPORT_ROOT: str = "/exports"

    # ── M10 shadow mode (task 5.8, FR-M10-07) ────────────────────────────────
    #
    # Names the configuration a shadow run represents, so two candidate configs
    # over the same footage can be told apart in `shadow_alerts`. Empty means
    # unlabelled, which is fine for a single run and useless for a comparison.
    SHADOW_CONFIG_LABEL: str = ""

    # ── Database roles (migration 017) ───────────────────────────────────────
    #
    # `DATABASE_URL` is `nigraan_app`: DML, no DDL, no superuser, no BYPASSRLS,
    # and no UPDATE or DELETE on `audit_logs`. That constraint is what makes
    # FR-M01-02's RLS and NFR-SEC-11's append-only audit real rather than
    # decorative — a superuser bypasses both, which was measured before this
    # was built.
    #
    # Alembic connects as the owner instead; a role that can create and drop
    # tables is a role RLS cannot constrain. **`pg_dump` uses it too**: a
    # constrained role does not fail on a table it cannot read, it silently
    # omits it — and a backup missing tables still looks like a backup.
    OWNER_DATABASE_URL: str = ""
    # FR-M12-06 — the assistant's `GRANT SELECT`-only role. Empty means the
    # assistant falls back to the application role, which is the state before
    # this setting existed and should be flagged rather than assumed safe.
    READONLY_DATABASE_URL: str = ""
    BACKUP_ROOT: str = "/backups"
    #: FR-M13-08a. **On by default**, because the requirement's own drill clause
    #: — *"verify that a restored incident can still play its clip"* — cannot be
    #: satisfied without it. Turning it off is the requirement's other branch
    #: and is logged loudly every night.
    BACKUP_EVIDENCE: bool = True
    BACKUP_TIMEOUT_SECONDS: int = 900

    MINIO_ENDPOINT: str = "localhost:9000"

    # ── The video gateway (B14, `app/cameras/live.py`) ───────────────────────
    # MediaMTX: its control API, where each camera is registered as a path,
    # and its HLS server, whose files the API relays to the browser.
    VIDEO_GATEWAY_API: str = "http://rtsp:9997"
    VIDEO_GATEWAY_HLS: str = "http://rtsp:8888"
    # **The address a pre-signed URL is signed for, which is not the address the
    # API talks to.** Inside compose the API reaches MinIO at `minio:9000`, and
    # a URL signed for that host resolves nowhere in an operator's browser —
    # the link is valid, correctly signed, and useless (drift item **D50**).
    #
    # It cannot be fixed by rewriting the host in the string: an S3 v4 signature
    # covers the host header, so the signing client has to be built for the
    # public address. Hence a separate setting rather than a substitution.
    #
    # Empty means "sign for MINIO_ENDPOINT", which is right for every test and
    # for any caller inside the network. A deployment serving browsers sets it
    # to the host's reachable address — the same decision `LAN_HOST` makes, and
    # empty for the same reason: there is no sane default to guess.
    MINIO_PUBLIC_ENDPOINT: str = ""
    MINIO_ACCESS_KEY: str = "minioadmin"
    # MinIO's own well-known dev default. Overridden by docker-compose secrets
    # in Phase 1; never valid in a real deployment.
    MINIO_SECRET_KEY: str = "minioadmin"  # noqa: S105
    MINIO_BUCKET: str = "nigraan"


def allowed_origins(config: "Settings") -> list[str]:
    """`ALLOWED_ORIGINS`, plus `PUBLIC_URL`'s origin when one is set.

    Shared by the REST CORS middleware and the Socket.IO handshake, so a public
    address is allowed in both or neither: allowed in one only, the console
    loaded and its live updates were silently refused.
    """
    origins = list(config.ALLOWED_ORIGINS)
    public = config.PUBLIC_URL.strip().rstrip("/")
    if public:
        from urllib.parse import urlsplit

        parts = urlsplit(public)
        origin = f"{parts.scheme}://{parts.netloc}" if parts.scheme and parts.netloc else public
        if origin not in origins:
            origins.append(origin)
    return origins


def link_base(config: "Settings") -> str:
    """Where a link in an email points: the public address when there is one,
    else the console on this machine, which is all a developer's Mailpit needs."""
    public = config.PUBLIC_URL.strip().rstrip("/")
    if public:
        return public
    return config.ALLOWED_ORIGINS[0].rstrip("/") if config.ALLOWED_ORIGINS else ""


settings = Settings()
