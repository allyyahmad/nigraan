# DEMO ONLY (demo/README.md). ONCE (and after editing demo_config.json): builds the demo videos.
#   powershell -ExecutionPolicy Bypass -File demo\scripted\build_demo.ps1
# Needs the acted and normal videos in nigraan-ai\testing-vedios, the models in models\, and Docker
# (its ffmpeg encodes the final videos). Takes about 20-30 minutes.
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\demo_env.ps1"
Push-Location $B
"1/3  Camera-shaped clips and the red crime boxes (work\clips, work\tagged)"
& $Py "$S\prepare_clips.py"
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "prepare_clips.py failed" }
"2/3  Suspect tracking, person crops, evidence videos, the four-camera reel (work\out)"
& $Py "$S\build_assets.py"
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "build_assets.py failed" }
Pop-Location
"3/3  The reel for the video server (work\quad\quad.mp4)"
Copy-Item "$W\out\quad.mp4" "$W\quad\quad.mp4" -Force
""
"Built. Check work\out\check_track.jpg: the yellow box must be on the man in the black jacket."
"Next: powershell -ExecutionPolicy Bypass -File demo\scripted\start_demo.ps1"
