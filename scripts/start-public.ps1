# start-public.ps1
# Markdown to Word 公网服务 - Cloudflare Tunnel
# 策略：Flask 先启动并等就绪 -> 启动隧道 -> 显示链接 -> 打开浏览器
# 这样浏览器打开 URL 时 Flask 已经在响应，不会 502

$ErrorActionPreference = "Continue"
$ProjectDir = Split-Path -Parent -Path $PSScriptRoot
if (-not $ProjectDir) { $ProjectDir = Get-Location }
Set-Location $ProjectDir

Write-Host ""
Write-Host "  ============================================" -ForegroundColor Cyan
Write-Host "    Markdown to Word 公网服务启动" -ForegroundColor Cyan
Write-Host "  ============================================" -ForegroundColor Cyan
Write-Host ""

# -- 检查 Python --
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "  [错误] 未检测到 Python，请安装 Python 3.9+ 并加入 PATH" -ForegroundColor Red
    Read-Host "  按回车退出"
    exit 1
}

# -- 检查 pandoc --
if (-not (Get-Command pandoc -ErrorAction SilentlyContinue)) {
    Write-Host "  [错误] 未检测到 pandoc" -ForegroundColor Red
    Read-Host "  按回车退出"
    exit 1
}

# -- 检查 cloudflared --
$cfPath = "C:\Program Files (x86)\cloudflared\cloudflared.exe"
if (-not (Test-Path $cfPath)) {
    $cfCmd = Get-Command cloudflared -ErrorAction SilentlyContinue
    if ($cfCmd) {
        $cfPath = $cfCmd.Source
    } else {
        Write-Host "  [提示] 未检测到 cloudflared，正在安装..." -ForegroundColor Yellow
        winget install Cloudflare.cloudflared --source winget --accept-source-agreements --accept-package-agreements 2>&1 | Out-Null
        if (-not (Test-Path $cfPath)) {
            $cfCmd = Get-Command cloudflared -ErrorAction SilentlyContinue
            if ($cfCmd) { $cfPath = $cfCmd.Source }
        }
    }
}
if (-not (Test-Path $cfPath)) {
    Write-Host "  [错误] cloudflared 未安装：winget install Cloudflare.cloudflared" -ForegroundColor Red
    Read-Host "  按回车退出"
    exit 1
}
Write-Host "  [OK] cloudflared 已就绪" -ForegroundColor Green

# -- 检查/安装 Python 依赖（已安装则跳过）--
python -c "import flask, docx, requests, lxml" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "  正在安装 Python 依赖..." -ForegroundColor Yellow
    try { python -m pip install -r requirements.txt -q 2>&1 | Out-Null } catch {}
} else {
    Write-Host "  [OK] Python 依赖已安装" -ForegroundColor Green
}

# -- 0. 清理残留进程（多次点击时先停掉旧的，避免端口冲突/多隧道）--
Get-CimInstance Win32_Process -Filter "name='cloudflared.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -match '8090' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Get-CimInstance Win32_Process -Filter "name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -match 'app\.py' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Remove-Item "$env:TEMP\md2docx_tunnel.log", "$env:TEMP\md2docx_tunnel_err.log" -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 1

# -- 1. 先启动 Flask（后台隐藏窗口，不重定向输出避免 WinError 10038）--
Write-Host "  正在启动 Flask 服务..." -ForegroundColor Yellow
$flask = Start-Process -FilePath "python" `
    -ArgumentList "app.py" `
    -WindowStyle Hidden -PassThru

# -- 2. 等待 Flask HTTP 就绪（最多 30 秒）--
$flaskReady = $false
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 1
    if ($flask.HasExited) {
        Write-Host "  [错误] Flask 进程已退出，请检查 app.py 是否可正常运行" -ForegroundColor Red
        Read-Host "  按回车退出"
        exit 1
    }
    try {
        $r = Invoke-WebRequest -Uri "http://127.0.0.1:8090" -UseBasicParsing -TimeoutSec 2
        if ($r.StatusCode -eq 200) { $flaskReady = $true; break }
    } catch {}
}
if (-not $flaskReady) {
    Write-Host "  [错误] Flask 启动超时（30 秒未响应）" -ForegroundColor Red
    Stop-Process -Id $flask.Id -Force -ErrorAction SilentlyContinue
    Read-Host "  按回车退出"
    exit 1
}
Write-Host "  [OK] Flask 服务已就绪 (http://127.0.0.1:8090)" -ForegroundColor Green

# -- 3. 启动 cloudflared 隧道（后台，输出到日志）--
Write-Host "  正在建立公网隧道..." -ForegroundColor Yellow
$tunnelErr = "$env:TEMP\md2docx_tunnel_err.log"
Remove-Item $tunnelErr -Force -ErrorAction SilentlyContinue
$cf = Start-Process -FilePath $cfPath `
    -ArgumentList "tunnel","--url","http://127.0.0.1:8090" `
    -WindowStyle Hidden -PassThru `
    -RedirectStandardError $tunnelErr

# -- 4. 等待 URL 出现在 stderr 日志中 --
$url = $null
for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep -Seconds 2
    $errContent = Get-Content $tunnelErr -ErrorAction SilentlyContinue -Raw
    if ($errContent) {
        # 排除 api.trycloudflare.com（API 地址，非隧道链接）
        $m = [regex]::Match($errContent, 'https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com')
        if ($m.Success) { $url = $m.Value; break }
    }
}

if (-not $url) {
    Write-Host ""
    Write-Host "  [错误] 隧道建立失败，可能是网络/DNS 问题" -ForegroundColor Red
    Write-Host "  --- 隧道日志（最后 10 行）---" -ForegroundColor Yellow
    Get-Content $tunnelErr -ErrorAction SilentlyContinue | Select-Object -Last 10
    Write-Host "  ---------------"
    Stop-Process -Id $cf.Id -Force -ErrorAction SilentlyContinue
    Stop-Process -Id $flask.Id -Force -ErrorAction SilentlyContinue
    Remove-Item $tunnelErr -Force -ErrorAction SilentlyContinue
    Read-Host "  按回车退出"
    exit 1
}

# -- 5. 把链接写入文件，方便复制 --
$linkFile = Join-Path $ProjectDir "公网链接.txt"
"url = $url" | Out-File -FilePath $linkFile -Encoding utf8 -Force

# -- 6. 复制到剪贴板 --
try {
    Set-Clipboard -Value $url
    $clipMsg = "链接已复制到剪贴板"
} catch {
    $clipMsg = "剪贴板复制失败，请手动复制"
}

# -- 7. 清屏 + 突出显示链接 --
Clear-Host
Write-Host ""
Write-Host "  +============================================================+" -ForegroundColor Yellow
Write-Host "  |                                                            |" -ForegroundColor Yellow
Write-Host "  |            *  *  *   公网链接已生成   *  *  *               |" -ForegroundColor Yellow
Write-Host "  |                                                            |" -ForegroundColor Yellow
Write-Host "  +============================================================+" -ForegroundColor Yellow
Write-Host ""
Write-Host "  公网链接（下面带底色的这一行）：" -ForegroundColor Green
Write-Host ""
Write-Host "  $url" -ForegroundColor White -BackgroundColor DarkMagenta
Write-Host ""
Write-Host "  $clipMsg" -ForegroundColor Green
Write-Host "  链接已保存到文件：$linkFile" -ForegroundColor Green
Write-Host "  浏览器即将自动打开，分享此链接给别人即可使用" -ForegroundColor Green
Write-Host ""
Write-Host "  服务运行中，按 Ctrl+C 停止服务并退出" -ForegroundColor Cyan
Write-Host ""

# -- 8. 自动打开浏览器（此时 Flask 已就绪，链接可正常访问）--
Start-Sleep -Seconds 1
try { Start-Process $url } catch {}

# -- 9. 阻塞等待，定期健康检查，Ctrl+C 退出 --
try {
    while ($true) {
        Start-Sleep -Seconds 10
        if ($flask.HasExited) {
            Write-Host "  [警告] Flask 进程已退出" -ForegroundColor Red
            break
        }
        if ($cf.HasExited) {
            Write-Host "  [警告] 隧道进程已退出" -ForegroundColor Red
            break
        }
    }
} finally {
    Write-Host ""
    Write-Host "  正在关闭服务..." -ForegroundColor Yellow
    Stop-Process -Id $cf.Id -Force -ErrorAction SilentlyContinue
    Stop-Process -Id $flask.Id -Force -ErrorAction SilentlyContinue
    Remove-Item $tunnelErr -Force -ErrorAction SilentlyContinue
    Remove-Item $linkFile -Force -ErrorAction SilentlyContinue
    Write-Host "  已退出，链接失效。" -ForegroundColor Green
}