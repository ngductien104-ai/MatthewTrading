@echo off
REM FinceptTerminal - Mini App Telegram. Bam dup de chay, dong cua so de tat.
title FinceptTerminal - Mini App Telegram
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0agent"
tasklist /fi "imagename eq DataPro.Client.exe" | find /i "DataPro.Client.exe" >nul
if errorlevel 1 start "" "%LOCALAPPDATA%\DataPro\DataPro.Client.exe"
:loop
"..\.venv\Scripts\python.exe" -m src.fincept_app.app
REM Ma 2 = loi cau hinh hoac dang chay roi: dung. Loi khac: thu lai.
if %errorlevel%==2 goto end
%SystemRoot%\System32\ping.exe -n 16 127.0.0.1 >nul
goto loop
:end
pause
