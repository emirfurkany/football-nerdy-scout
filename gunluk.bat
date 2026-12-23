@echo off
REM Her gun Gorev Zamanlayici tarafindan calistirilir: veri cek, isle, arama tablosunu guncelle.
chcp 65001 >nul
cd /d "%~dp0"
if not exist logs mkdir logs
set PYTHONIOENCODING=utf-8
set PYTHONUNBUFFERED=1
.venv\Scripts\python -m fn daily >> logs\gunluk.log 2>&1
