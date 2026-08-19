@echo off
chcp 65001 >nul
cd /d "%~dp0\.."
title Markdown to Word 转换工具

where python >nul 2>nul
if errorlevel 1 (
    echo [错误] 未检测到 Python。请先安装 Python 3.9 或更高版本，并勾选 "Add Python to PATH"。
    pause
    exit /b 1
)

where pandoc >nul 2>nul
if errorlevel 1 (
    echo [错误] 未检测到 pandoc。请安装 pandoc 并加入 PATH：
    echo        官网 https://pandoc.org/installing.html
    echo        或 winget install JohnMacFarlane.Pandoc
    pause
    exit /b 1
)

echo 正在检查依赖库（首次运行会自动安装）...
python -m pip install -r requirements.txt -q 2>nul

python converter.py %*

if errorlevel 1 (
    echo.
    echo 转换失败，请检查上方错误信息。
    pause
)
