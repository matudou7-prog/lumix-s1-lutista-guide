@echo off
chcp 65001 >nul
where python >nul 2>nul
if %errorlevel%==0 (
    python -B "%~dp0tools\s1_easy_wizard.py" step2
) else (
    where py >nul 2>nul
    if %errorlevel%==0 (
        py -3 -B "%~dp0tools\s1_easy_wizard.py" step2
    ) else (
        echo [未检测到 Python 环境] 请先下载并安装 Python 3.10 或更高版本 (Windows 64位)：
        echo 官方下载网址: https://www.python.org/downloads/windows/
        echo 安装时请务必勾选窗口底部的 "Add python.exe to PATH"！
    )
)
echo.
pause
