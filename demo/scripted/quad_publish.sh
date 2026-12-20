#!/bin/sh
# DEMO ONLY (demo/README.md): ONE player for the four demo cameras. quad.mp4 holds the four 640x360 loops as a 2x2
# mosaic; it is read once and cut into cam-01, cam-02, cam-03 and cam-08, so the four streams share one
# clock and can never drift apart (four separate looping players drifted by up to ~55 s).
ENC="-c:v libx264 -preset ultrafast -tune zerolatency -pix_fmt yuv420p -g 15 -bf 0 -b:v 900k -threads 1"
# -xerror: if any one output fails, the whole player exits and MediaMTX restarts all four together.
exec ffmpeg -hide_banner -loglevel warning -xerror -re -stream_loop -1 -i /quad/quad.mp4 \
  -filter_complex "[0:v]split=4[a][b][c][d];[a]crop=640:360:0:0[v1];[b]crop=640:360:640:0[v2];[c]crop=640:360:0:360[v3];[d]crop=640:360:640:360[v4]" \
  -map "[v1]" $ENC -f rtsp -rtsp_transport tcp rtsp://127.0.0.1:8554/cam-01 \
  -map "[v2]" $ENC -f rtsp -rtsp_transport tcp rtsp://127.0.0.1:8554/cam-02 \
  -map "[v3]" $ENC -f rtsp -rtsp_transport tcp rtsp://127.0.0.1:8554/cam-03 \
  -map "[v4]" $ENC -f rtsp -rtsp_transport tcp rtsp://127.0.0.1:8554/cam-08
