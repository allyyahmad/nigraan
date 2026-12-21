"""The demo's conductor: a pre-flight check, then each chapter in turn.

    python scripts/demo_run.py            # or: make demo-run
    python scripts/demo_run.py --check    # the pre-flight check only
    python scripts/demo_run.py --chapters 4,6

It runs in a terminal beside the console and the phones. For each chapter it
says what to show and what to say, waits for Enter, then watches the system and
reports what happened and how long it took, so a presenter knows a step worked
before moving on, and finds out at once when it did not.

**It drives one thing only:** the switched-off **Recorded footage** camera, on
for the detection chapter and off again after it. Everything else is done by the
presenter, as it would be on a real shift; the script reads the API, as the
console does, and never writes to the database.

Standard library only, so it runs wherever Python does, without the backend's
packages. It talks to the API on 127.0.0.1:8000, which demo mode keeps on this
laptop.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = "http://127.0.0.1:8000/api/v1"
CONSOLE = "http://localhost:8080"
PASSWORD = "nigraan-dev-1234"  # noqa: S105 — the seeded development password, overridable
DEV_TOTP_SECRET = "NIGRAANDEVSEEDTOTPKEY234567ABCDE"  # noqa: S105 — published on purpose
FOOTAGE_CAMERA = "Recorded footage"
CLOSED = {"RESOLVED", "DISMISSED"}

OK, WARN, FAIL = "ok", "warn", "fail"
MARK = {OK: "[ OK ]", WARN: "[WARN]", FAIL: "[FAIL]"}


# ── settings ─────────────────────────────────────────────────────────────────


def env_file(path: Path) -> dict[str, str]:
    """A `.env`-style file as a dict; missing files are empty."""
    values: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip()
    return values


SETTINGS = {**env_file(ROOT / ".env"), **env_file(ROOT / ".env.demo")}


def totp(secret: str, at: float | None = None) -> str:
    """RFC 6238, as the authenticator app computes it."""
    key = base64.b32decode(secret.upper() + "=" * (-len(secret) % 8))
    counter = int((time.time() if at is None else at) // 30)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code:06d}"


# ── the API ──────────────────────────────────────────────────────────────────


class ApiError(Exception):
    pass


def request(method: str, path: str, token: str | None = None, body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{API}{path}", data=data, method=method)  # noqa: S310 — fixed http URL
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310
            raw = resp.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as err:
        raise ApiError(f"{method} {path}: {err.code}") from err
    except OSError as err:
        raise ApiError(f"{method} {path}: no answer ({err})") from err


#: A sign-in is kept this long: an access token lasts fifteen minutes.
KEEP_SIGN_IN_S = 600
_signed_in: dict[str, tuple[str, float]] = {}


def sign_in(who: str) -> str:
    """A bearer token for a seeded account, kept for ten minutes.

    **An authenticator code is accepted once** (RFC 6238 §5.2): signing in as the
    administrator twice in one thirty-second period is refused the second time.
    So a token is reused while it is fresh, and a spent code is followed by the
    next and the previous one (the server accepts a period either side), then a
    fresh period.
    """
    kept = _signed_in.get(who)
    if kept and time.monotonic() - kept[1] < KEEP_SIGN_IN_S:
        return kept[0]
    body: dict = {
        "email": f"{who}@nigraan.example",
        "password": SETTINGS.get("DEMO_PASSWORD", PASSWORD),
    }
    if who not in ("admin", "command"):
        token = request("POST", "/auth/login", body=body)["access_token"]
    else:
        secret = SETTINGS.get("DEMO_TOTP_SECRET", DEV_TOTP_SECRET)
        token = ""
        for attempt in range(2):
            for offset in (0, 30, -30):
                try:
                    body["totp_code"] = totp(secret, time.time() + offset)
                    token = request("POST", "/auth/login", body=body)["access_token"]
                    break
                except ApiError:
                    continue
            if token:
                break
            if attempt == 0:
                time.sleep(31 - time.time() % 30)  # every nearby code spent: the next period
        if not token:
            raise ApiError(f"cannot sign in as {who}: password or authenticator code refused")
    _signed_in[who] = (token, time.monotonic())
    return token


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def recent_incidents(token: str, since: datetime, **filters) -> list[dict]:
    query = "&".join(f"{k}={v}" for k, v in {"order": "recent", "page_size": 30, **filters}.items())
    items = request("GET", f"/incidents?{query}", token)["items"]
    return [i for i in items if parse_time(i["detection_time"]) >= since]


# ── output ───────────────────────────────────────────────────────────────────


def say(text: str = "") -> None:
    print(text, flush=True)


def line(state: str, text: str) -> None:
    say(f"  {MARK[state]} {text}")


def clock(moment: datetime) -> str:
    return moment.astimezone().strftime("%H:%M:%S")


def wait_for(what: str, check, timeout: float, every: float = 3.0):
    """Poll `check()` until it returns something, or the time runs out (then ask)."""
    while True:
        start = time.monotonic()
        say(f"  ... waiting for {what} (up to {int(timeout)} s)")
        while time.monotonic() - start < timeout:
            try:
                found = check()
            except ApiError as err:
                line(WARN, f"the API did not answer: {err}; trying again")
                found = None
            if found:
                return found
            time.sleep(every)
        answer = input(f"  Not seen in {int(timeout)} s. [r]etry, [s]kip? ").strip().lower()
        if answer != "r":
            return None


def pause(prompt: str = "Press Enter to start this chapter") -> None:
    input(f"\n  >> {prompt}... ")


# ── pre-flight ───────────────────────────────────────────────────────────────


def preflight() -> bool:
    say("\nPRE-FLIGHT")
    failed = False

    try:
        out = subprocess.run(  # noqa: S603 — fixed arguments
            ["docker", "compose", "ps", "--format", "{{.Service}} {{.Status}}"],  # noqa: S607
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        ).stdout.splitlines()
        down = [s for s in out if "Up" not in s]
        unhealthy = [s.split()[0] for s in out if "unhealthy" in s]
        if not out:
            line(FAIL, "Docker is not running, or the stack is not up: make demo-up")
            failed = True
        elif down:
            line(FAIL, f"services not running: {', '.join(s.split()[0] for s in down)}")
            failed = True
        elif unhealthy == ["pipeline"]:
            line(WARN, "the pipeline is unhealthy: no camera is streaming yet (start IP Webcam)")
        elif unhealthy:
            line(FAIL, f"unhealthy: {', '.join(unhealthy)}")
            failed = True
        else:
            line(OK, f"{len(out)} services up and healthy")
    except (OSError, subprocess.SubprocessError):
        line(FAIL, "docker is not available on this machine")
        return False

    try:
        with urllib.request.urlopen(f"{CONSOLE}/", timeout=10) as resp:  # noqa: S310
            line(OK if resp.status == 200 else FAIL, f"console answers at {CONSOLE}")
    except OSError:
        line(FAIL, f"no console at {CONSOLE}: make demo-up")
        failed = True
    try:
        urllib.request.urlopen(f"{API.removesuffix('/api/v1')}/docs", timeout=10)  # noqa: S310
        line(WARN, "the API is in development mode (/docs open): make demo-up for the demo")
    except urllib.error.HTTPError as err:
        line(OK if err.code == 404 else WARN, "demo mode: debug off, no reload")
    except OSError:
        line(FAIL, "the API does not answer on 127.0.0.1:8000")
        return False

    sys.path.insert(0, str(ROOT / "scripts"))
    from lan_address import lan_address  # noqa: PLC0415 — beside this script

    address = lan_address()
    signed_for = env_file(ROOT / ".env.lan").get("DEMO_LAN_ADDRESS")
    if address == "127.0.0.1":
        line(WARN, "this laptop is on no Wi-Fi: the phones cannot reach it")
    elif signed_for != address:
        line(
            WARN,
            f"the Wi-Fi address changed to {address}: run make demo-up again, then update the phones",
        )
    else:
        line(OK, f"phones' server: {address}:8080")

    try:
        operator = sign_in("operator")
    except ApiError as err:
        line(FAIL, f"cannot sign in as the operator: {err}")
        return False
    cameras = request("GET", "/cameras", operator)
    live = [c for c in cameras if c.get("is_active")]
    for camera in live:
        state = {"HEALTHY": OK, "DEGRADED": WARN}.get(camera["status"], FAIL)
        hint = {
            "DEGRADED": " (lower the phone's resolution to 640x480)",
            "OFFLINE": " (start IP Webcam)",
        }
        line(
            state,
            f"camera {camera['name']}: {camera['status'].lower()}{hint.get(camera['status'], '')}",
        )
        failed |= state == FAIL
    # `include_inactive`: the camera list leaves out a switched-off camera otherwise.
    footage = [
        c
        for c in request("GET", "/cameras?include_inactive=true", sign_in("admin"))
        if c["name"] == FOOTAGE_CAMERA
    ]
    if not footage:
        line(WARN, f"no {FOOTAGE_CAMERA} camera: make demo-reset-real")
    elif footage[0]["is_active"]:
        line(WARN, f"{FOOTAGE_CAMERA} is on: it should stay off until the detection chapter")
    else:
        line(OK, f"{FOOTAGE_CAMERA} camera ready, switched off")

    guards = request("GET", "/guards/on-duty", operator)
    if guards:
        line(OK, f"guards on duty: {', '.join(g['full_name'] for g in guards)}")
    else:
        line(WARN, "no guard on duty: sign in on a phone and go on duty")

    queue = request("GET", "/incidents?status=PENDING_VERIFICATION&page_size=5", operator)
    if queue["total"] == 0:
        line(OK, "the queue is empty")
    else:
        names = ", ".join(
            f"{i['crime_class'].replace('_', ' ').lower()} ({i['priority'].lower()})"
            for i in queue["items"]
        )
        line(
            WARN,
            f"{queue['total']} alert(s) waiting: {names}; "
            "dismiss them, or make demo-reset-real for an empty queue",
        )

    smtp = SETTINGS.get("SMTP_HOST", "")
    line(
        OK if smtp and smtp != "mailpit" else WARN,
        f"email: {smtp or 'Mailpit only, no real email'}",
    )

    timings = []
    for _ in range(5):
        start = time.monotonic()
        request("GET", "/system/status", operator)
        timings.append(time.monotonic() - start)
    slowest = max(timings)
    line(
        OK if slowest < 1 else WARN,
        f"API answers in {slowest:.2f} s at most"
        + ("" if slowest < 1 else ": the laptop is busy; wait two minutes after a reset"),
    )

    say("")
    line(FAIL if failed else OK, "ready" if not failed else "fix the [FAIL] lines first")
    return not failed


# ── chapters ─────────────────────────────────────────────────────────────────


@dataclass
class Result:
    chapter: str
    state: str
    detail: str


def chapter_setup(ctx: dict) -> Result:
    say("\n1. SETTING UP THE ESTATE  (admin, live)")
    say("   Show: sign in as admin with the code; Accounts > add a person with a real email;")
    say("         Cameras > Add camera > paste the phone's RTSP address > Test connection > Save;")
    say(
        "         Zones > New zone on that camera, on the floor, hours that include now, Restricted, HIGH."
    )
    say('   Say:  "The people who run the estate set it up themselves, from day one."')
    admin = sign_in("admin")
    users = len(request("GET", "/admin/users", admin))
    zones = {z["zone_id"] for z in request("GET", "/zones", admin)}
    pause("Press Enter when the admin steps are done")
    admin = sign_in("admin")
    added_users = len(request("GET", "/admin/users", admin)) - users
    new_zones = [z for z in request("GET", "/zones", admin) if z["zone_id"] not in zones]
    line(OK if added_users > 0 else WARN, f"{added_users} account(s) added")
    line(
        OK if new_zones else WARN,
        f"{len(new_zones)} zone(s) drawn" + (f": {new_zones[0]['name']}" if new_zones else ""),
    )
    return Result(
        "Setup", OK if new_zones else WARN, f"{added_users} account(s), {len(new_zones)} zone(s)"
    )


def chapter_intrusion(ctx: dict) -> Result:
    say("\n2. INTRUSION, A RULE  (live)")
    say("   Show: someone walks into the zone in front of the camera; then around its edge.")
    say(
        '   Say:  "Person, place and time: a fixed rule, more accurate and explainable than AI for trespass."'
    )
    pause()
    since = datetime.now(timezone.utc)
    operator = sign_in("operator")
    found = wait_for(
        "an Intrusion alert",
        lambda: next(
            (i for i in recent_incidents(operator, since) if i["source"] == "ZONE_RULE"), None
        ),
        180,
    )
    if not found:
        return Result("Intrusion", FAIL, "no intrusion alert")
    took = (parse_time(found["detection_time"]) - since).total_seconds()
    line(
        OK,
        f"{found['priority']} Intrusion at {clock(parse_time(found['detection_time']))}, {took:.0f} s after Enter",
    )
    ctx["incident"] = found["incident_id"]
    return Result("Intrusion", OK, f"{found['priority']} alert {took:.0f} s after Enter")


def chapter_response(ctx: dict) -> Result:
    say("\n3. RESPONSE ON THE GUARD'S PHONE  (live)")
    say("   Show: Verify (two steps), Dispatch to the nearest guard; on the phone: the assignment")
    say("         (a push if the phone is locked), Accept, On scene, Resolve with an outcome.")
    say(
        '   Say:  "From the alert to a guard on the way in seconds; every step is timed and recorded."'
    )
    incident = ctx.get("incident")
    if not incident:
        return Result("Response", WARN, "no incident from chapter 2 to follow")
    pause()
    operator = sign_in("operator")
    seen: dict[str, datetime] = {}
    detected = None

    def progress():
        nonlocal detected
        detail = request("GET", f"/incidents/{incident}", operator)
        detected = parse_time(detail["detection_time"])
        for event in detail.get("events", []):
            status = event.get("new_status")
            if status and status not in seen:
                seen[status] = parse_time(event["ts"])
                line(
                    OK,
                    f"{status.replace('_', ' ').lower():<22} {(seen[status] - detected).total_seconds():6.0f} s after the alert",
                )
        return detail["status"] in CLOSED or None

    done = wait_for("the incident to be resolved", progress, 600, every=2)
    state = OK if done and "ON_SCENE" in seen else WARN
    reached = (
        f"guard on scene {(seen['ON_SCENE'] - detected).total_seconds():.0f} s after the alert"
        if "ON_SCENE" in seen and detected
        else "not resolved"
    )
    return Result("Response", state, reached)


def set_footage(on: bool) -> bool:
    admin = sign_in("admin")
    footage = next(
        (
            c
            for c in request("GET", "/cameras?include_inactive=true", admin)
            if c["name"] == FOOTAGE_CAMERA
        ),
        None,
    )
    if footage is None:
        return False
    request("PATCH", f"/cameras/{footage['camera_id']}", admin, {"is_active": on})
    return True


def chapter_detection(ctx: dict) -> Result:
    say(f"\n4. THE AI DETECTING CRIMES  ({FOOTAGE_CAMERA})")
    say("   Show: the camera coming on; the alert, full size; the keyframes with blurred faces;")
    say("         a dismissal with a reason and the 10-second Undo.")
    say('   Say:  "Real fights are not on cue, so this camera replays staged footage, as a camera')
    say('          stream; the same models decide, live."')
    pause(f"Press Enter to switch {FOOTAGE_CAMERA} on")
    since = datetime.now(timezone.utc)
    if not set_footage(True):
        return Result("Detection", FAIL, f"no {FOOTAGE_CAMERA} camera: make demo-reset-real")
    line(OK, f"{FOOTAGE_CAMERA} switched on; the models need about a minute to start on it")
    try:
        operator = sign_in("operator")
        footage = next(
            c for c in request("GET", "/cameras", operator) if c["name"] == FOOTAGE_CAMERA
        )

        def named():
            for i in recent_incidents(operator, since, camera_id=footage["camera_id"]):
                if i["source"] == "MODEL" and i["crime_class"] not in ("UNCLASSIFIED",):
                    return i
            return None

        found = wait_for("a named detection", named, 420, every=4)
        if not found:
            return Result("Detection", FAIL, "no named detection")
        took = (parse_time(found["detection_time"]) - since).total_seconds()
        line(
            OK,
            f"{found['priority']} {found['crime_class']} at {found['confidence']:.0%} confidence, {took:.0f} s after switching on",
        )
        pause("Press Enter when the chapter is done, to switch the camera off")
        return Result(
            "Detection", OK, f"{found['priority']} {found['crime_class']} {found['confidence']:.0%}"
        )
    finally:
        set_footage(False)
        line(OK, f"{FOOTAGE_CAMERA} switched off again")


def chapter_panic(ctx: dict) -> Result:
    say("\n5. A GUARD'S PANIC  (live)")
    say("   Show: on the guard's phone, hold Press to raise the alarm; the CRITICAL dialog on")
    say(
        "         both consoles; the nearest other guard dispatched by the system; the alert email."
    )
    say('   Say:  "A guard in trouble reaches everyone at once, with no one deciding first."')
    pause()
    since = datetime.now(timezone.utc)
    operator = sign_in("operator")
    found = wait_for(
        "a panic",
        lambda: next(
            (i for i in recent_incidents(operator, since) if i["source"] == "PANIC"), None
        ),
        180,
    )
    if not found:
        return Result("Panic", FAIL, "no panic raised")
    took = (parse_time(found["detection_time"]) - since).total_seconds()
    line(
        OK,
        f"CRITICAL panic at {clock(parse_time(found['detection_time']))}, {took:.0f} s after Enter",
    )

    def sent():
        detail = request("GET", f"/incidents/{found['incident_id']}", operator)
        return detail if detail.get("guard_id") else None

    dispatched = wait_for("the system to send a guard", sent, 60, every=2)
    line(
        OK if dispatched else WARN,
        "a guard was sent by the system"
        if dispatched
        else "no guard sent: is another guard on duty?",
    )
    return Result(
        "Panic",
        OK if dispatched else WARN,
        "raised and dispatched" if dispatched else "raised, not dispatched",
    )


def chapter_camera_lost(ctx: dict) -> Result:
    say("\n6. A CAMERA LOST  (live)")
    say("   Show: stop IP Webcam on a camera phone; the Camera offline alert; start it again.")
    say('   Say:  "Losing sight of a place is a security event, not a maintenance ticket."')
    pause()
    since = datetime.now(timezone.utc)
    operator = sign_in("operator")
    found = wait_for(
        "a Camera offline alert",
        lambda: next(
            (i for i in recent_incidents(operator, since) if i["crime_class"] == "CAMERA_OFFLINE"),
            None,
        ),
        180,
    )
    if not found:
        return Result("Camera lost", FAIL, "no camera-offline alert")
    took = (parse_time(found["detection_time"]) - since).total_seconds()
    line(OK, f"Camera offline raised {took:.0f} s after Enter")
    say("  Now start IP Webcam again.")

    def back():
        cams = request("GET", "/cameras", operator)
        camera = next((c for c in cams if c["camera_id"] == found["camera_id"]), None)
        return camera if camera and camera["status"] == "HEALTHY" else None

    healthy = wait_for("the camera to come back", back, 180)
    line(
        OK if healthy else WARN,
        "the camera is back and healthy" if healthy else "the camera is still not healthy",
    )
    return Result(
        "Camera lost",
        OK,
        f"alert {took:.0f} s after Enter" + ("" if healthy else ", camera not back"),
    )


def chapter_review(ctx: dict) -> Result:
    say("\n7. REVIEW AND MANAGEMENT  (command or manager)")
    say(
        "   Show: Analytics (headline figures, Print summary); Assistant > Reports: a Day report and a"
    )
    say(
        "         Camera report, Print or save as PDF; one question under Ask; the Audit log in words; Status."
    )
    say('   Say:  "Every action is on the record, in plain words, and reports print in one click."')
    pause()
    operator = sign_in("operator")
    today = datetime.now().strftime("%Y-%m-%d")
    report = request("GET", f"/assistant/reports/day?day={today}", operator)
    line(OK, f"today's report: {report['figures'][0]['value']} incidents raised")
    return Result("Review", OK, report["title"])


CHAPTERS = [
    ("1", chapter_setup),
    ("2", chapter_intrusion),
    ("3", chapter_response),
    ("4", chapter_detection),
    ("5", chapter_panic),
    ("6", chapter_camera_lost),
    ("7", chapter_review),
]


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="the pre-flight check only")
    parser.add_argument("--chapters", help="which chapters, e.g. 2,3,5 (default: all)")
    args = parser.parse_args()

    ready = preflight()
    if args.check:
        return 0 if ready else 1
    if not ready and input("\nStart anyway? [y/N] ").strip().lower() != "y":
        return 1

    wanted = set(args.chapters.split(",")) if args.chapters else {key for key, _ in CHAPTERS}
    ctx: dict = {}
    results: list[Result] = []
    for key, chapter in CHAPTERS:
        if key not in wanted:
            continue
        try:
            results.append(chapter(ctx))
        except ApiError as err:
            line(FAIL, str(err))
            results.append(Result(chapter.__name__, FAIL, str(err)))
        except KeyboardInterrupt:
            say("\nStopped.")
            break

    say("\nSUMMARY")
    for result in results:
        line(result.state, f"{result.chapter:<12} {result.detail}")
    return 0 if all(r.state != FAIL for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
