@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cd /d "%~dp0"
title Markdown to Word 公网服务

echo ============================================
echo   Markdown to Word 公网服务启动
echo ============================================
echo.

REM -- 检查 Python --
where python >nul 2>nul
if errorlevel 1 (
    echo [错误] 未检测到 Python。请安装 Python 3.9+ 并加入 PATH。
    pause
    exit /b 1
)

REM -- 检查 pandoc --
where pandoc >nul 2>nul
if errorlevel 1 (
    echo [错误] 未检测到 pandoc。请安装 pandoc：
    echo        winget install JohnMacFarlane.Pandoc
    pause
    exit /b 1
)

REM -- 检查 cloudflared --
set "CFLARED=C:\Program Files (x86)\cloudflared\cloudflared.exe"
if not exist "!CFLARED!" (
    where cloudflared >nul 2>nul
    if !errorlevel! neq 0 (
        echo [提示] 未检测到 cloudflared，正在安装...
        winget install Cloudflare.cloudflared --source winget --accept-source-agreements --accept-package-agreements
        if not exist "!CFLARED!" (
            echo [错误] cloudflared 安装失败，请手动安装：
            echo        winget install Cloudflare.cloudflared
            pause
            exit /b 1
        )
    ) else (
        set "CFLARED=cloudflared"
    )
)
echo [OK] cloudflared 已就绪: !CFLARED!

REM -- 安装 Python 依赖 --
echo 正在检查 Python 依赖...
python -m pip install -r requirements.txt -q

REM -- 启动 Flask 服务（后台） --
echo.
echo 正在启动 Flask 服务...
start /b python app.py

REM -- 等待服务启动 --
timeout /t 3 /nobreak >nul

REM -- 启动 Cloudflare 隧道 --
echo.
echo ============================================
echo   公网隧道已启动！
echo   将上方 https://xxx.trycloudflare.com 链接
echo   分享给别人即可使用
echo ============================================
echo.
"!CFLARED!" tunnel --url http://127.0.0.1:8090

REM -- 隧道断开后清理 --
echo.
echo [提示] 公网隧道已断开。按任意键退出。
taskkill /f /im python.exe >nul 2>nul
pause
