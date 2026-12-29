# Windows용 "Karly Music Player" 폴더 만들기 (Windows PC에서 실행). 결과: packaging\dist 의 설치 파일과 릴리스에 올릴 것들(build_setup.py)
#   .\packaging\build_windows.ps1                       ffmpeg 없이 묶음
#   .\packaging\build_windows.ps1 -FfmpegDir C:\ffmpeg\bin   그 폴더의 ffmpeg.exe, ffprobe.exe를 넣음
#   .\packaging\build_windows.ps1 -Clean                빌드 파일 모두 지움 (이 스크립트가 만든 것만)
param([string]$FfmpegDir = "", [switch]$Clean)
$ErrorActionPreference = "Stop"
$Here = $PSScriptRoot; $Root = Split-Path $Here
if ($Clean) { Remove-Item -Recurse -Force "$Here\.buildenv", "$Here\build", "$Here\dist" -ErrorAction SilentlyContinue; Write-Host "빌드 파일을 지웠어요."; exit 0 }
if (Get-Command python -ErrorAction SilentlyContinue) { python -m venv "$Here\.buildenv" } else { py -3 -m venv "$Here\.buildenv" }
if ($LASTEXITCODE -ne 0) { throw "파이썬을 찾지 못했어요" }
& "$Here\.buildenv\Scripts\python" -m pip install -q --no-cache-dir --upgrade pip
& "$Here\.buildenv\Scripts\pip" install -q --no-cache-dir -r "$Root\requirements.txt" pyinstaller
$add = @("--add-data", "$Root\karly_app\ui;karly_app\ui", "--add-data", "$Root\karly_app\defaults.json;karly_app", "--add-data", "$Root\karly_app\name.json;karly_app", "--add-data", "$Root\THIRD_PARTY.md;karly_app\ui")
if ($FfmpegDir) { $add += @("--add-binary", "$FfmpegDir\ffmpeg.exe;karly_app\bin", "--add-binary", "$FfmpegDir\ffprobe.exe;karly_app\bin")
  $lic = Join-Path (Split-Path $FfmpegDir) "LICENSE"; if (Test-Path $lic) { $add += @("--add-data", "$lic;karly_app\bin") }      # GPL 글도 같이
  Write-Host "ffmpeg는 GPL이라 소스 안내(THIRD_PARTY.md)를 zip에 같이 넣어요." }
New-Item -ItemType Directory -Force "$Here\build" | Out-Null; & "$Here\.buildenv\Scripts\python" "$Here\build_setup.py" --version-file "$Here\build\version.txt"
if ($LASTEXITCODE -ne 0) { throw "버전을 적지 못했어요" }
Push-Location $Here; $env:PYTHONHASHSEED = "1"; $env:PYINSTALLER_CONFIG_DIR = "$Here\build\cache"      # 묶기 도구가 %LOCALAPPDATA%에 캐시를 남기지 않게
& "$Here\.buildenv\Scripts\pyinstaller" --noconfirm --windowed --name "Karly Music Player" --icon "$Root\karly_app\ui\icon-violet.ico" --version-file "$Here\build\version.txt" --distpath "$Here\dist" `
  --workpath "$Here\build\pyi" --specpath "$Here\build" --paths "$Root" --collect-submodules yt_dlp @add "$Here\launch.py"
$rc = $LASTEXITCODE; Pop-Location
if ($rc -ne 0) { throw "pyinstaller 실패" }
Copy-Item "$Root\THIRD_PARTY.md" "$Here\dist\Karly Music Player\"
& "$Here\.buildenv\Scripts\python" "$Here\build_setup.py" "$Here\dist\Karly Music Player"
if ($LASTEXITCODE -ne 0) { throw "설치 파일을 만들지 못했어요" }
Write-Host "만들었어요: $Here\dist\Karly-Music-Player.exe"
