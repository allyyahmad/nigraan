# REAL-model demo (demo/real/README.md). Once: the dataset clips -> camera tiles -> the four-camera reel.
#   powershell -ExecutionPolicy Bypass -File demo\real\build_real.ps1      (about 5 minutes)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\real_env.ps1"
Push-Location $B
& $Py "$RS\make_tiles.py"
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "make_tiles.py failed" }
& $Py "$RS\build_real.py"
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "build_real.py failed" }
Pop-Location
"Built: demo\real\work\quad\quad.mp4. Next: powershell -ExecutionPolicy Bypass -File demo\real\start_real.ps1"
