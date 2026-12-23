@echo off
REM 28 ligin 2024 sezonunu siraya koyar, gunluk otomatik calismayi kurar ve ilk turu baslatir.
chcp 65001 >nul
cd /d "%~dp0"
if not exist logs mkdir logs
set PYTHONIOENCODING=utf-8

echo [1/3] 28 lig siraya konuyor (2024 sezonu)...
.venv\Scripts\python -m fn unplan 2025
.venv\Scripts\python -m fn plan 2024

echo [2/3] Otomatik calisma kuruluyor (bilgisayar acikken saatte bir)...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$a = New-ScheduledTaskAction -Execute '%~dp0gunluk.bat' -WorkingDirectory '%~dp0'; $t = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Hours 1); $s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2); Register-ScheduledTask -TaskName 'Football Nerdy gunluk veri' -Action $a -Trigger $t -Settings $s -Force | Out-Null; Write-Host '  Gorev kuruldu: bilgisayar acikken her saat basi kontrol eder, gunluk hak bitince bekler.'"

echo [3/3] Bugunun ilk turu basliyor. Yaklasik 10 dakika surer, pencereyi kapatma.
.venv\Scripts\python -m fn daily >> logs\gunluk.log 2>&1
.venv\Scripts\python -m fn status > logs\durum.txt 2>&1
type logs\durum.txt
echo.
echo Bitti.
pause
