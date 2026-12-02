@echo off
setlocal
rem Run from an x64 Visual Studio Developer Command Prompt.
set "PATH=%~dp0..\tools\python\python;%PATH%"
cd /d "%~dp0..\egodot"
python -m SCons platform=windows target=editor arch=x86_64 module_mono_enabled=yes "cache_path=%~dp0..\.egp-data\cache\scons" -j8 %*
exit /b %errorlevel%
