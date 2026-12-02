@echo off
setlocal EnableDelayedExpansion
rem Builds one or more gde-* GDExtensions under egp-gde with the VS toolchain.
rem   build-gdext.bat [module^|base^|all] [debug^|release]
rem   module: glaze, fastnoise2, opus, gpui, duckdb, limboai, box2d, box3d, litenet, friflo-ecs, friflo-ln-compat, boxln-compat
rem   EGP_GDE_PROJECT_DIR and EGP_GDE_BUILD_ROOT override the addon destination and build outputs.
set "module=%~1"
if "%module%"=="" set "module=all"
if /i "%module:~0,4%"=="gde-" set "module=%module:~4%"
set "config=%~2"
if "%config%"=="" set "config=debug"
if /i "%config%"=="debug" (
  set "config=debug"
  set "managed_config=Debug"
) else if /i "%config%"=="release" (
  set "config=release"
  set "managed_config=Release"
) else (
  echo Supported configurations are debug and release.
  exit /b 2
)

for %%I in ("%~dp0..") do set "root=%%~fI"
if /i "!module!"=="all" (
  set "modules=box2d box3d litenet friflo-ecs boxln-compat limboai opus glaze fastnoise2"
  call :check_gpui
  if defined gpui_unavailable (
    echo Skipping GPUI: !gpui_unavailable!
  ) else (
    set "modules=!modules! gpui"
  )
  set "modules=!modules! duckdb"
) else if /i "!module!"=="base" (
  set "modules=box2d box3d litenet friflo-ecs boxln-compat limboai opus"
) else (
  set "modules=!module!"
  if /i "!module!"=="gpui" (
    call :check_gpui
    if defined gpui_unavailable (
      >&2 echo Cannot build GPUI: !gpui_unavailable!
      exit /b 1
    )
  )
)

rem vcvars64 can reset PATH, so resolve the managed install tools first.
set "pwsh="
set "egp_git_bin="
for /f "delims=" %%I in ('"%SystemRoot%\System32\where.exe" pwsh.exe 2^>nul') do if not defined pwsh set "pwsh=%%I"
for /f "delims=" %%I in ('"%SystemRoot%\System32\where.exe" git.exe 2^>nul') do if not defined egp_git_bin set "egp_git_bin=%%~dpI"
if not defined pwsh if exist "%ProgramFiles%\PowerShell\7\pwsh.exe" set "pwsh=%ProgramFiles%\PowerShell\7\pwsh.exe"
if /i not "!module!"=="friflo-ln-compat" (
  call :initialize_native_tools
  if errorlevel 1 exit /b 1
)
set "VSEXT=C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE\CommonExtensions\Microsoft\CMake"
set "project_dir=!root!\egp-project"
if defined EGP_GDE_PROJECT_DIR for %%I in ("!EGP_GDE_PROJECT_DIR!") do set "project_dir=%%~fI"
set "build_root=!root!\.egp-data\build"
if defined EGP_GDE_BUILD_ROOT for %%I in ("!EGP_GDE_BUILD_ROOT!") do set "build_root=%%~fI"
set "friflo_addon=!project_dir!\addons\gde_friflo_ecs"
set "friflo_provenance=!friflo_addon!\managed\friflo-provenance.json"
set "PATH=%~dp0python\python;!VSEXT!\CMake\bin;!VSEXT!\Ninja;!PATH!"
if defined egp_git_bin set "PATH=!egp_git_bin!;!PATH!"
if exist "!ProgramFiles!\dotnet\dotnet.exe" set "PATH=!ProgramFiles!\dotnet;!PATH!"
if defined DOTNET_ROOT if exist "!DOTNET_ROOT!\dotnet.exe" set "PATH=!DOTNET_ROOT!;!PATH!"

if /i "!module!"=="friflo-ln-compat" (
  call :install_friflo_bridge
  exit /b !errorlevel!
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
  if /i "%%m"=="duckdb" if defined EGP_DUCKDB_ARCHIVE (
    set extra="-DEGP_DUCKDB_ARCHIVE:FILEPATH=!EGP_DUCKDB_ARCHIVE!"
  )
  set "native_build=!build_root!\gdext\gde-%%m\windows-!config!"
  cmake --preset "windows-!config!" -S "!root!\egp-gde\gde-%%m" -B "!native_build!" "-DGDE_PROJECT_DIR=!project_dir!" !extra!
  if not errorlevel 1 (
    cmake --build "!native_build!" -- -j 10
    if not errorlevel 1 if /i "%%m"=="friflo-ecs" call :install_friflo_ecs
  )
  if errorlevel 1 if "!build_rc!"=="0" set "build_rc=!errorlevel!"
)
if "!build_rc!"=="0" (
  if /i "%module%"=="base" call :install_friflo_bridge
  if /i "%module%"=="all" call :install_friflo_bridge
  if errorlevel 1 set "build_rc=!errorlevel!"
)
exit /b !build_rc!

:check_gpui
set "gpui_unavailable="
set "gpui_dir=!root!\egp-gde\gde-gpui"
if not exist "!gpui_dir!\CMakeLists.txt" (
  set "gpui_unavailable=The separately distributed GPUI module is required at egp-gde\gde-gpui."
  exit /b 0
)
for %%F in (gpui.cpp gpui.h quickjs\quickjs.c quickjs\quickjs.h) do (
  if not exist "!gpui_dir!\gpui-kit-cpp-dist\%%F" (
    set "gpui_unavailable=Install the complete gpui-kit-cpp-dist under egp-gde\gde-gpui. Missing %%F."
    exit /b 0
  )
)
exit /b 0

:initialize_native_tools
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 (
  echo vcvars64 failed
  exit /b 1
)
rem Some VS installations find MSVC but omit the Windows SDK from the build environment.
if not exist "!WindowsSdkDir!Include\!WindowsSDKVersion!ucrt\stddef.h" (
  call :find_windows_sdk
  exit /b !errorlevel!
)
exit /b 0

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

:install_friflo_ecs
if not defined pwsh (
  echo PowerShell 7 is required to install the Friflo ECS managed addon.
  exit /b 1
)
"!pwsh!" -NoProfile -File "!root!\egp-gde\gde-friflo-ecs\managed\install.ps1" ^
  -Configuration !managed_config! -AddonPath "!friflo_addon!" ^
  -ArtifactsPath "!build_root!\managed\gde-friflo-ecs\!config!"
exit /b !errorlevel!

:install_friflo_bridge
set "bridge=!root!\egp-gde\gde-friflo-ln-compat\src"
echo.
echo === gde-friflo-ln-compat, config !config! ===
if not defined pwsh (
  echo PowerShell 7 is required to verify the installed Friflo ECS addon.
  exit /b 1
)
"!pwsh!" -NoProfile -Command "$ErrorActionPreference='Stop'; $p=ConvertFrom-Json -InputObject ([IO.File]::ReadAllText($env:friflo_provenance)); if ($p.configuration -cne $env:managed_config) { exit 1 }"
if errorlevel 1 (
  echo Install gde-friflo-ecs in !config! in the same destination before building gde-friflo-ln-compat.
  exit /b 1
)
dotnet.exe build "!bridge!\FrifloLiteNet.csproj" -c !managed_config! ^
  --artifacts-path "!build_root!\managed\gde-friflo-ln-compat" --nologo -p:InstallFrifloAddon=true ^
  "-p:GdeProjectDir=!project_dir!" "-p:FrifloEcsAddonPath=!friflo_addon!"
exit /b !errorlevel!
