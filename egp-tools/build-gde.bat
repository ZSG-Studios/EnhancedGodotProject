@echo off
setlocal
rem Usage: build-gde.bat <gde-folder-name> [windows-debug|windows-release]
set "module=%~1"
if /i "%module:~0,4%"=="gde-" set "module=%module:~4%"
if not defined module (
  echo Pass a GDExtension module name.
  exit /b 2
)
set "preset=%~2"
if not defined preset set "preset=windows-debug"
if /i not "%preset%"=="windows-debug" if /i not "%preset%"=="windows-release" (
  echo Supported presets are windows-debug and windows-release.
  exit /b 2
)
call "%~dp0build-gdext.bat" "%module%" "%preset:~8%"
exit /b %errorlevel%
