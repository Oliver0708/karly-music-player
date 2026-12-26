# Karly Music Player 를 Windows에서 남김없이 지우기 (install_windows.ps1 의 짝).
# 지우는 것: 설치 폴더와 업데이트하다 남은 폴더(.karly-new, .karly-old), 시작 메뉴·바탕 화면 바로가기, 자격 증명 관리자 토큰(칼리 쪽 로그인도 이 기기만 끊음),
#           디스코드가 켜지면 여는 감시 기능(윈도우를 켤 때 도는 'Karly Music Player'), %APPDATA%\Karly, %LOCALAPPDATA%\Karly (설정·캐시·기록)
# 지우지 않는 것: ffmpeg, 디스코드, WebView2(윈도우 기본 구성 요소)
param([switch]$Yes)
$ErrorActionPreference = "Continue"
$Dest = Join-Path $env:LOCALAPPDATA "Programs\Karly Music Player"
$Items = @($Dest, "$Dest.karly-new", "$Dest.karly-old", (Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Karly Music Player.lnk"),
           (Join-Path ([Environment]::GetFolderPath("Desktop")) "Karly Music Player.lnk"),
           (Join-Path $env:APPDATA "Karly"), (Join-Path $env:LOCALAPPDATA "Karly"))
$Run = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run", "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
Write-Host "지울 것:"
$Items | Where-Object { Test-Path $_ } | ForEach-Object { Write-Host "  - $_" }
Write-Host "  - 디스코드가 켜지면 Karly를 여는 감시 기능 (있으면)"
Write-Host "  - 자격 증명 관리자의 'Karly Music Player' 기기 토큰 (있으면)"
if (-not $Yes) { if ((Read-Host "지울까요? Karly가 켜져 있으면 먼저 꺼 주세요. (y/N)") -ne "y") { Write-Host "지우지 않았어요."; exit 1 } }
foreach ($r in $Run) { Remove-ItemProperty -Path $r -Name "Karly Music Player" -ErrorAction SilentlyContinue }   # 돌고 있는 감시는 아래에서 앱과 같이 꺼짐
$Exe = Join-Path $Dest "Karly Music Player.exe"
$Helper = Join-Path $env:LOCALAPPDATA "Karly\Cache\update\*"           # 업데이트 도우미가 도는 중이면 같이 끔
Get-Process | Where-Object { $_.Path -eq $Exe -or $_.Path -like $Helper } | Stop-Process -Force -ErrorAction SilentlyContinue   # 켜진 채면 파일이 안 지워짐
if (Test-Path $Exe) { Start-Process -Wait -WindowStyle Hidden $Exe -ArgumentList "--uninstall-data", "--yes" }
cmdkey /delete:"Karly Music Player" 2>$null | Out-Null
cmdkey /delete:"device-token@Karly Music Player" 2>$null | Out-Null
# 이 스크립트가 설치 폴더 안에 있으면 폴더를 지운 뒤에도 끝까지 돌도록 임시 폴더에서 다시 실행
if ($PSScriptRoot -eq $Dest) {
  $tmp = Join-Path $env:TEMP "karly_uninstall.ps1"; Copy-Item $PSCommandPath $tmp -Force
  Write-Host "새 창에서 마저 지워요."
  # 설치 폴더에 서 있으면 그 폴더가 안 지워져서, 임시 폴더로 옮겨 실행
  Start-Process powershell -WorkingDirectory $env:TEMP -ArgumentList "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$tmp`"", "-Yes"; exit 0
}
for ($i = 0; $i -lt 10; $i++) {                # 방금 끈 앱이 파일을 놓을 때까지 몇 번 다시
  $Items | Where-Object { Test-Path $_ } | ForEach-Object { Remove-Item -Recurse -Force $_ -ErrorAction SilentlyContinue }
  $Left = @($Items | Where-Object { Test-Path $_ }); if (-not $Left) { break }; Start-Sleep 1
}
if ((Split-Path $PSCommandPath -Leaf) -eq "karly_uninstall.ps1") { Remove-Item $PSCommandPath -Force -ErrorAction SilentlyContinue }
if ($Left) { Write-Host "남은 것이 있어요. 컴퓨터를 다시 켠 뒤 직접 지워 주세요:"; $Left | ForEach-Object { Write-Host "  - $_" }; Start-Sleep 15; exit 1 }
Write-Host "다 지웠어요."; Start-Sleep 2
