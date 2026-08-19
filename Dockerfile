FROM python:3.11-slim

# ── pandoc（唯一系统依赖，mermaid 走在线 API）──
RUN apt-get update && apt-get install -y --no-install-recommends \
    pandoc \
    && rm -rf /var/lib/apt/lists/*

# ── Python 依赖 + gunicorn ──
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn

# ── 应用代码 ──
COPY app.py converter.py ./
COPY static/ ./static/
COPY templates/company-template.docx ./templates/

ENV PYTHONUNBUFFERED=1
EXPOSE 8080

# Render 自动设 PORT 环境变量
CMD ["sh", "-c", "gunicorn --bind 0.0.0.0:${PORT:-8080} --timeout 120 --workers 2 --threads 4 app:app"]
