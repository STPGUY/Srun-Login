@echo off
cd /d "%~dp0"
set "PYTHON_EXE=python"
if exist "%~dp0.python-path" set /p PYTHON_EXE=<"%~dp0.python-path"
start /b "" "%PYTHON_EXE%" login.py