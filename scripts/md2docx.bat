@echo off
cd /d "%~dp0\.."
title Markdown to Word - Converter

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python not found. Please install Python 3.9+ and add to PATH.
    pause
    exit /b 1
)

where pandoc >nul 2>nul
if errorlevel 1 (
    echo [ERROR] pandoc not found. Install with:
    echo        https://pandoc.org/installing.html
    echo        or: winget install JohnMacFarlane.Pandoc
    pause
    exit /b 1
)

python -c "import flask, docx, requests, lxml" 2>nul
if errorlevel 1 (
    echo Installing Python dependencies (first run only)...
    python -m pip install -r requirements.txt -q 2>nul
)

python converter.py %*

if errorlevel 1 (
    echo.
    echo Conversion failed. See error above.
    pause
)