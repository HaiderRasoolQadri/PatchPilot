@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "TMPDIR=%~dp0.local-temp"
if not exist "%TMPDIR%\" mkdir "%TMPDIR%" || exit /b 1
set "TEMP=%TMPDIR%"
set "TMP=%TMPDIR%"
python -B run.py --model qwen2.5:3b %*
exit /b %errorlevel%
