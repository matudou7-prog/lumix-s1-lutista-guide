@echo off
chcp 65001 >nul
python -B "%~dp0tools\s1_easy_wizard.py" step2
echo.
pause
