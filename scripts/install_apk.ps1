param(
  [string]$Apk = (Join-Path $PSScriptRoot "..\dist\FormCoach-0.1.0-debug.apk"),
  [string]$Adb = (Join-Path $PSScriptRoot "..\.toolchain\android-sdk\platform-tools\adb.exe")
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path $Apk)) { throw "APK not found: $Apk" }
if (-not (Test-Path $Adb)) { throw "adb not found: $Adb" }

# adb on this host failed when %TEMP% was not writable; use a local temp dir.
$tmp = Join-Path $PSScriptRoot "..\.tmp"
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
$env:TEMP = (Resolve-Path $tmp).Path
$env:TMP = $env:TEMP

Write-Host "devices:"
& $Adb devices
Write-Host "installing $Apk ..."
& $Adb install -r $Apk
if ($LASTEXITCODE -ne 0) { throw "adb install failed" }

Write-Host "launching ..."
& $Adb shell am start -n com.formcoach.app/.MainActivity
Start-Sleep -Seconds 5
Write-Host "FormCoachWeb logs:"
& $Adb logcat -d -s FormCoachWeb:V AndroidRuntime:E *:S
