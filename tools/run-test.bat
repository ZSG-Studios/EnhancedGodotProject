@echo off
rem usage: run-test.bat <scene under egodot-project> [frame cap] [skipbuild]
rem   e.g. run-test.bat tests/test_boxln.tscn 900
rem Builds the C# project and runs the given scene headless. Returns the engine's exit code.
set "extra="
set "cap=%~2"
if "%cap%"=="" set "cap=3000"
if /i "%~3"=="skipbuild" set "extra=-SkipBuild"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0run-test.ps1" -Scene "%~1" -FrameCap %cap% %extra%
exit /b %errorlevel%
