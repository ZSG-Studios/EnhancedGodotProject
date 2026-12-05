@echo off
rem Historical SDK build selector. Generated-only xmake; product/IDE metadata stays intact.
rem Set EGP_XMAKE_EXECUTABLE or pass --xmake to the isolated host client.
setlocal
python "%~dp0xmake\docs\ci.py" target --workspace "%~dp0.." --target egp-sdk %*
exit /b %errorlevel%
