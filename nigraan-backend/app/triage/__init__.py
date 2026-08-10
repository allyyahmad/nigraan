"""M06 — Triage consumer.

Runs as a DEDICATED PROCESS, not inside a uvicorn worker. Reads the Redis
Stream `detection` via a consumer group with acknowledgement, turns events
into Incident rows, and emits over Socket.IO.

Why a separate process: pub/sub inside web workers duplicates incidents
across workers and loses events on restart. See BDR-004.
"""
