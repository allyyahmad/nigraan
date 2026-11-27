#!/bin/sh
# Chains of the test videos, one per demo camera: normal and crime footage on a loop.
set -e
N="scale=320:240:force_original_aspect_ratio=decrease,pad=320:240:(ow-iw)/2:(oh-ih)/2,fps=30,setsar=1,format=yuv420p"
chain() { out=$1; shift; inputs=""; filt=""; n=0
  while [ $# -gt 0 ]; do f=$1; ss=$2; to=$3; shift 3
    if [ "$to" = "end" ]; then inputs="$inputs -ss $ss -i /in/$f"; else inputs="$inputs -ss $ss -to $to -i /in/$f"; fi
    filt="$filt[$n:v]$N[v$n];"; n=$((n+1)); done
  cat=""; i=0; while [ $i -lt $n ]; do cat="$cat[v$i]"; i=$((i+1)); done
  ffmpeg -hide_banner -loglevel error -y $inputs -filter_complex "${filt}${cat}concat=n=$n:v=1:a=0[v]" -map "[v]" -an -c:v libx264 -preset veryfast -crf 20 /out/$out
  echo "$out done"; }
chain cam-01.mp4 test1.mp4 0 end  test5.mp4 0 end  test4.mp4 0 60
chain cam-02.mp4 test8.mp4 30.2 67.4  test2.mp4 25 70
chain cam-03.mp4 test3.mp4 0 end  test6.mp4 6.5 end
chain cam-08.mp4 test8.mp4 3.9 30.0  test7.mp4 0 end
