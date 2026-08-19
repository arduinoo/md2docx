@echo off
chcp 65001 >nul
cd /d "%~dp0\.."
title Markdown to Word 部署脚本

echo ============================================
echo   Markdown to Word 服务端部署
echo ============================================
echo.

REM -- 检查 Python --
where python >nul 2>nul
if errorlevel 1 (
    echo [错误] 未检测到 Python。请安装 Python 3.9+ 并加入 PATH。
    pause
    exit /b 1
)
echo [OK] Python 已安装

REM -- 检查 pandoc --
where pandoc >nul 2>nul
if errorlevel 1 (
    echo [错误] 未检测到 pandoc。请安装 pandoc：
    echo        winget install JohnMacFarlane.Pandoc
    pause
    exit /b 1
)
echo [OK] pandoc 已安装

REM -- 检查 Node.js --
where node >nul 2>nul
if errorlevel 1 (
    echo [错误] 未检测到 Node.js。请安装 Node.js 18+：
    echo        winget install OpenJS.NodeJS.LTS
    pause
    exit /b 1
)
echo [OK] Node.js 已安装

REM -- 安装 Python 依赖 --
echo.
echo 正在安装 Python 依赖...
python -m pip install -r requirements.txt -q
echo [OK] Python 依赖已安装

REM -- 安装 mermaid-cli --
echo.
echo 正在安装 mermaid-cli（用于本地渲染 mermaid 图）...
where mmdc >nul 2>nul
if errorlevel 1 (
    npm install -g @mermaid-js/mermaid-cli
) else (
    echo [OK] mermaid-cli 已安装
)

echo.
echo ============================================
echo   部署完成！正在启动服务...
echo ============================================
echo.
echo 用户可通过浏览器访问: http://本机IP:8090
echo.

REM -- 启动服务 --
python app.py

pause
