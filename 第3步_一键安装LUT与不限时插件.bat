@echo off
chcp 65001 >nul
where python >nul 2>nul
if %errorlevel%==0 goto :run_py
where py >nul 2>nul
if %errorlevel%==0 goto :run_pylauncher
echo [Python Missing] Please install Python 3.10+ (64-bit) and check Add python.exe to PATH:
echo https://www.python.org/downloads/windows/
goto :end
:run_py
python -B "%~dp0tools\s1_easy_wizard.py" step3
goto :end
:run_pylauncher
py -3 -B "%~dp0tools\s1_easy_wizard.py" step3
:end
echo.
pause
