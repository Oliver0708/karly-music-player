# Asks Windows' own antivirus about files. Exit 1 when it finds something, and also when it did not really look:
# it must first find the harmless EICAR test text. The antivirus is stopped on build machines, so it is started here.
#   check_defender.ps1 [-Live] file...      -Live: also turn on the real-time watch for the steps after this one
param([switch]$Live, [Parameter(ValueFromRemainingArguments)][string[]]$Files)
$ErrorActionPreference = "Continue"
$mp = "$env:ProgramFiles\Windows Defender\MpCmdRun.exe"
try { Start-Service WinDefend -ErrorAction Stop } catch { "start: $_" }
& $mp -SignatureUpdate | Select-Object -Last 1
$dir = Join-Path $env:RUNNER_TEMP "control"; New-Item -ItemType Directory -Force $dir | Out-Null
function Control($name) { try { [IO.File]::WriteAllText("$dir\$name", 'X5O!P%@AP[4\PZX54(P^)7CC)7}$' + 'EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*') } catch { "write: $_" } }
Control "one.com"
$out = & $mp -Scan -ScanType 3 -File "$dir\one.com" -DisableRemediation | Out-String
Remove-Item "$dir\one.com" -ErrorAction SilentlyContinue
if ($out -notmatch "EICAR") { "THE ANTIVIRUS DID NOT LOOK (test text not found): $out"; exit 1 }
"control found, the antivirus works"
$bad = 0
foreach ($f in $Files) {
  $p = (Resolve-Path $f).Path; $out = & $mp -Scan -ScanType 3 -File $p -DisableRemediation | Out-String
  if ($LASTEXITCODE -eq 0 -and $out -match "found no threats") { "clean: $f" } else { "FOUND: $f"; $out; $bad = 1 }
}
if ($Live) {
  Get-MpPreference | Select-Object -ExpandProperty ExclusionPath | ForEach-Object { Remove-MpPreference -ExclusionPath $_ }
  for ($i = 0; $i -lt 8; $i++) {
    try { Set-MpPreference -DisableRealtimeMonitoring $false -DisableBehaviorMonitoring $false -DisableIOAVProtection $false -MAPSReporting Advanced -SubmitSamplesConsent NeverSend -PUAProtection Enabled -ErrorAction Stop } catch { "pref: $_" }
    Start-Sleep 4; $s = Get-MpComputerStatus; if ($s.RealTimeProtectionEnabled) { break }
  }
  $s | Format-List AMRunningMode, RealTimeProtectionEnabled, BehaviorMonitorEnabled, IoavProtectionEnabled, AntivirusSignatureVersion | Out-String
  Control "two.com"; Start-Sleep 4
  $there = $false; try { $there = [IO.File]::ReadAllText("$dir\two.com").Length -gt 0 } catch { "read: $($_.Exception.InnerException.Message)" }
  "real-time watch stops the test text: $(-not $there)"
}
exit $bad
