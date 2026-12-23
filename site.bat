@echo off
REM Football Nerdy sitesini bu bilgisayarda acar. Kapatmak icin bu pencereyi kapat.
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8

if not exist .venv (
  echo Once kurulum.bat dosyasini calistir.
  pause
  exit /b 1
)

echo Gerekli kutuphaneler kontrol ediliyor (ilk seferde 1-2 dakika surebilir)...
.venv\Scripts\python -m pip install -r requirements.txt -q --disable-pip-version-check || goto :hata

echo.
echo Site aciliyor. Tarayici kendiliginden acilmazsa adres cubuguna http://127.0.0.1:8000 yaz.
echo Siteyi kapatmak icin bu pencereyi kapat.
.venv\Scripts\python -m fn site || goto :hata
goto :eof

:hata
echo.
echo Bir hata oldu. Ayrinti yukaridaki mesajda.
pause
exit /b 1
