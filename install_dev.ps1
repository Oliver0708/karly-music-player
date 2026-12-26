# Karly 앱을 소스 그대로 실행할 준비 (Windows, 개발·시험용). 짝: uninstall_dev.ps1
# 만드는 것: 이 폴더 안 .venv 하나. ffmpeg는 따로 필요해요(이 스크립트는 설치하지 않아요).
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
py -3 -c "import sys; assert sys.version_info >= (3, 10)"
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { Write-Host "주의: ffmpeg가 없어요." }
py -3 -m venv .venv
.\.venv\Scripts\python -m pip --isolated install -q --no-cache-dir --upgrade pip
.\.venv\Scripts\python -m pip --isolated install -q --no-cache-dir -r requirements.txt
Set-Content .karly_dev_installed ".venv"
Write-Host "준비됐어요. 켜기: .\.venv\Scripts\python -m karly_app   (지우기: .\uninstall_dev.ps1)"
