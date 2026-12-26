# Karly Music Player 를 Windows에서 남김없이 지우기 (install_windows.ps1 의 짝).
# 지우는 것: 설치 폴더, 시작 메뉴·바탕 화면 바로가기, 자격 증명 관리자 토큰(칼리 쪽 로그인도 이 기기만 끊음),
#           %APPDATA%\Karly, %LOCALAPPDATA%\Karly (설정·캐시·기록)
# 지우지 않는 것: ffmpeg, 디스코드, WebView2(윈도우 기본 구성 요소)
param([switch]$Yes)
$ErrorActionPreference = "Continue"
$Dest = Join-Path $env:LOCALAPPDATA "Programs\Karly Music Player"
$Items = @($Dest, (Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Karly Music Player.lnk"),
           (Join-Path ([Environment]::GetFolderPath("Desktop")) "Karly Music Player.lnk"),
           (Join-Path $env:APPDATA "Karly"), (Join-Path $env:LOCALAPPDATA "Karly"))
Write-Host "지울 것:"
$Items | Where-Object { Test-Path $_ } | ForEach-Object { Write-Host "  - $_" }
Write-Host "  - 자격 증명 관리자의 'Karly Music Player' 기기 토큰 (있으면)"
if (-not $Yes) { if ((Read-Host "지울까요? Karly가 켜져 있으면 먼저 꺼 주세요. (y/N)") -ne "y") { Write-Host "지우지 않았어요."; exit 1 } }
$Exe = Join-Path $Dest "Karly Music Player.exe"
if (Test-Path $Exe) { Start-Process -Wait -WindowStyle Hidden $Exe -ArgumentList "--uninstall-data", "--yes" }
cmdkey /delete:"Karly Music Player" 2>$null | Out-Null
cmdkey /delete:"device-token@Karly Music Player" 2>$null | Out-Null
# 이 스크립트가 설치 폴더 안에 있으면 폴더를 지운 뒤에도 끝까지 돌도록 임시 폴더에서 다시 실행
if ($PSScriptRoot -eq $Dest) {
  $tmp = Join-Path $env:TEMP "karly_uninstall.ps1"; Copy-Item $PSCommandPath $tmp -Force
  Start-Process powershell -ArgumentList "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$tmp`"", "-Yes"; exit 0
}
$Items | ForEach-Object { Remove-Item -Recurse -Force $_ -ErrorAction SilentlyContinue }
Write-Host "다 지웠어요."
if ($PSCommandPath -like "$env:TEMP*") { Remove-Item $PSCommandPath -Force -ErrorAction SilentlyContinue }
