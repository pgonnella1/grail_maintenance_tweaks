@echo off
setlocal
cd /d "%~dp0"

set "MFS_DSN=oramfs:1521/mfs.epnet.com"
set "MFS_USERNAME=python_ro"

if not defined MFS_PASSWORD (
    set /p "MFS_PASSWORD=Enter MFS password for %MFS_USERNAME%: "
)

python -m new_scan --verbose

echo.
echo Finished with exit code %ERRORLEVEL%.
pause
endlocal
