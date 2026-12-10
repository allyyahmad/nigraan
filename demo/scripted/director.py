"""Scripted demo director (DEMO ONLY, local). Plays demo_config.json against the 4-camera reel.

    (from nigraan-backend, with the demo environment and DEMO_MODE=true)
    (start_demo.ps1 runs it)

Idle until "Start Demo" (button, or `demo.ps1 start`). A start restarts the reel at 0:00 and then, once:
  * at each crime's moment publishes the detection on that camera (modality "demo-script:scripted"),
    so the incident, alert, evidence, verify, dispatch and guard app all run for real;
  * keeps that tile red with the crime's name for as long as the crime is on screen;
  * marks the incident scripted (audit log DEMO_SCRIPTED_DETECTION, Redis demo:incidents) and gives
    it the whole crime video as evidence, and the people in the crime frame to choose from;
  * as the suspect walks through each of his windows, records his sighting there (picture, camera,
    time), so the trail builds in the order the reel plays.
"Reset Demo" deletes the scripted incidents and sightings, ends lookouts and clears the trail.
"""
from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import CLIPS, OUT, QUAD, TAGGED, WORK  # noqa: E402

import redis.asyncio as aioredis  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.demo import scripted as keys  # noqa: E402
from app.evidence.storage import ObjectStore  # noqa: E402
from app.models.incident import CrimeClass, IncidentSource  # noqa: E402
from app.pipeline.events import DetectionEvent, publish  # noqa: E402

HERE = Path(__file__).resolve().parent
CFG = json.loads((HERE / "demo_config.json").read_text(encoding="utf8"))
MANIFEST = json.loads((OUT / "manifest.json").read_text(encoding="utf8"))
LOOP = float(CFG["loop_seconds"])
GUARDS = {
    "guard@nigraan.example": (33.5305, 73.0945),          # Imran Shah, Phase 4 entrance
    "guard.phase5@nigraan.example": (33.5232, 73.1030),   # Ali Raza, Phase 5 gate
    "guard.phase6@nigraan.example": (33.5128, 73.1095),   # Usman Tariq, Phase 6 gate
    "guard.phase7@nigraan.example": (33.5270, 73.1182),   # Hamza Khan, Phase 7 gate
}
(WORK / "logs").mkdir(parents=True, exist_ok=True)
LOG = open(WORK / "logs" / "director.log", "a", encoding="utf8", buffering=1)
ENGINE = create_async_engine(settings.OWNER_DATABASE_URL)
STORE = ObjectStore()
OPEN = "('PENDING_VERIFICATION','VERIFIED','DISPATCHED','ACKNOWLEDGED','ON_SCENE')"


def log(*a):
    line = datetime.now().strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    LOG.write(line + "\n")


async def sql(statement: str, **params):
    async with ENGINE.begin() as conn:
        return await conn.execute(text(statement), params)


class ReelClock:
    """Where the reel really is, read off the picture: the cam-01 stream matched against every frame of the reel.

    Neither the wall clock nor the player's own counters held: the player fell behind on every loop, and
    its time and frame counters ran up to a minute ahead of what was actually being streamed. The picture
    is what the operator sees, so the picture decides. Every second of cam-01's track is different footage.
    """

    def __init__(self):
        import threading
        import cv2
        import numpy as np
        self.cv2, self.np = cv2, np
        cache = OUT / "reel_signatures.npy"
        reel = QUAD / "quad.mp4"
        if cache.exists() and cache.stat().st_mtime > reel.stat().st_mtime:
            self.sigs = np.load(cache)
        else:
            cap, rows = cv2.VideoCapture(str(reel)), []
            while True:
                ok, f = cap.read()
                if not ok:
                    break
                rows.append(self.signature(f[:360, :640]))
            self.sigs = np.stack(rows)
            np.save(cache, self.sigs)
        self.fps = len(self.sigs) / LOOP
        self.latest = None
        threading.Thread(target=self._read, daemon=True).start()

    def signature(self, frame):
        g = self.cv2.cvtColor(self.cv2.resize(frame, (32, 18), interpolation=self.cv2.INTER_AREA), self.cv2.COLOR_BGR2GRAY).astype("float32").ravel()
        g -= g.mean()
        return g / (self.np.linalg.norm(g) + 1e-6)

    def _read(self):
        while True:
            cap = self.cv2.VideoCapture("rtsp://localhost:8554/cam-01", self.cv2.CAP_FFMPEG,
                                        [self.cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 4000, self.cv2.CAP_PROP_READ_TIMEOUT_MSEC, 4000])
            while cap.isOpened():
                ok, f = cap.read()
                if not ok:
                    break
                self.latest = (f, time.time())
            cap.release()
            time.sleep(1)

    def position(self, expected: float | None = None) -> tuple[float, float] | None:
        """(seconds into the reel, when that frame was on the stream), or None.

        Near where we expect to be first (some quiet moments look alike); a jump elsewhere (a restart,
        the loop wrapping) is believed only when two readings in a row agree on it.
        """
        if self.latest is None or time.time() - self.latest[1] > 3:
            return None
        frame, at = self.latest
        scores = self.sigs @ self.signature(self.cv2.resize(frame, (640, 360)))
        n = len(scores)
        if expected is not None:
            centre = int(expected * self.fps) % n
            window = [(centre + d) % n for d in range(-int(8 * self.fps), int(8 * self.fps) + 1)]
            local = max(window, key=lambda i: scores[i])
            if scores[local] >= 0.85:
                self.pending = None
                return local / self.fps, at
        idx = int(scores.argmax())
        if scores[idx] < 0.85:
            return None
        pos = idx / self.fps
        pending = getattr(self, "pending", None)
        self.pending = (pos, at)
        if pending is not None and abs((pos - pending[0]) - (at - pending[1])) < 3:
            self.pending = None
            return pos, at
        return None


def item(video: str) -> dict:
    return next(p for p in CFG["playlist"] if p["video"] == video)


def duration(video: str) -> float:
    import cv2
    tagged = TAGGED / f"a{video[1:]}_tag.avi"
    path = str(tagged if tagged.exists() else CLIPS / f"a{video[1:]}.mp4")
    c = cv2.VideoCapture(path)
    d = c.get(cv2.CAP_PROP_FRAME_COUNT) / c.get(cv2.CAP_PROP_FPS)
    c.release()
    return d


class Director:
    def __init__(self, redis):
        self.r = redis
        self.cams: dict[str, str] = {}     # "cam-01" -> camera_id
        self.run: dict | None = None       # the current run, or None when idle
        self.next_guards = 0.0

    async def setup(self):
        rows = (await sql("select camera_id::text, name from cameras where is_active")).all()
        by_name = {name: cid for cid, name in rows}
        for key, name in CFG["cameras"].items():
            assert name in by_name, f"camera {name!r} not found ({list(by_name)})"
            self.cams[key] = by_name[name]
        # The evidence videos and the crops, once into the object store.
        for crime in CFG["crimes"]:
            v = crime["video"]
            STORE.put(f"demo/evidence/{v}.mp4", (OUT / f"evidence_{v}.mp4").read_bytes(), "video/mp4")
        for f in (OUT / "crops").glob("*.jpg"):
            STORE.put(f"demo/crops/{f.name}", f.read_bytes(), "image/jpeg")
        self.durations = {c["video"]: duration(c["video"]) for c in CFG["crimes"]}
        log("director ready; cameras:", self.cams)

    # ---- commands -------------------------------------------------------------------------
    async def start(self):
        """Restart the reel at 0:00, without stopping the director: the picture clock picks the new run up."""
        log("START: restarting the reel")
        await self.r.delete(keys.TRAIL, keys.SUSPECT)
        await self.r.set("demo:restarting", "1", ex=60)   # the health check raises no 'camera offline' for this blink
        self.run = None
        self.hold_until = time.time() + 10                # ignore the old picture while the player restarts
        started = time.time()

        async def restart():
            # Only the player: MediaMTX restarts it at once (runOnInitRestart) and stays up itself, so the
            # cameras blink for a second instead of going offline while the whole server restarts.
            await asyncio.to_thread(subprocess.run, ["docker", "exec", "nigraan-rtsp-1", "sh", "-c", "pkill ffmpeg"], capture_output=True)
            log("reel restarted; the fight comes about 24 s after the picture returns")
            # Undecided alerts from the round before the restart: not part of the new take.
            stale = [r[0] for r in (await sql("select incident_id::text from incidents where status = 'PENDING_VERIFICATION' "
                                               "and crime_class in ('Fighting','Robbery')")).all()]
            stale = [i for i in stale if await self.r.sismember(keys.INCIDENTS, i)]
            if stale:
                await self.delete_incidents(stale)
                log(f"cleared {len(stale)} undecided alert(s) from before the restart")
        asyncio.create_task(self.guarded(restart()))
        asyncio.create_task(self.guarded(self.clear_restart_offline(started)))

    async def clear_restart_offline(self, since: float):
        """The restart blinks the cameras; the 'camera offline' alerts it causes are not part of the story."""
        for _ in range(4):
            await asyncio.sleep(10)
            await sql(f"""with gone as (update incidents set status='DISMISSED', dismissal_reason='CAMERA_ARTEFACT'
                          where crime_class='CAMERA_OFFLINE' and status in {OPEN} and detection_time >= to_timestamp(:t) - interval '5 seconds'
                          returning incident_id)
                          insert into audit_logs (log_id, user_id, action, ip_address, ts, details)
                          select gen_random_uuid(), null, 'BULK_DISMISS_TEST_DATA', 'localhost', now(),
                          jsonb_build_object('count', count(*), 'reason', 'camera-offline alerts caused by the demo video restart')
                          from gone having count(*) > 0""", t=since)

    async def clear_run_data(self):
        await self.r.delete(keys.TRAIL, keys.SUSPECT)
        self.run = None

    async def delete_incidents(self, ids: list[str]):
        async with ENGINE.begin() as conn:
            await conn.execute(text("set local lock_timeout = '5s'"))
            for table in ("incident_events", "evidence_records", "notifications", "person_sightings", "panic_alerts"):
                await conn.execute(text(f"delete from {table} where incident_id = any(cast(:ids as uuid[]))"), {"ids": ids})
            await conn.execute(text("delete from incidents where incident_id = any(cast(:ids as uuid[]))"), {"ids": ids})
        for i in ids:
            await self.r.srem(keys.INCIDENTS, i)
            await self.r.delete(keys.INCIDENT.format(id=i), f"lookout:{i}")

    async def reset(self):
        log("RESET: deleting scripted incidents and sightings")
        ids = [i.decode() if isinstance(i, bytes) else i for i in await self.r.smembers(keys.INCIDENTS)]
        sightings = [s.decode() if isinstance(s, bytes) else s for s in await self.r.smembers("demo:sightings")]
        persons = [p.decode() if isinstance(p, bytes) else p for p in await self.r.smembers("demo:persons")]
        async def step(name, statement, **params):
            t0 = time.time()
            try:
                async with ENGINE.begin() as conn:
                    await conn.execute(text("set local lock_timeout = '5s'"))
                    await conn.execute(text(statement), params)
            except Exception as error:
                log(f"   reset step {name} failed: {type(error).__name__} {str(error)[:160]}")
            if time.time() - t0 > 1:
                log(f"   reset step {name} took {time.time() - t0:.1f}s")
        if ids:
            for table in ("incident_events", "evidence_records", "notifications", "person_sightings", "panic_alerts"):
                await step(table, f"delete from {table} where incident_id = any(cast(:ids as uuid[]))", ids=ids)
            await step("incidents", "delete from incidents where incident_id = any(cast(:ids as uuid[]))", ids=ids)
        if sightings:
            await step("sightings", "delete from person_sightings where sighting_id = any(cast(:s as uuid[]))", s=sightings)
        if persons:
            await step("persons", "delete from persons where person_id = any(cast(:p as uuid[])) and not exists "
                                  "(select 1 from person_sightings s where s.person_id = persons.person_id)", p=persons)
        await step("dismiss others", f"""with gone as (update incidents set status='DISMISSED', dismissal_reason='OTHER'
            where status in {OPEN} returning incident_id)
            insert into audit_logs (log_id, user_id, action, ip_address, ts, details)
            select gen_random_uuid(), null, 'BULK_DISMISS_TEST_DATA', 'localhost', now(),
            jsonb_build_object('count', count(*), 'reason', 'scripted demo reset') from gone having count(*) > 0""")
        await step("guards", "update users set duty_status='ON_DUTY' where duty_status='ON_SCENE'")
        await step("audit", "insert into audit_logs (log_id, user_id, action, ip_address, ts, details) values "
                            "(gen_random_uuid(), null, 'DEMO_RESET', 'localhost', now(), cast(:d as jsonb))",
                   d=json.dumps({"scripted_incidents_deleted": len(ids)}))
        stale = [k async for k in self.r.scan_iter("demo:incident:*", count=5000)] + [k async for k in self.r.scan_iter("lookout:*", count=5000)]
        if stale:
            await self.r.delete(*stale)
        await self.r.delete(keys.INCIDENTS, keys.TRAIL, keys.SUSPECT, "demo:sightings", "demo:persons")
        self.run = None
        log(f"RESET done: {len(ids)} incidents, {len(sightings)} sightings removed")

    # ---- the run --------------------------------------------------------------------------
    async def fire(self, crime: dict):
        cam = item(crime["video"])["camera"]
        k = CrimeClass[crime["crime_class"]].value
        # Being worked on (verified, dispatched, on scene): keep it, no duplicate.
        busy = (await sql("select 1 from incidents where camera_id = cast(:c as uuid) and crime_class = :k "
                          "and status in ('VERIFIED','DISPATCHED','ACKNOWLEDGED','ON_SCENE') limit 1", c=self.cams[cam], k=k)).first()
        if busy:
            log(f"{crime['label']} on screen again; its alert is being handled, so no duplicate")
            return
        # Never decided: replace it with a fresh alert, so the alert (and its sound) always comes with the crime.
        stale = [r[0] for r in (await sql("select incident_id::text from incidents where camera_id = cast(:c as uuid) and crime_class = :k "
                                          "and status = 'PENDING_VERIFICATION'", c=self.cams[cam], k=k)).all()]
        if stale:
            await self.delete_incidents(stale)
            log(f"replaced {len(stale)} undecided {crime['label']} alert(s) with a fresh one")
        t = datetime.now(timezone.utc)
        event = DetectionEvent(camera_id=uuid.UUID(self.cams[cam]), source=IncidentSource.MODEL,
                               crime_class=CrimeClass[crime["crime_class"]], confidence=crime["confidence"],
                               detection_time=t, event_onset_time=t - timedelta(seconds=0.5),
                               bbox=tuple(crime["bbox"]) if crime.get("bbox") else None, modality="demo-script:scripted")
        mid = await publish(self.r, event)
        log(f"published {crime['crime_class']} {crime['confidence']} on {CFG['cameras'][cam]} ({mid})")
        asyncio.create_task(self.guarded(self.adopt(crime, cam, t)))

    async def guarded(self, job):
        try:
            await job
        except Exception as error:
            log("error in background job:", type(error).__name__, str(error)[:400])

    async def adopt(self, crime: dict, cam: str, t: datetime):
        """Find the incident the detection became; mark it scripted; give it its people and its full video."""
        incident_id = None
        for _ in range(60):
            row = (await sql("select incident_id::text from incidents where camera_id = cast(:c as uuid) and crime_class = :k "
                             "and detection_time between :a and :b order by detection_time desc limit 1",
                             c=self.cams[cam], k=CrimeClass[crime["crime_class"]].value, a=t - timedelta(seconds=2), b=t + timedelta(seconds=2))).first()
            if row:
                incident_id = row[0]
                break
            await asyncio.sleep(0.5)
        if not incident_id:
            log("!! no incident appeared for", crime["crime_class"])
            return
        v = crime["video"]
        await self.r.sadd(keys.INCIDENTS, incident_id)
        await self.r.set(keys.INCIDENT.format(id=incident_id), json.dumps(
            {"video": v, "crime_class": crime["crime_class"], "onset_s": crime["starts_at"], "clip_key": f"demo/evidence/{v}.mp4",
             "run_id": self.run["run_id"] if self.run else None}))
        if self.run is not None:
            self.run["markers"][incident_id] = crime["starts_at"]
        await sql("insert into audit_logs (log_id, user_id, action, ip_address, ts, details) values "
                  "(gen_random_uuid(), null, 'DEMO_SCRIPTED_DETECTION', 'localhost', now(), cast(:d as jsonb))",
                  d=json.dumps({"incident_id": incident_id, "crime_class": crime["crime_class"], "camera": CFG["cameras"][cam],
                                "video": CFG["videos"][v], "note": "scripted demo detection, not a model decision; exclude from evaluation"}))
        log(f"incident {incident_id[:8]} marked scripted")
        # The people in the crime frame, to choose whom to follow.
        for n, person in enumerate(MANIFEST["crimes"].get(v, [])):
            sid = await self.sighting(cam, t + timedelta(seconds=float(person.get("offset", 0))), person["file"], person["bbox"],
                                      incident_id=incident_id, score=None)
            if person.get("suspect"):
                await self.r.sadd(keys.SUSPECT, sid)
                log(f"   suspect candidate {sid[:8]} on {CFG['cameras'][cam]}")

    async def sighting(self, cam: str, ts: datetime, crop: str, bbox, *, incident_id=None, score=None) -> str:
        pid, sid = str(uuid.uuid4()), str(uuid.uuid4())
        async with ENGINE.begin() as conn:
            await conn.execute(text("insert into persons (person_id, first_seen, last_seen, created_at) values (cast(:p as uuid), :t, :t, now())"),
                               {"p": pid, "t": ts})
            await conn.execute(text("insert into person_sightings (sighting_id, person_id, camera_id, ts, snapshot_url, bbox, cosine_score, "
                                    "is_new_identity, incident_id, created_at) values (cast(:s as uuid), cast(:p as uuid), cast(:c as uuid), :t, "
                                    ":u, cast(:b as jsonb), :sc, :new, cast(:i as uuid), now())"),
                               {"s": sid, "p": pid, "c": self.cams[cam], "t": ts, "u": f"demo/crops/{crop}", "b": json.dumps(bbox),
                                "sc": score, "new": score is None, "i": incident_id})
        await self.r.sadd("demo:sightings", sid)
        await self.r.sadd("demo:persons", pid)
        return sid

    async def follow(self):
        """Follow the reel by its picture: pick up loops, restarts and any lag."""
        if time.time() < getattr(self, "hold_until", 0):
            return
        expected = ((time.time() - self.run["loop_start"]) % LOOP) if self.run else None
        found = await asyncio.to_thread(self.clock.position, expected)
        if found is None:
            return
        pos, at = found
        start = at - pos
        if self.run is None:
            self.run = {"run_id": uuid.uuid4().hex[:8], "loop_start": start, "loop_k": 0, "fired": set(), "seen": set(),
                        "markers": {}, "pos": pos}
            log(f"following the picture: reel at {pos:.1f}s")
            return
        if pos + 30 < self.run["pos"]:          # wrapped round to the start (a new loop, or Start pressed)
            self.run["loop_k"] += 1
            log(f"loop {self.run['loop_k']} began")
        self.run["loop_start"], self.run["pos"] = start, pos

    async def tick(self):
        now = time.time()
        if CFG.get("auto_follow") and now >= getattr(self, "next_follow", 0):
            self.next_follow = now + 2
            await self.follow()
        tiles, status, pos = [], "idle", None
        if self.run:
            pos = now - self.run["loop_start"]
            loop_k = self.run.get("loop_k", 0) + int(pos // LOOP)
            p = pos % LOOP
            live = loop_k == 0 or not CFG.get("fire_once_per_start", True)
            status = "running" if live else "finished"
            if live:
                for c in CFG["crimes"]:
                    pl = item(c["video"])
                    start, end = pl["at"] + c["starts_at"], pl["at"] + self.durations[c["video"]]
                    key = (loop_k, c["video"])
                    if start <= p < start + 10 and key not in self.run["fired"]:
                        self.run["fired"].add(key)
                        await self.fire(c)
                    if start <= p < end:
                        tiles.append({"camera_id": self.cams[pl["camera"]], "label": c["label"], "crime_class": c["crime_class"]})
                for video in CFG["suspect"]["trail_order"]:
                    pl = item(video)
                    for n, shot in enumerate(MANIFEST["suspect"][video]):
                        at = pl["at"] + shot["at"]
                        key = (loop_k, video, n)
                        if at <= p < at + 10 and key not in self.run["seen"]:
                            self.run["seen"].add(key)
                            ts = datetime.now(timezone.utc)
                            sid = await self.sighting(pl["camera"], ts, shot["file"], shot["bbox"], score=0.91 - 0.02 * n)
                            trail = json.loads(await self.r.get(keys.TRAIL) or "[]")
                            trail.append({"sighting_id": sid, "camera_id": self.cams[pl["camera"]], "ts": ts.isoformat(), "score": 0.91 - 0.02 * n})
                            await self.r.set(keys.TRAIL, json.dumps(trail[-64:]))
                            log(f"suspect seen on {CFG['cameras'][pl['camera']]} ({video} @{shot['at']}s)")
        await self.r.set(keys.STATE, json.dumps({
            "enabled": True, "status": status, "run_id": self.run["run_id"] if self.run else None,
            "loop_position": round(pos % LOOP, 1) if pos is not None else None, "loop_seconds": LOOP,
            "tiles": tiles, "markers": self.run["markers"] if self.run else {},
        }), ex=10)
        if now >= self.next_guards:
            lat = " ".join(f"when '{e}' then {a}" for e, (a, _) in GUARDS.items())
            lng = " ".join(f"when '{e}' then {b}" for e, (_, b) in GUARDS.items())
            emails = ",".join(f"'{e}'" for e in GUARDS)
            await sql(f"update users set last_lat = case email {lat} end, last_lng = case email {lng} end, last_position_at = now() "
                      f"where email in ({emails}) and duty_status in ('ON_DUTY','ON_SCENE')")
            self.next_guards = now + 5

    async def main(self):
        # One director only: a second copy (start.ps1 run twice) would overwrite this one's state.
        import os
        me = f"{os.getpid()}"
        for _ in range(25):   # a lock left by a director that was just stopped expires within 15 s
            if await self.r.set("demo:director", me, nx=True, ex=15):
                break
            await asyncio.sleep(1)
        else:
            log(f"another director is running (pid {await self.r.get('demo:director')}); this copy exits")
            return
        async def keep_lock():
            while True:
                await self.r.set("demo:director", me, ex=15)
                await asyncio.sleep(5)
        asyncio.create_task(keep_lock())
        await self.setup()
        self.clock = await asyncio.to_thread(ReelClock)
        log(f"reel clock ready: {len(self.clock.sigs)} frames")
        while True:
            try:
                cmd = await self.r.lpop(keys.COMMANDS)
                if cmd:
                    cmd = cmd.decode() if isinstance(cmd, bytes) else cmd
                    if cmd == "start":
                        await self.start()
                    elif cmd == "reset":
                        await self.reset()
                await self.tick()
            except Exception as error:   # never die mid-demo: say what happened and carry on
                log("error:", type(error).__name__, str(error)[:300])
                await asyncio.sleep(1)
            await asyncio.sleep(0.25)


if __name__ == "__main__":
    asyncio.run(Director(aioredis.from_url(settings.REDIS_URL)).main())
