# Markdown to Word 转换工具

将 Markdown 文档转换为符合公司模板样式的 Word 文档，自动生成封面页和目录，保留表格、图片、Mermaid 流程图等所有内容元素。

## 功能特性

- **模板继承**：通过 pandoc + 参考模板，自动应用字体、段落、页眉页脚、页面布局
- **自动封面**：从 Markdown 标题提取文档名，填充封面元数据（标题/作者/版本/日期）
- **自动目录**：从标题结构预生成目录页（TOC 域，按 F9 可刷新精确页码）
- **Mermaid 渲染**：本地 mmdc 优先，在线 API 兜底，失败保留源码
- **代码块优化**：语法高亮 + Consolas 等宽字体 + 灰色背景边框 + 紧凑行距
- **图片缩放**：超出页面内容区的图片自动等比缩小
- **标题编号**：自动去除 Markdown 中的手动编号，由 Word 模板自动生成

## 项目结构

```
md-to-doc/
├── app.py                 # Flask 网页服务（本地/部署用）
├── converter.py           # 转换核心逻辑
├── puppeteer-config.json  # mmdc puppeteer 配置（本地 Mermaid 渲染用）
├── requirements.txt       # Python 依赖
├── Dockerfile             # Docker 部署（pandoc + Python + gunicorn）
├── .dockerignore
├── .gitignore
├── static/
│   └── index.html         # 网页界面（拖拽上传 + 元数据填写）
├── templates/
│   └── company-template.docx  # 公司 Word 模板
├── scripts/
│   ├── deploy.bat         # 本地启动脚本（检查依赖 + 启动服务）
│   ├── md2docx.bat       # 命令行入口
│   ├── start-public.bat  # 公网启动入口
│   └── start-public.ps1  # 公网服务逻辑（隧道 + URL 提取 + 进程管理）
└── tests/
    ├── image.png          # 测试用图片
    └── markdown转换测试文档.md  # 测试文档
```

## 脚本说明

| 脚本                       | 用途                                                                                               | 使用方式                                       |
| -------------------------- | -------------------------------------------------------------------------------------------------- | ---------------------------------------------- |
| `scripts/deploy.bat`       | **本地网页服务**：检查 Python/pandoc/Node.js 依赖并安装，启动 Flask 服务到 `http://127.0.0.1:8090` | 双击运行                                       |
| `scripts/md2docx.bat`      | **命令行转换**：检查依赖后调用 `converter.py` 将单个 .md 文件转为 .docx                            | 拖拽 .md 文件到 .bat，或 `md2docx.bat 文档.md` |
| `scripts/start-public.bat` | **公网服务**：启动 Flask + Cloudflare 隧道，生成临时公网链接（仅显示链接，过滤冗余日志）           | 双击运行，关闭窗口即停止                       |

## 在线服务

已部署在 Railway，可直接访问（固定 URL，电脑不用开）：

> **https://md2docx-production.up.railway.app/**

打开即用，上传 Markdown 文件即可下载符合模板的 Word 文档。

## 本地使用

### 网页工具

双击 `scripts/deploy.bat`，自动检查 Python / pandoc / Node.js 依赖并启动服务，浏览器访问 `http://127.0.0.1:8090`。

### 命令行

```bash
# 基本用法
python converter.py 文档.md

# 指定输出和元数据
python converter.py 文档.md -o 输出.docx --title "标题" --author "作者" --version "1.0"

# 使用自定义模板
python converter.py 文档.md -t 自定义模板.docx

# 查看帮助
python converter.py --help
```

## 公网部署

### 方案一：Cloudflare Tunnel（免费，不绑卡）

双击 `scripts/start-public.bat`，自动启动 Flask 服务 + Cloudflare 隧道，生成公网链接。

- 免费、不绑卡、无需域名
- 需要电脑保持开机
- 每次重启 URL 会变（绑定域名可固定 URL）

### 方案二：Railway（Docker 部署，固定 URL）

1. 推送代码到 GitHub
2. 在 [railway.app](https://railway.app) 用 GitHub 登录
3. New Project → Deploy from GitHub repo → 选择仓库
4. Railway 自动检测 Dockerfile 并构建
5. Settings → Networking → Generate Domain
6. 拿到固定 URL：`https://xxx.up.railway.app`

- 固定 URL、电脑不用开
- 送 $5 免费额度（约 2-3 周）
- Docker 容器内含 pandoc，Mermaid 走在线 API

## 环境依赖

- **Python** 3.9+
- **pandoc**（[安装指南](https://pandoc.org/installing.html)）
- **Node.js + mmdc**（可选，本地 Mermaid 渲染；不装则自动用在线 API）

### Python 依赖

```
flask>=2.0
python-docx>=0.8.11
requests>=2.25
lxml>=4.6
```

## 转换流程

```
Markdown 文档
    │
    ├─ 预处理：去手动编号、提取标题
    ├─ Mermaid 渲染：本地 mmdc / 在线 API → PNG
    ├─ pandoc 转换：以模板为 reference-doc 生成 docx
    └─ 后处理：
         ├─ 注入封面页（填充元数据）
         ├─ 注入目录页（预填充 TOC 域）
         ├─ 修复缺失样式（FirstParagraph / Compact 等）
         ├─ 代码块样式增强（背景/边框/字体/行距）
         └─ 图片超尺寸缩放
              │
              ▼
         符合模板的 Word 文档
```

## 许可证

MIT
