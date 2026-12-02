@echo off
rem Regenerates the typed C# wrappers for every GDExtension class installed in egodot-project.
rem   1. dumps the extension API from a scratch copy of the project's addons, so every installed
rem      GDExtension is registered when the dump is taken
rem   2. runs tools\gde-csgen on it
rem Output: egodot-project\addons\gde_shared\csharp\GdeGenerated.cs  (namespace Gde.Generated)
rem Run this after adding or changing a GDExtension, then rebuild the C# project.
setlocal
set "ROOT=%~dp0.."
for %%I in ("%ROOT%") do set "ROOT=%%~fI"
set "DATA=%ROOT%\.egp-data"
set "RUN=%RANDOM%-%RANDOM%-%RANDOM%"
set "SCRATCH=%DATA%\tests\bindings\%RUN%"
set "LOGS=%DATA%\logs\bindings\%RUN%"
set "OUT=%ROOT%\egodot-project\addons\gde_shared\csharp\GdeGenerated.cs"
if not "%~1"=="" set "OUT=%~f1"
mkdir "%LOGS%" || exit /b 1
echo Binding logs: %LOGS%

rem In editor mode the engine loads each GDExtension from a "~name.dll" copy beside it. An editor or
rem an import that is open on the project holds those copies, and a second instance then loads no
rem extension at all and would dump none. The scratch project, a mirror of the addons, has its own.
"%SystemRoot%\System32\robocopy.exe" "%ROOT%\egodot-project\addons" "%SCRATCH%\addons" /E /XF ~* *.pdb *.ilk /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (
  echo robocopy could not mirror the addons into the scratch project, error %errorlevel%.
  exit /b 1
)
copy /y "%ROOT%\egodot-project\project.godot" "%SCRATCH%\project.godot" >nul

rem The editor loads the extensions named in .godot\extension_list.cfg, which it only writes on its own
rem filesystem scan, after the dump. The list is written here from the addons that were mirrored.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -Command "$root = '%ROOT%'; $scratch = '%SCRATCH%'; $project = Join-Path $root 'egodot-project'; New-Item -ItemType Directory -Force (Join-Path $scratch '.godot') | Out-Null; $lines = @(Get-ChildItem (Join-Path $project 'addons') -Recurse -Filter *.gdextension | ForEach-Object { 'res://' + $_.FullName.Substring($project.Length + 1).Replace('\', '/') }); [IO.File]::WriteAllLines((Join-Path $scratch '.godot\extension_list.cfg'), $lines)"
if errorlevel 1 (
  echo Could not write the extension list of the scratch project.
  exit /b 1
)

"%ROOT%\egodot\bin\godot.windows.editor.x86_64.mono.console.exe" --headless --path "%SCRATCH%" --log-file "%LOGS%\engine.log" --dump-extension-api > "%LOGS%\dump.log" 2>&1
if errorlevel 1 (
  echo The API dump failed. See "%LOGS%\dump.log".
  exit /b 1
)
if not exist "%SCRATCH%\extension_api.json" (
  echo The editor did not write extension_api.json. See "%LOGS%\dump.log".
  exit /b 1
)
set "DOTNET=dotnet"
if exist "%ProgramFiles%\dotnet\dotnet.exe" set "DOTNET=%ProgramFiles%\dotnet\dotnet.exe"
if defined DOTNET_ROOT if exist "%DOTNET_ROOT%\dotnet.exe" set "DOTNET=%DOTNET_ROOT%\dotnet.exe"
"%DOTNET%" run --project "%ROOT%\tools\gde-csgen" --artifacts-path "%DATA%\build\managed" -- "%SCRATCH%\extension_api.json" "%OUT%"
exit /b %errorlevel%
