"""Real-time transport — the Socket.IO server and its lifecycle.

**Why this package exists.** `MODULES_v2.md` names two socket files: the
handshake validator in M01 (`app/auth/socket_auth.py`) and the emitter in M06
(`app/incidents/socketio_emitter.py`). Neither is the server itself, which both
of them need and neither owns — M01 must not import M06's emitter to reach it,
and M06 must not import M01's validator for the same reason.

So the server instance lives here, in a module that depends on neither. It is
infrastructure, not a module in the M01–M13 sense, and it is the only place in
the codebase that imports `socketio`.
"""

from app.realtime.server import sio, socket_asgi_app, start_reauth_sweep, stop_reauth_sweep

__all__ = ["sio", "socket_asgi_app", "start_reauth_sweep", "stop_reauth_sweep"]
