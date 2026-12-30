@echo off
rem Ominis-OSINT CLI source installer (Windows, per-user, no admin rights).
rem
rem Option 1 (main installer): install\install.bat  (or the released setup.exe)
rem Option 2 (pip):            python -m pip install ominis-osint-suite
rem
rem Usage:
rem   install\install.bat              install or upgrade the CLI
rem   install\install.bat --uninstall  remove the CLI and its PATH entry
setlocal
set "APP_DIR=%LOCALAPPDATA%\Programs\Ominis-OSINT"
if defined OMINIS_INSTALL_DIR set "APP_DIR=%OMINIS_INSTALL_DIR%"
if /I "%~1"=="--uninstall" goto uninstall
if /I "%~1"=="-u" goto uninstall

set "SCRIPT=%~dp0cli_install.ps1"
if not exist "%SCRIPT%" (
  echo Could not find cli_install.ps1 next to this script.
  pause
  exit /b 1
)
echo Installing Ominis-OSINT CLI into "%APP_DIR%" ...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT%" -AppDir "%APP_DIR%" -PayloadDir "%~dp0." -SourceDir "%~dp0.."
if errorlevel 1 (
  echo.
  echo Installation failed. Check the message above, then retry.
  pause
  exit /b 1
)
echo.
echo Ominis-OSINT CLI is installed. Open a NEW terminal and run:
echo     ominis --version
echo     ominis --update
echo     ominis doctor
if not defined OMINIS_NO_PAUSE pause
exit /b 0

:uninstall
if not exist "%~dp0cli_uninstall.ps1" (
  echo Could not find cli_uninstall.ps1 next to this script.
  pause
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0cli_uninstall.ps1" -AppDir "%APP_DIR%"
if exist "%APP_DIR%" rmdir /s /q "%APP_DIR%"
echo Ominis-OSINT CLI removed. Open a new terminal to refresh PATH.
if not defined OMINIS_NO_PAUSE pause
exit /b 0
