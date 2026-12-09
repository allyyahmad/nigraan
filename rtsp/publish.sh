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

# **A cut, if one is given.** `rtsp/fixtures/<camera>.cut` holds the seconds to
# play, "START END" (or "START" for the rest). Clips cut from the same source
# footage share scenes, and looping whole files put the same street on two
# tiles of the wall at once; each camera keeping its own part means no scene
# is ever on two cameras. The original stays untouched (mounted read-only);
# the trimmed copy is made here at each start, in a second with `-c copy`.
CUT="/fixtures/${CAMERA}.cut"
if [ -f "$FIXTURE" ] && [ -f "$CUT" ]; then
  START=""
  END=""
  read -r START END < "$CUT" || true
  TRIMMED="/tmp/${CAMERA}.cut.mp4"
  # shellcheck disable=SC2086  # END is a number or empty, and empty means "to the end"
  if [ -n "$START" ] && ffmpeg -hide_banner -loglevel error -y     -ss "$START" ${END:+-to $END} -i "$FIXTURE"     -an -c copy -avoid_negative_ts make_zero "$TRIMMED"; then
    if [ -n "$END" ]; then UNTIL="${END} s"; else UNTIL="the end"; fi
    echo "[$CAMERA] playing from ${START} s to $UNTIL of $FIXTURE"
    FIXTURE="$TRIMMED"
  else
    echo "[$CAMERA] could not apply $CUT; playing the whole clip"
  fi
fi

if [ -f "$FIXTURE" ]; then
  # **H.264 already: passed through, not encoded again.** A real camera does its
  # own encoding; re-encoding five clips live took 1.35 cores of the dev
  # laptop's 8 from the pipeline it exists to feed. Any other codec is encoded
  # as before. (Clips cut for this keep a keyframe a second and no B-frames, so
  # a reader joining mid-stream has a picture within a second.)
  CODEC=$(ffprobe -v error -select_streams v:0 -show_entries stream=codec_name -of csv=p=0 "$FIXTURE" 2>/dev/null || true)
  if [ "$CODEC" = "h264" ]; then
    echo "[$CAMERA] serving real footage from $FIXTURE (passed through)"
    exec ffmpeg -hide_banner -loglevel warning \
      -re -stream_loop -1 -i "$FIXTURE" \
      -an -c:v copy -f rtsp -rtsp_transport tcp "$TARGET"
  fi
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
#
# **44x112, not 26x64, and it cost a measurement to find out why.** FR-M03-02's
# motion gate has a 2 % floor, which at the 640x360 ingest resolution is 4,608
# pixels. The old subject was 1,664 — 0.72 % of the frame — so once MOG2's
# background model warmed up it cleared the floor on **0 of 171 frames**,
# measured on both a busy and a quiet camera. The pipeline decoded frames all
# day and discarded every one at Bouncer 1.
#
# Task 2.6 validated this fixture set with `MotionStackBuilder` and found busy
# cameras separable from quiet ones — but that is Tier-1's input, not the gate
# that decides. Validating against a proxy instead of the consumer is the same
# mistake as the `drawbox` bug documented below, in a new place.
#
# **56x140, because 44x112 was merely marginal.** At 44x112 the measured ratio
# was median 1.64 % against a 2 % floor, so the subject cleared it on about a
# third of frames and time-to-alert measured [0.01, 0.30, 2.90] seconds — one
# trial in three outside the two-second exit criterion, purely from waiting for
# the next frame that happened to qualify. MOG2 reports roughly 75 % of the
# subject's area, so the raw rectangle has to be comfortably above the floor
# rather than at it: 56x140 is 3.40 % raw for about 2.6 % measured.
SUBJECT="color=c=#d8d8d0:s=56x140"

# **`overlay`, not `drawbox`** — and this cost an hour, so it is written down.
# `drawbox` accepts an expression for `x`, parses it without complaint, draws
# the box, and then evaluates the expression **once at initialisation**: the
# result is a perfectly static frame with a rectangle in it. Measured against
# `MotionStackBuilder` the "busy" cameras scored 1.10 and the quiet ones 1.09 —
# a fixture set that looked plausible and exercised nothing. `overlay`
# re-evaluates per frame, which is the whole requirement here.

# **The path must not repeat inside MOG2's history**, which is the second half
# of the same measurement. The old subject crossed on an exact 8.75-second loop
# while the background model holds 500 frames — 50 seconds at 10 fps. MOG2 is a
# Gaussian *mixture*: a subject that retraces the same pixels on a timer is
# exactly the multi-modal background it is built to absorb, so it learned the
# walk and stopped reporting it. A real person does not retrace the same pixels
# every nine seconds.
#
# Adding a slow sinusoidal drift makes the combined period several minutes,
# well beyond the history window, so the subject stays foreground.
case "$CAMERA" in
  cam-01|cam-05)
    # Busy: someone crossing left to right, drifting up and down as they go.
    FILTER="${BG},${NOISE}[bg];${SUBJECT}[p];[bg][p]overlay=x='mod(t*80\,700)-60':y='150+60*sin(t/7)'"
    ;;
  cam-03)
    # Slower, and vertically — a wall camera looking along a perimeter.
    FILTER="${BG},${NOISE}[bg];${SUBJECT}[p];[bg][p]overlay=x='250+80*sin(t/5)':y='mod(t*30\,420)-112'"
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
