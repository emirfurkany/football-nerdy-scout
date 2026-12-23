@echo off
REM Football Nerdy ilk kurulum: bir kez calistirilir.
chcp 65001 >nul
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (set PY=py -3) else (set PY=python)

echo [1/4] Sanal ortam olusturuluyor (.venv)...
if not exist .venv %PY% -m venv .venv || goto :hata

echo [2/4] Kutuphaneler yukleniyor...
.venv\Scripts\python -m pip install --upgrade pip -q || goto :hata
.venv\Scripts\python -m pip install -r requirements.txt -q || goto :hata

echo [3/4] Ayar dosyasi (.env)...
if not exist .env (
  copy .env.example .env >nul
  echo   .env olusturuldu. Not Defteri ile acip API anahtarini yaz.
) else (
  echo   .env zaten var, dokunulmadi.
)

echo [4/4] Veritabani hazirlaniyor...
.venv\Scripts\python -m fn init-db || goto :hata

echo.
echo Kurulum tamam.
goto :eof

:hata
echo.
echo Kurulumda hata oldu. Ayrinti yukaridaki mesajda.
exit /b 1
