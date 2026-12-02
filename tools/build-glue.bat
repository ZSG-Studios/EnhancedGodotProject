@echo off
setlocal
rem Run from an x64 Visual Studio Developer Command Prompt.
set "PATH=%~dp0..\tools\python\python;%PATH%"
cd /d "%~dp0..\egodot"
python modules\mono\build_scripts\build_assemblies.py --godot-output-dir=./bin --godot-platform=windows %*
exit /b %errorlevel%
