@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHON=.venv\Scripts\python.exe"

if not exist "%PYTHON%" (
    echo Python environment not found. Follow docs\SETUP.md to set it up.
    goto :failed
)

"%PYTHON%" manage.py check --database default
if errorlevel 1 (
    echo Startup check failed. Check that MySQL is running and the .env settings are correct.
    echo See docs\SETUP.md for troubleshooting.
    goto :failed
)

"%PYTHON%" scripts\local_server.py launch
if errorlevel 1 (
    echo If port 8000 is in use, close the old server and try again.
    goto :failed
)

echo Home:  http://127.0.0.1:8000/
echo Admin: http://127.0.0.1:8000/admin/
echo You can close this window. Use stop.bat to stop the website.
popd
exit /b 0

:failed
pause
popd
exit /b 1
