@echo off
setlocal EnableDelayedExpansion
rem Builds one or more gde-* GDExtensions under egp-gde with the VS toolchain.
rem   build-gdext.bat [module^|base^|all] [debug^|release]
rem   module: glaze, fastnoise2, opus, gpui, duckdb, limboai, box2d, box3d, litenet, boxln-compat
set "module=%~1"
if "%module%"=="" set "module=all"
set "config=%~2"
if "%config%"=="" set "config=debug"

where cl.exe >nul 2>nul
if errorlevel 1 (
  echo Run this script from an x64 Visual Studio Developer Command Prompt.
  exit /b 1
)
rem Some VS installations find MSVC but omit the Windows SDK from the build environment.
if not exist "!WindowsSdkDir!Include\!WindowsSDKVersion!ucrt\stddef.h" (
  call :find_windows_sdk
  if errorlevel 1 exit /b 1
)
for %%I in ("%~dp0..") do set "root=%%~fI"

if "%module%"=="all" (
  set "modules=box2d box3d litenet boxln-compat limboai opus glaze fastnoise2 gpui duckdb"
) else if "%module%"=="base" (
  set "modules=box2d box3d litenet boxln-compat limboai opus"
) else (
  set "modules=%module%"
)

set "build_rc=0"
for %%m in (!modules!) do (
  echo.
  echo === gde-%%m, config !config! ===
  rem FastNoise2's SIMD kernels miscompile under MSVC; upstream recommends clang-cl, which ships with VS 18.
  set "extra="
  if "%%m"=="fastnoise2" (
    set "extra=-DCMAKE_C_COMPILER=clang-cl -DCMAKE_CXX_COMPILER=clang-cl"
  )
  if "%%m"=="duckdb" if defined EGP_DUCKDB_ARCHIVE (
    set extra="-DEGP_DUCKDB_ARCHIVE:FILEPATH=!EGP_DUCKDB_ARCHIVE!"
  )
  cmake --preset "windows-!config!" -S "!root!\egp-gde\gde-%%m" "-DGDE_PROJECT_DIR=!root!\egp-project" !extra!
  if errorlevel 1 (
    set "build_rc=1"
  ) else (
    cmake --build "!root!\.egp-data\build\gdext\gde-%%m\windows-!config!" -- -j 10
    if errorlevel 1 set "build_rc=1"
  )
)
if /i "%module%"=="base" call :install_friflo_bridge
if /i "%module%"=="all" call :install_friflo_bridge
exit /b !build_rc!

:find_windows_sdk
set "sdk=!ProgramFiles(x86)!\Windows Kits\10"
set "sdk_version="
for /f "delims=" %%v in ('dir /b /ad /o-n "!sdk!\Include\10.*" 2^>nul') do (
  if not defined sdk_version if exist "!sdk!\Include\%%v\ucrt\stddef.h" if exist "!sdk!\Lib\%%v\um\x64\kernel32.lib" if exist "!sdk!\bin\%%v\x64\rc.exe" set "sdk_version=%%v"
)
if not defined sdk_version (
  echo Windows 10 or 11 SDK with x64 tools was not found.
  exit /b 1
)
echo Using Windows SDK !sdk_version!
set "INCLUDE=!INCLUDE!;!sdk!\Include\!sdk_version!\ucrt;!sdk!\Include\!sdk_version!\shared;!sdk!\Include\!sdk_version!\um;!sdk!\Include\!sdk_version!\winrt"
set "LIB=!LIB!;!sdk!\Lib\!sdk_version!\ucrt\x64;!sdk!\Lib\!sdk_version!\um\x64"
set "PATH=!sdk!\bin\!sdk_version!\x64;!PATH!"
exit /b 0

:install_friflo_bridge
if not "!build_rc!"=="0" exit /b 0
set "bridge=!root!\egp-gde\gde-friflo-ln-compat\src"
set "dotnet=dotnet.exe"
if exist "!ProgramFiles!\dotnet\dotnet.exe" set "dotnet=!ProgramFiles!\dotnet\dotnet.exe"
if defined DOTNET_ROOT if exist "!DOTNET_ROOT!\dotnet.exe" set "dotnet=!DOTNET_ROOT!\dotnet.exe"
echo.
echo === gde-friflo-ln-compat, config !config! ===
"!dotnet!" build "!bridge!\FrifloLiteNet.csproj" -c !config! --artifacts-path "!root!\.egp-data\build\managed\friflo-litenet" --nologo -p:InstallFrifloAddon=true
if errorlevel 1 set "build_rc=1"
exit /b 0
