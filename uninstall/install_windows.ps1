# Karly Music Player 를 Windows에 설치 (압축 푼 폴더 안에서 실행). 짝: uninstall_windows.ps1
# 하는 일: 이 폴더를 %LOCALAPPDATA%\Programs\Karly Music Player 로 복사, 시작 메뉴 바로가기 하나 만들기. 관리자 권한 필요 없음.
$ErrorActionPreference = "Stop"
$Dest = Join-Path $env:LOCALAPPDATA "Programs\Karly Music Player"
$Lnk = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Karly Music Player.lnk"
New-Item -ItemType Directory -Force $Dest | Out-Null
Copy-Item -Recurse -Force "$PSScriptRoot\*" $Dest
$sh = (New-Object -ComObject WScript.Shell).CreateShortcut($Lnk)
$sh.TargetPath = Join-Path $Dest "Karly Music Player.exe"; $sh.WorkingDirectory = $Dest; $sh.Save()
Write-Host "설치했어요: $Dest  (시작 메뉴에 Karly Music Player)"
Write-Host "처음 열 때 Windows가 막으면 '추가 정보' → '실행'을 눌러요. 지우기: $Dest\uninstall_windows.ps1"
