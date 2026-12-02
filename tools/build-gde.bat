@echo off
setlocal
rem Run from an x64 Visual Studio Developer Command Prompt.
rem usage: build-gde.bat <gde-folder-name> [preset]   (default preset: windows-debug)
set "PATH=%~dp0..\tools\python\python;%PATH%"
cd /d "%~dp0..\godot-gdext\%1"
if "%2"=="" (set P=windows-debug) else (set P=%2)
cmake --preset %P% || exit /b 3
cmake --build --preset %P% -j 8
exit /b %errorlevel%
