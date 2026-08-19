@echo off
cd /d "%~dp0\.."
title Markdown to Word - Deploy

echo ============================================
echo   Markdown to Word - Deploy
echo ============================================
echo.

REM -- Check Python --
where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python not found. Please install Python 3.9+ and add to PATH.
    pause
    exit /b 1
)
echo [OK] Python installed

REM -- Check pandoc --
where pandoc >nul 2>nul
if errorlevel 1 (
    echo [ERROR] pandoc not found. Install with:
    echo        winget install JohnMacFarlane.Pandoc
    pause
    exit /b 1
)
echo [OK] pandoc installed

REM -- Check Node.js --
where node >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Node.js not found. Please install Node.js 18+ with:
    echo        winget install OpenJS.NodeJS.LTS
    pause
    exit /b 1
)
echo [OK] Node.js installed

REM -- Check / Install Python deps (skip if already installed) --
python -c "import flask, docx, requests, lxml" 2>nul
if errorlevel 1 (
    echo Installing Python dependencies...
    python -m pip install -r requirements.txt -q
) else (
    echo [OK] Python dependencies already installed
)

REM -- Install mermaid-cli --
echo.
echo Installing mermaid-cli (for local mermaid rendering)...
where mmdc >nul 2>nul
if errorlevel 1 (
    npm install -g @mermaid-js/mermaid-cli
) else (
    echo [OK] mermaid-cli installed
)

echo.
echo ============================================
echo   Deploy completed. Starting service...
echo ============================================
echo.
echo Visit in browser: http://localhost:8090
echo.

REM -- Start service --
python app.py

pause