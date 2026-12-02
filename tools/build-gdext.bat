@echo off
setlocal EnableDelayedExpansion
rem Builds one or more gde-* GDExtensions under godot-gdext with the VS toolchain.
rem   build-gdext.bat [module^|base^|all] [debug^|release]
rem   module: glaze, fastnoise2, opus, gpui, limboai, box2d, box3d, litenet, boxln-compat
set "module=%~1"
if "%module%"=="" set "module=all"
set "config=%~2"
if "%config%"=="" set "config=debug"

call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 (
  echo vcvars64 failed
  exit /b 1
)
rem Some VS installations find MSVC but omit the Windows SDK from the build environment.
if not exist "!WindowsSdkDir!Include\!WindowsSDKVersion!ucrt\stddef.h" (
  call :find_windows_sdk
  if errorlevel 1 exit /b 1
)
set "VSEXT=C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE\CommonExtensions\Microsoft\CMake"
set "root=%~dp0.."
set "PATH=%~dp0python\python;!VSEXT!\CMake\bin;!VSEXT!\Ninja;!PATH!"

if "%module%"=="all" (
  set "modules=box2d box3d litenet boxln-compat limboai opus glaze fastnoise2 gpui"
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
    set "PATH=C:\Program Files\Microsoft Visual Studio\18\Community\VC\Tools\Llvm\x64\bin;!PATH!"
  )
  cmake --preset "windows-!config!" -S "!root!\godot-gdext\gde-%%m" !extra!
  if errorlevel 1 (
    set "build_rc=1"
  ) else (
    cmake --build "!root!\godot-gdext\gde-%%m\build\windows-!config!" -- -j 10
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
set "bridge=%~dp0..\godot-gdext\gde-friflo-ln-compat\src"
set "dotnet=dotnet.exe"
if exist "!ProgramFiles!\dotnet\dotnet.exe" set "dotnet=!ProgramFiles!\dotnet\dotnet.exe"
if defined DOTNET_ROOT if exist "!DOTNET_ROOT!\dotnet.exe" set "dotnet=!DOTNET_ROOT!\dotnet.exe"
echo.
echo === gde-friflo-ln-compat, config !config! ===
"!dotnet!" build "!bridge!\FrifloLiteNet.csproj" -c !config! --nologo -p:InstallFrifloAddon=true
if errorlevel 1 set "build_rc=1"
exit /b 0
