# Karly Music Player 를 Windows에 설치 (압축 푼 폴더 안에서 실행). 짝: uninstall_windows.ps1
# 하는 일: 이 폴더를 %LOCALAPPDATA%\Programs\Karly Music Player 로 복사, 시작 메뉴 바로가기 하나 만들기. 관리자 권한 필요 없음.
$ErrorActionPreference = "Stop"
$Dest = Join-Path $env:LOCALAPPDATA "Programs\Karly Music Player"
$Lnk = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Karly Music Player.lnk"
# 전에 설치한 Karly의 디스코드 감시가 돌고 있으면 파일을 붙잡고 있어서 잠깐 멈춤. 새 앱을 열면 다시 돎
$Exe = Join-Path $Dest "Karly Music Player.exe"
Get-CimInstance Win32_Process -Filter "Name='Karly Music Player.exe'" | Where-Object { $_.ExecutablePath -eq $Exe -and $_.CommandLine -like "*--watch-discord*" } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; Wait-Process -Id $_.ProcessId -Timeout 10 -ErrorAction SilentlyContinue }
New-Item -ItemType Directory -Force $Dest | Out-Null
Copy-Item -Recurse -Force "$PSScriptRoot\*" $Dest
# 인터넷에서 받은 파일이라는 표시는 복사해도 따라오고, 그러면 .NET 부품이 안 열림. 설치한 우리 폴더에서만 떼고, 실행 파일의 표시는 윈도우가 물어보게 그대로 둠
Get-ChildItem -LiteralPath $Dest -Recurse -File | Where-Object { $_.FullName -ne $Exe } | Unblock-File -ErrorAction SilentlyContinue
try {
  $sh = (New-Object -ComObject WScript.Shell).CreateShortcut($Lnk)
  $sh.TargetPath = $Exe; $sh.WorkingDirectory = $Dest; $sh.Save()
} catch {                                      # 영어 윈도우에 한글 사용자 이름처럼, 위 방법이 글자를 못 적는 컴퓨터: 탐색기의 방법으로 만듦
  Set-Content -LiteralPath $Lnk -Value $null
  $sh = (New-Object -ComObject Shell.Application).NameSpace((Split-Path $Lnk)).ParseName((Split-Path $Lnk -Leaf)).GetLink
  $sh.Path = $Exe; $sh.WorkingDirectory = $Dest; $sh.Save($Lnk)
}
try { & "$env:SystemRoot\System32\ie4uinit.exe" -show } catch {}      # 전에 설치한 적이 있으면 옛 아이콘이 남지 않게
Write-Host "설치했어요: $Dest  (시작 메뉴에 Karly Music Player)"
Write-Host "처음 열 때 Windows가 막으면 '추가 정보' → '실행'을 눌러요. 지우기: $Dest\uninstall_windows.ps1"
