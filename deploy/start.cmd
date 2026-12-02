@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || (
    echo Cannot open the Caliburn installation folder.
    pause
    exit /b 1
)

docker info >nul 2>&1
if errorlevel 1 (
    echo Start Docker Desktop in Linux containers mode, then run this launcher again.
    goto :failed
)
docker compose version >nul 2>&1
if errorlevel 1 (
    echo Install Docker Compose 2.24 or later, then run this launcher again.
    goto :failed
)
docker image inspect "caliburn-app:@RELEASE_TAG@" >nul 2>&1
if errorlevel 1 (
    echo Loading the Caliburn app image...
    docker image load --input caliburn-app-linux-amd64.tar.gz
    if errorlevel 1 goto :failed
)
docker compose up -d --wait
if errorlevel 1 goto :failed
set "address="
for /f "delims=" %%A in ('docker compose port app 8101') do set "address=%%A"
if not defined address goto :failed
echo.
echo Open Caliburn at http://%address%/
popd
pause
exit /b 0

:failed
echo.
echo Caliburn could not start. See the message above.
popd
pause
exit /b 1
