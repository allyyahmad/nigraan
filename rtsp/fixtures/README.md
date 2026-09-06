# RTSP fixture clips

Drop `<camera>.mp4` here — `cam-01.mp4`, `cam-05.mp4` — and the simulator serves
it on that camera's RTSP path instead of the synthetic scene. No config change,
no restart of anything but the stream itself.

This is the path to demoing against **real pilot footage** (IDEA §R7). Because
the simulator is used every day rather than only on demo day, the fallback is a
path the team has already exercised.

**Nothing here is committed.** Clips are somebody's real CCTV: they carry
licensing and, more to the point, people who did not consent to being in this
repository. `.gitignore` excludes `*.mp4` in this directory for that reason —
if you need to share one with a teammate, share it out of band.

Without a clip, `publish.sh` generates a scene from `lavfi` filters, so
`git clone && make demo` needs no assets at all.
