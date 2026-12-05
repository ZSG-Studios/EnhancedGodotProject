@echo off
rem Route binding generation to isolated xmake output; never mirror or write a live project.
setlocal
python "%~dp0xmake\docs\bindings_entry.py" --workspace "%~dp0.." %*
exit /b %errorlevel%
