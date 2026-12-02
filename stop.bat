@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Python environment not found. Follow docs\SETUP.md to set it up.
    pause
    popd
    exit /b 1
)
".venv\Scripts\python.exe" scripts\local_server.py stop
set "RESULT=%ERRORLEVEL%"
pause
popd
exit /b %RESULT%
