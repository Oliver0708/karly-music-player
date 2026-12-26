# install_dev.ps1 의 짝. 앱이 남긴 토큰·설정·캐시·기록과 이 폴더의 .venv 를 지워요. ffmpeg·Python·소스 폴더는 그대로.
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
if ((Test-Path .venv) -and ((Get-Item .venv -Force).LinkType -or -not (Test-Path .\.venv\pyvenv.cfg))) { Write-Host ".venv가 앱 전용 상자가 아니라서 건드리지 않았어요."; exit 1 }
Write-Host "지울 것: Karly가 이 PC에 남긴 것(자격 증명 관리자 토큰, 설정, 캐시, 기록), $PSScriptRoot\.venv"
if ((Read-Host "지울까요? (y/N)") -ne "y") { Write-Host "지우지 않았어요."; exit 1 }
if (Test-Path .\.venv\Scripts\python.exe) { .\.venv\Scripts\python -m karly_app --uninstall-data --yes }
Remove-Item -Recurse -Force .venv, .karly_dev_installed -ErrorAction SilentlyContinue
Write-Host "다 지웠어요."
