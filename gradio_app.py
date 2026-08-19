# -*- coding: utf-8 -*-
"""Gradio 版本：用于 Hugging Face Spaces 免费部署。"""

import os
import shutil
import tempfile
import zipfile

import gradio as gr

from converter import convert, ConversionError

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TEMPLATE = os.path.join(BASE_DIR, "company-template.docx")


def convert_md(md_file, template_file, images, title, author, version, date, path):
    if md_file is None:
        return None, "❌ 请先上传 Markdown 文件"

    workdir = tempfile.mkdtemp(prefix="md2docx_")

    try:
        with open(md_file.name, "r", encoding="utf-8") as f:
            md_bytes = f.read()
    except UnicodeDecodeError:
        with open(md_file.name, "rb") as f:
            md_bytes = f.read().decode("gbk", errors="replace")

    template_path = DEFAULT_TEMPLATE
    if template_file is not None:
        template_path = template_file.name
    if not os.path.exists(template_path):
        return None, "❌ 模板文件不存在，请上传模板或放置 company-template.docx"

    for img in images or []:
        if not hasattr(img, "name"):
            continue
        name = os.path.basename(img.name)
        dst = os.path.join(workdir, name)
        shutil.copy(img.name, dst)
        if name.lower().endswith(".zip"):
            try:
                with zipfile.ZipFile(dst) as z:
                    z.extractall(workdir)
                os.remove(dst)
            except zipfile.BadZipFile:
                pass

    meta = {
        "title": (title or "").strip(),
        "author": (author or "").strip(),
        "version": (version or "").strip(),
        "date": (date or "").strip(),
        "path": (path or "").strip(),
    }

    out_name = os.path.splitext(os.path.basename(md_file.name))[0] + ".docx"
    out_path = os.path.join(workdir, out_name)

    try:
        convert(md_bytes, out_path, template_path, meta=meta, workdir=workdir)
        return out_path, "✅ 转换成功！点击上方文件下载"
    except ConversionError as e:
        shutil.rmtree(workdir, ignore_errors=True)
        return None, "❌ %s" % e
    except Exception as e:
        shutil.rmtree(workdir, ignore_errors=True)
        return None, "❌ 转换失败: %s" % e


with gr.Blocks(
    title="Markdown → Word 转换工具",
    theme=gr.themes.Soft(),
) as app:
    gr.Markdown("# 📄 Markdown → Word 转换工具\n上传 Markdown 文件，自动转换为符合公司模板的 Word 文档")

    with gr.Row():
        with gr.Column(scale=1):
            md_input = gr.File(label="Markdown 文件", file_types=[".md", ".markdown"])
            template_input = gr.File(label="自定义模板（可选）", file_types=[".docx"])
            images_input = gr.File(
                label="附加资源（图片/ZIP，可选）",
                file_types=[".png", ".jpg", ".jpeg", ".gif", ".bmp", ".svg", ".webp", ".zip"],
                file_count="multiple",
            )

            with gr.Accordion("元数据（可选）", open=False):
                title_input = gr.Textbox(label="标题", placeholder="留空则自动提取首个标题")
                author_input = gr.Textbox(label="作者")
                version_input = gr.Textbox(label="版本")
                date_input = gr.Textbox(label="日期")
                path_input = gr.Textbox(label="路径")

            convert_btn = gr.Button("转换", variant="primary", size="lg")

        with gr.Column(scale=1):
            output_file = gr.File(label="下载 Word 文档")
            status = gr.Textbox(label="状态", interactive=False, lines=2)

    convert_btn.click(
        fn=convert_md,
        inputs=[md_input, template_input, images_input, title_input, author_input,
                version_input, date_input, path_input],
        outputs=[output_file, status],
    )

if __name__ == "__main__":
    app.launch(server_name="0.0.0.0", server_port=7860)
