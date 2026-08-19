# -*- coding: utf-8 -*-
"""网页服务：浏览器上传 Markdown -> 转换为符合模板的 Word 文档。

部署在服务器上，用户通过浏览器访问，无需安装任何环境。
"""

import os
import shutil
import tempfile
import zipfile

from flask import Flask, jsonify, request, send_file, abort

from converter import convert, ConversionError

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
DEFAULT_TEMPLATE = os.path.join(BASE_DIR, "templates", "company-template.docx")

IMG_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".svg", ".webp"}

app = Flask(__name__, static_folder=STATIC_DIR, static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024  # 200MB


@app.route("/")
def index():
    return send_file(os.path.join(STATIC_DIR, "index.html"))


@app.route("/api/convert", methods=["POST"])
def api_convert():
    if "file" not in request.files:
        abort(400, description="未收到 Markdown 文件")
    md_file = request.files["file"]
    if not md_file.filename:
        abort(400, description="未收到 Markdown 文件")

    md_bytes = md_file.read()
    try:
        md_text = md_bytes.decode("utf-8")
    except UnicodeDecodeError:
        md_text = md_bytes.decode("gbk", errors="replace")

    meta = {
        "title": (request.form.get("title") or "").strip(),
        "author": (request.form.get("author") or "").strip(),
        "version": (request.form.get("version") or "").strip(),
        "date": (request.form.get("date") or "").strip(),
        "path": (request.form.get("path") or "").strip(),
    }

    workdir = tempfile.mkdtemp(prefix="md2docx_")

    # 模板：默认公司模板，可上传自定义模板覆盖
    template_path = DEFAULT_TEMPLATE
    if "template" in request.files and request.files["template"].filename:
        tpl = request.files["template"]
        template_path = os.path.join(workdir, "template.docx")
        tpl.save(template_path)
    if not os.path.exists(template_path):
        abort(400, description="模板文件不存在，请上传模板或放置 company-template.docx")

    # 附加资源：图片 / zip 包
    uploads = request.files.getlist("images")
    for u in uploads:
        if not u.filename:
            continue
        name = os.path.basename(u.filename)
        save_path = os.path.join(workdir, name)
        u.save(save_path)
        # 若为 zip，解压以保留 md + 图片相对目录结构
        if name.lower().endswith(".zip"):
            try:
                with zipfile.ZipFile(save_path) as z:
                    z.extractall(workdir)
                os.remove(save_path)
            except zipfile.BadZipFile:
                pass

    out_name = os.path.splitext(os.path.basename(md_file.filename))[0] + ".docx"
    out_path = os.path.join(workdir, out_name)

    try:
        convert(md_text, out_path, template_path, meta=meta, workdir=workdir)
    except ConversionError as e:
        shutil.rmtree(workdir, ignore_errors=True)
        return jsonify({"ok": False, "error": str(e)}), 500
    except Exception as e:  # noqa: BLE001
        shutil.rmtree(workdir, ignore_errors=True)
        return jsonify({"ok": False, "error": "转换失败: %s" % e}), 500

    resp = send_file(
        out_path,
        as_attachment=True,
        download_name=out_name,
        mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

    # 下载完成后清理临时目录
    @resp.call_on_close
    def _cleanup():
        shutil.rmtree(workdir, ignore_errors=True)

    return resp


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8090"))
    print("=" * 56)
    print("  Markdown -> Word 转换服务已启动")
    print("  请在浏览器打开:  http://127.0.0.1:%d" % port)
    print("  按 Ctrl+C 退出")
    print("=" * 56)
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
