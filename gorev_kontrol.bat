@echo off
REM Gunluk gorevin durumunu logs\gorev.txt dosyasina yazar.
cd /d "%~dp0"
if not exist logs mkdir logs
schtasks /Query /TN "Football Nerdy gunluk veri" /V /FO LIST > logs\gorev.txt 2>&1
powershell -NoProfile -Command "Get-ScheduledTaskInfo -TaskName 'Football Nerdy gunluk veri' | Format-List; (Get-CimInstance Win32_OperatingSystem).LastBootUpTime" >> logs\gorev.txt 2>&1
echo Bitti.
pause
