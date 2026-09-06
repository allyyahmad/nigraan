#!/bin/sh
# Publish one camera's stream into MediaMTX — plan task 2.6, SW-10, NFR-MAI-7.
#
# Called by mediamtx.yml as `runOnDemand`, so it runs only while something is
# actually reading the path and stops ten seconds after the last reader leaves.
# Seven idle x264 encoders on a 4-vCPU edge box would be a strange thing for a
# development fixture to cost.
#
# **A real clip wins if one is present.** Drop `rtsp/fixtures/<camera>.mp4` and
# it is served instead of the synthetic scene, with no config change — that is
# the path to demoing against real pilot footage (IDEA §R7), and the reason the
# simulator is a first-class fixture rather than a demo-day fallback.
#
# Otherwise a scene is generated from `lavfi` filters. Nothing is committed, so
# `git clone && make demo` works with no assets to fetch and no licensing
# question about somebody else's CCTV.
set -eu

CAMERA="${1:?usage: publish.sh <camera-name>}"
FIXTURE="/fixtures/${CAMERA}.mp4"
TARGET="rtsp://127.0.0.1:8554/${CAMERA}"

# Modest by design: the gatekeeper's first stage is motion on a decoded frame,
# and 640x360 at 10 fps exercises that honestly while leaving CPU for the seven
# other streams and everything else on the box.
SIZE="640x360"
FPS="10"

ENCODE="-c:v libx264 -preset ultrafast -tune zerolatency -pix_fmt yuv420p -g 20 -b:v 600k"

if [ -f "$FIXTURE" ]; then
  echo "[$CAMERA] serving real footage from $FIXTURE"
  exec ffmpeg -hide_banner -loglevel warning \
    -re -stream_loop -1 -i "$FIXTURE" \
    -an $ENCODE -f rtsp -rtsp_transport tcp "$TARGET"
fi

# ── Synthetic scenes ──────────────────────────────────────────────────────────
#
# Two kinds, and the difference is the point. The gatekeeper is supposed to drop
# ≥ 90 % of frames before Tier-1 (M03 NFR), so a fixture set where every camera
# is busy would make the funnel chart look like a success it has not earned.
# Most of these are quiet; a few have something walking through them.
#
# The "person" is a pale rectangle that moves — crude, and honest about being
# crude. It gives MOG2 something real to find and gives a zone rule a ground
# point that crosses a boundary, which is what Phase 3's demo needs.
#
# Measured with `MotionStackBuilder`: a busy camera scores ~3.7 against ~1.1 for
# a quiet one, so the two are genuinely separable rather than nominally so.

BG="color=c=#1e2126:s=${SIZE}:r=${FPS}"
# A little sensor noise, so a "quiet" camera is not a mathematically perfect
# still frame. A perfectly static scene makes any motion detector look flawless.
NOISE="noise=alls=6:allf=t"
# The "person": a pale rectangle composited over the background.
SUBJECT="color=c=#d8d8d0:s=26x64"

# **`overlay`, not `drawbox`** — and this cost an hour, so it is written down.
# `drawbox` accepts an expression for `x`, parses it without complaint, draws
# the box, and then evaluates the expression **once at initialisation**: the
# result is a perfectly static frame with a rectangle in it. Measured against
# `MotionStackBuilder` the "busy" cameras scored 1.10 and the quiet ones 1.09 —
# a fixture set that looked plausible and exercised nothing. `overlay`
# re-evaluates per frame, which is the whole requirement here.

case "$CAMERA" in
  cam-01|cam-05)
    # Busy: someone crossing left to right, about nine seconds per pass.
    FILTER="${BG},${NOISE}[bg];${SUBJECT}[p];[bg][p]overlay=x='mod(t*80\,700)-60':y=210"
    ;;
  cam-03)
    # Slower, and vertically — a wall camera looking along a perimeter.
    FILTER="${BG},${NOISE}[bg];${SUBJECT}[p];[bg][p]overlay=x=300:y='mod(t*30\,420)-64'"
    ;;
  cam-07)
    # Degraded in the seed data, so make it look degraded: heavy noise, no
    # subject. A camera the operator should be told about.
    FILTER="${BG},noise=alls=34:allf=t"
    ;;
  *)
    # Quiet. Most cameras, most of the time — which is the whole premise of the
    # gatekeeper and of SC-9's "≤ 2 unverified alerts per camera per shift".
    FILTER="${BG},${NOISE}"
    ;;
esac

echo "[[$CAMERA]] no fixture at $FIXTURE — generating a synthetic scene"
exec ffmpeg -hide_banner -loglevel warning \
  -re -f lavfi -i "$FILTER" \
  -an $ENCODE -f rtsp -rtsp_transport tcp "$TARGET"
