@echo off
setlocal
cd /d "%~dp0"

set "MFS_DSN=oramfs:1521/mfs.epnet.com"
set "MFS_USERNAME=python_ro"

if not defined MFS_PASSWORD (
    set /p "MFS_PASSWORD=Enter MFS password for %MFS_USERNAME%: "
)

rem Build a timestamped output file name, e.g. scan_output_20261201_1405.txt
for /f %%I in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmm"') do set "STAMP=%%I"
set "LOGDIR=%~dp0logs_new_scan"
if not exist "%LOGDIR%" mkdir "%LOGDIR%"
set "OUTFILE=%LOGDIR%\scan_output_%STAMP%.txt"

rem Show output on screen AND write it to the file (stderr included).
rem Tee-Object is used because cmd has no built-in "tee".
powershell -NoProfile -Command "python -m new_scan --verbose 2>&1 | Tee-Object -FilePath '%OUTFILE%'"

set "SCAN_RC=%ERRORLEVEL%"

rem Build an Excel workbook (same name, same folder) with one sheet per error type.
python "%~dp0scan_log_to_excel.py" "%OUTFILE%"

echo.
echo Finished with exit code %SCAN_RC%.
echo Output saved to %OUTFILE%
echo Excel saved to %OUTFILE:.txt=.xlsx%
pause
endlocal
