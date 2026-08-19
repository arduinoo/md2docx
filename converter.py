# -*- coding: utf-8 -*-
"""Markdown -> Word(.docx) 转换核心模块。

工作流程：
  1. 预处理 Markdown：提取标题、剥离手写编号、标题层级上移、渲染 mermaid 为图片。
  2. pandoc (gfm) 将 Markdown 转为 docx，使用公司模板作为 reference（继承样式/页眉页脚/页面设置）。
  3. 后处理：修正缺失样式、注入模板封面 + 目录、回填封面字段、设置目录自动更新。
"""

import base64
import datetime
import os
import re
import shutil
import subprocess
import tempfile
import zipfile

from lxml import etree

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
XML_NS = "http://www.w3.org/XML/1998/namespace"
WP_NS = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"

W = "{%s}" % W_NS
R = "{%s}" % R_NS
PKG = "{%s}" % PKG_REL_NS
XML = "{%s}" % XML_NS
WP = "{%s}" % WP_NS
A = "{%s}" % A_NS

PANDOC = "pandoc"


class ConversionError(Exception):
    pass


# --------------------------------------------------------------------------- #
# mermaid 渲染（本地 mmdc 优先，在线 API 兜底）
# --------------------------------------------------------------------------- #

def _render_mermaid_local(code, workdir, timeout=60):
    """使用本地 mmdc (mermaid-cli) 渲染 mermaid 为 PNG。"""
    mmd_path = os.path.join(workdir, "_mermaid_tmp.mmd")
    png_path = os.path.join(workdir, "_mermaid_tmp.png")
    with open(mmd_path, "w", encoding="utf-8") as f:
        f.write(code)

    # Windows 上 mmdc 是 .cmd 文件，需 shell=True 或完整路径
    mmdc_exe = shutil.which("mmdc")
    if mmdc_exe:
        cmd = [mmdc_exe, "-i", mmd_path, "-o", png_path, "-w", "1200", "-b", "white"]
        # Docker/Linux 下使用系统 chromium
        pptr_cfg = os.path.join(os.path.dirname(os.path.abspath(__file__)), "puppeteer-config.json")
        if os.path.exists(pptr_cfg):
            cmd += ["--puppeteerConfigFile", pptr_cfg]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            if proc.returncode == 0 and os.path.exists(png_path):
                with open(png_path, "rb") as f:
                    return f.read()
        except (subprocess.TimeoutExpired, Exception):
            pass

    # 回退 npx
    cmd_str = 'npx @mermaid-js/mermaid-cli -i "%s" -o "%s" -w 1200 -b white' % (mmd_path, png_path)
    try:
        proc = subprocess.run(cmd_str, shell=True, capture_output=True, text=True, timeout=timeout)
        if proc.returncode == 0 and os.path.exists(png_path):
            with open(png_path, "rb") as f:
                return f.read()
    except (subprocess.TimeoutExpired, Exception):
        pass
    raise ConversionError("mmdc 本地渲染失败")


def _render_mermaid_online(code, timeout=30):
    """使用在线 API 渲染 mermaid 为 PNG。"""
    data = code.encode("utf-8")
    b64_url = base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")

    import requests

    last_err = None
    urls = [
        "https://mermaid.ink/img/%s?type=png" % b64_url,
        "https://kroki.io/mermaid/png/%s" % b64_url,
    ]
    for url in urls:
        try:
            r = requests.get(url, timeout=timeout)
            if r.status_code == 200 and r.content[:8] == b"\x89PNG\r\n\x1a\n":
                return r.content
            last_err = "HTTP %s" % r.status_code
        except Exception as e:  # noqa: BLE001
            last_err = str(e)
    raise ConversionError("在线渲染失败: %s" % last_err)


def render_mermaid(code, workdir=None, timeout=60):
    """将 mermaid 源码渲染为 PNG，返回 bytes。

    优先使用本地 mmdc，失败则回退在线 API，再失败抛异常由调用方兜底。
    """
    workdir = workdir or tempfile.mkdtemp(prefix="mermaid_")
    # 1. 本地 mmdc
    try:
        return _render_mermaid_local(code, workdir, timeout)
    except Exception:
        pass
    # 2. 在线 API
    try:
        return _render_mermaid_online(code, timeout=30)
    except Exception:
        pass
    raise ConversionError("mermaid 渲染失败（本地 mmdc 和在线 API 均不可用）")


# --------------------------------------------------------------------------- #
# Markdown 预处理
# --------------------------------------------------------------------------- #

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_NUM_PREFIX_RE = re.compile(r"^\d+(?:\.\d+)*[\s\.、．]*")

_MERMAID_RE = re.compile(r"```mermaid\s*\n(.*?)```", re.DOTALL)


def _strip_manual_number(text):
    return _NUM_PREFIX_RE.sub("", text)


def preprocess_markdown(md_text):
    """返回 (title, new_md_text)。

    - 第一个一级标题视作文档标题（用于封面）。
    - 其余标题整体上移一级（## -> #），匹配模板 heading 1/2/3 的层级。
    - 剥离标题手写编号，交由模板自动编号，避免双重编号。
    """
    lines = md_text.split("\n")
    out = []
    title = None
    found_title = False
    for line in lines:
        m = _HEADING_RE.match(line)
        if m:
            hashes, text = m.group(1), m.group(2).strip()
            level = len(hashes)
            if level == 1 and not found_title:
                title = text
                found_title = True
                continue  # 标题移入封面
            new_level = max(1, level - 1)
            text = _strip_manual_number(text)
            out.append("#" * new_level + " " + text)
        else:
            out.append(line)
    return title, "\n".join(out)


def replace_mermaid(md_text, workdir):
    """渲染所有 ```mermaid``` 代码块为 PNG，替换为图片引用。返回 (new_md, rendered_files)。"""
    rendered = []

    def repl(m):
        code = m.group(1).strip()
        try:
            png = render_mermaid(code, workdir)
        except Exception:  # noqa: BLE001
            # 渲染失败时保留源码，确保内容不丢失
            return "```mermaid\n" + code + "\n```"
        fn = "mermaid_%d.png" % len(rendered)
        with open(os.path.join(workdir, fn), "wb") as f:
            f.write(png)
        rendered.append(fn)
        return "![diagram](%s)" % fn

    return _MERMAID_RE.sub(repl, md_text), rendered


# --------------------------------------------------------------------------- #
# pandoc
# --------------------------------------------------------------------------- #

def run_pandoc(md_path, reference_docx, out_docx, resource_paths=None):
    cmd = [
        PANDOC,
        md_path,
        "-f", "gfm+tex_math_dollars",
        "-t", "docx",
        "--reference-doc=" + reference_docx,
        "--highlight-style=pygments",
    ]
    if resource_paths:
        cmd.append("--resource-path=" + os.pathsep.join(resource_paths))
    else:
        cmd.append("--resource-path=" + os.path.dirname(md_path))
    cmd.extend(["-o", out_docx])
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise ConversionError("pandoc 转换失败:\n" + proc.stderr[:2000])
    return out_docx


# --------------------------------------------------------------------------- #
# 后处理：XML 工具
# --------------------------------------------------------------------------- #

def _read_zip(zipf, name):
    return zipf.read(name)


def _load_rels(zipf):
    """读取 word/_rels/document.xml.rels，返回 {rel_id: target}。"""
    raw = zipf.read("word/_rels/document.xml.rels")
    root = etree.fromstring(raw)
    return {r.get("Id"): r.get("Target") for r in root}


def _remap_tree(tree, tmpl_rel_map, pandoc_rel_map):
    """把注入的模板 XML 中的 r:id/r:embed/r:link 按名称映射到 pandoc 的 rId。"""
    pandoc_id_by_target = {v: k for k, v in pandoc_rel_map.items()}
    for el in tree.iter():
        for attr, val in list(el.attrib.items()):
            if attr.startswith(R) or attr.startswith(PKG):
                if val in tmpl_rel_map:
                    tgt = tmpl_rel_map[val]
                    if tgt in pandoc_id_by_target:
                        el.attrib[attr] = pandoc_id_by_target[tgt]


def _text_nodes_containing(elem, substr):
    for t in elem.iter(W + "t"):
        if t.text and substr in t.text:
            yield t


def _set_cell_text(tc, text):
    paragraphs = tc.findall(W + "p")
    if paragraphs:
        # 保留第一个段落的 pPr（对齐、缩进等属性），只清除内容
        p = paragraphs[0]
        for child in list(p):
            tag = etree.QName(child).localname
            if tag in ("r", "hyperlink", "bookmarkStart", "bookmarkEnd", "fldSimple"):
                p.remove(child)
        # 添加干净的文本 run
        r = etree.SubElement(p, W + "r")
        t = etree.SubElement(r, W + "t")
        t.text = text or ""
        t.set(XML + "space", "preserve")
        # 删除多余的段落
        for extra in paragraphs[1:]:
            tc.remove(extra)
    else:
        p = etree.SubElement(tc, W + "p")
        r = etree.SubElement(p, W + "r")
        t = etree.SubElement(r, W + "t")
        t.text = text or ""
        t.set(XML + "space", "preserve")


def _populate_cover(cover_tree, meta):
    title = meta.get("title") or ""
    author = meta.get("author") or ""
    path = meta.get("path") or ""
    date = meta.get("date") or datetime.date.today().strftime("%Y/%m/%d")
    version = meta.get("version") or "1.0.0"

    # 标题占位符替换（标题段 + "名称：xxx"）
    for t in _text_nodes_containing(cover_tree, "概要设计模版"):
        t.text = t.text.replace("概要设计模版", title)
    # 所有者 / 访问路径
    for t in cover_tree.iter(W + "t"):
        if t.text and t.text.strip().startswith("所有者"):
            t.text = ("所有者：" + author) if author else "所有者："
        elif t.text and t.text.strip().startswith("访问路径"):
            t.text = ("访问路径：" + path) if path else "访问路径："
    # 版本历史表：第二行 = 维护日期 / 版本 / 人员
    for tbl in cover_tree.iter(W + "tbl"):
        rows = tbl.findall(W + "tr")
        if len(rows) >= 2:
            cells = rows[1].findall(W + "tc")
            if len(cells) >= 1:
                _set_cell_text(cells[0], date)
            if len(cells) >= 2:
                _set_cell_text(cells[1], version)
            if len(cells) >= 3:
                _set_cell_text(cells[2], author)
            break


# --------------------------------------------------------------------------- #
# 后处理：图片缩放（防溢出页面）
# --------------------------------------------------------------------------- #

def _scale_images(new_body, max_h_emu=8200000, max_w_emu=6000000):
    """缩放超出页面内容区域的图片，等比缩小到可容纳范围。

    max_h_emu / max_w_emu: 页面内容区 EMU 上限（含安全余量）。
    模板 Letter 页面 15840x12240 twip，margins 1134 twip →
    内容区 13572x9972 twip ≈ 8.62M x 6.33M EMU，取 95% 安全余量。
    """
    for tag in ("inline", "anchor"):
        for container in new_body.iter(WP + tag):
            ext = container.find(WP + "extent")
            if ext is None:
                continue
            cx = int(ext.get("cx", "0"))
            cy = int(ext.get("cy", "0"))
            if not cx or not cy:
                continue

            scale = 1.0
            if cx > max_w_emu:
                scale = min(scale, max_w_emu / cx)
            if cy > max_h_emu:
                scale = min(scale, max_h_emu / cy)

            if scale >= 1.0:
                continue

            new_cx = str(int(cx * scale))
            new_cy = str(int(cy * scale))
            ext.set("cx", new_cx)
            ext.set("cy", new_cy)

            # 同步更新 a:ext（图形内部尺寸）
            for a_ext in container.iter(A + "ext"):
                a_ext.set("cx", new_cx)
                a_ext.set("cy", new_cy)


# --------------------------------------------------------------------------- #
# 后处理：TOC 预填充
# --------------------------------------------------------------------------- #

def _extract_headings(md_text):
    """从预处理后的 Markdown 中提取标题列表，返回 [(level, text), ...]。"""
    headings = []
    for line in md_text.split("\n"):
        m = _HEADING_RE.match(line)
        if m:
            level = len(m.group(1))
            text = m.group(2).strip()
            headings.append((level, text))
    return headings


def _build_toc_entries(headings):
    """从标题列表生成 TOC 条目段落（w:p 元素列表），含自动编号。"""
    entries = []
    page = 1
    counters = {}
    for level, text in headings:
        lvl = min(level, 9)
        # 计算层级编号
        counters[lvl] = counters.get(lvl, 0) + 1
        for l in range(lvl + 1, 10):
            counters.pop(l, None)
        num_parts = [str(counters.get(l, 0)) for l in range(1, lvl + 1) if l in counters]
        number = ".".join(num_parts)

        p = etree.Element(W + "p")
        pPr = etree.SubElement(p, W + "pPr")
        pStyle = etree.SubElement(pPr, W + "pStyle")
        pStyle.set(W + "val", "TOC%d" % lvl)
        tabs = etree.SubElement(pPr, W + "tabs")
        # 左 tab（序号后）
        tab1 = etree.SubElement(tabs, W + "tab")
        tab1.set(W + "val", "left")
        tab1.set(W + "pos", str(840 * lvl))
        # 右 tab + 引导线（页码前）
        tab2 = etree.SubElement(tabs, W + "tab")
        tab2.set(W + "val", "right")
        tab2.set(W + "leader", "dot")
        tab2.set(W + "pos", "9962")

        # 序号
        r = etree.SubElement(p, W + "r")
        t = etree.SubElement(r, W + "t")
        t.text = number
        t.set(XML + "space", "preserve")
        # tab
        r_tab = etree.SubElement(p, W + "r")
        etree.SubElement(r_tab, W + "tab")
        # 标题文字
        r2 = etree.SubElement(p, W + "r")
        t2 = etree.SubElement(r2, W + "t")
        t2.text = text
        t2.set(XML + "space", "preserve")
        # tab 到页码
        r3 = etree.SubElement(p, W + "r")
        etree.SubElement(r3, W + "tab")
        # 页码
        r4 = etree.SubElement(p, W + "r")
        t3 = etree.SubElement(r4, W + "t")
        t3.text = str(page)

        entries.append(p)
        page += 1
    return entries


def _fill_toc_result(new_body, headings):
    """在 new_body 中找到 TOC 域，用生成的条目替换缓存结果。"""
    children = list(new_body)

    # Phase 1: 找含 TOC instrText 的 begin 段落
    begin_idx = None
    for i, child in enumerate(children):
        if etree.QName(child).localname != "p":
            continue
        has_begin = any(
            fc.get(W + "fldCharType") == "begin"
            for fc in child.iter(W + "fldChar")
        )
        if has_begin:
            instr = "".join(t.text or "" for t in child.iter(W + "instrText"))
            if "TOC" in instr:
                begin_idx = i
                break

    if begin_idx is None:
        return

    # Phase 2: 从 begin 起跟踪嵌套层数，nesting 归零 = TOC end
    end_idx = None
    nesting = 0
    for i in range(begin_idx, len(children)):
        child = children[i]
        if etree.QName(child).localname != "p":
            continue
        for fc in child.iter(W + "fldChar"):
            fctype = fc.get(W + "fldCharType")
            if fctype == "begin":
                nesting += 1
            elif fctype == "end":
                nesting -= 1
                if nesting == 0:
                    end_idx = i
                    break
        if end_idx is not None:
            break

    if end_idx is None or begin_idx == end_idx:
        return

    # 在 begin 段落中，找到第一个 separate fldChar，删除其后的所有子元素
    begin_p = children[begin_idx]
    kids = list(begin_p)
    sep_idx = None
    for i, kid in enumerate(kids):
        if kid.tag == W + "pPr":
            continue
        for fc in kid.iter(W + "fldChar"):
            if fc.get(W + "fldCharType") == "separate":
                sep_idx = i
                break
        if sep_idx is not None:
            break
    if sep_idx is not None:
        for kid in kids[sep_idx + 1:]:
            begin_p.remove(kid)

    # 删除 begin 和 end 之间的旧条目段落
    for child in children[begin_idx + 1:end_idx]:
        new_body.remove(child)

    # 在 end 段落前插入新条目
    end_p = children[end_idx]
    entries = _build_toc_entries(headings)
    for entry in entries:
        end_p.addprevious(entry)


# --------------------------------------------------------------------------- #
# 后处理：样式补丁
# --------------------------------------------------------------------------- #

def _style_shim(styles_bytes):
    root = etree.fromstring(styles_bytes)

    def exists(style_id):
        return any(s.get(W + "styleId") == style_id for s in root.iter(W + "style"))

    def add_para_style(style_id, name, based_on, ppr_fn=None):
        if exists(style_id):
            return
        st = etree.SubElement(root, W + "style")
        st.set(W + "type", "paragraph")
        st.set(W + "styleId", style_id)
        nm = etree.SubElement(st, W + "name")
        nm.set(W + "val", name)
        bo = etree.SubElement(st, W + "basedOn")
        bo.set(W + "val", based_on)
        if ppr_fn is not None:
            pPr = etree.SubElement(st, W + "pPr")
            ppr_fn(pPr)

    def _compact_pr(pPr):
        ind = etree.SubElement(pPr, W + "ind")
        ind.set(W + "firstLineChars", "0")
        ind.set(W + "firstLine", "0")
        sp = etree.SubElement(pPr, W + "spacing")
        sp.set(W + "before", "0")
        sp.set(W + "after", "0")
        sp.set(W + "line", "240")
        sp.set(W + "lineRule", "auto")

    def _blocktext_pr(pPr):
        ind = etree.SubElement(pPr, W + "ind")
        ind.set(W + "firstLineChars", "0")
        ind.set(W + "firstLine", "0")
        ind.set(W + "left", "720")

    add_para_style("FirstParagraph", "First Paragraph", "a0")
    add_para_style("Compact", "Compact", "a0", _compact_pr)
    add_para_style("BlockText", "Block Text", "a0", _blocktext_pr)

    # -- 代码块样式增强 --
    def _ensure_rPr(style_el):
        rPr = style_el.find(W + "rPr")
        if rPr is None:
            rPr = etree.SubElement(style_el, W + "rPr")
        return rPr

    def _ensure_pPr(style_el):
        pPr = style_el.find(W + "pPr")
        if pPr is None:
            pPr = etree.SubElement(style_el, W + "pPr")
        return pPr

    def _set_code_fonts(rPr):
        rf = rPr.find(W + "rFonts")
        if rf is None:
            rf = etree.SubElement(rPr, W + "rFonts")
        rf.set(W + "ascii", "Consolas")
        rf.set(W + "hAnsi", "Consolas")
        rf.set(W + "eastAsia", "宋体")

    def _set_code_size(rPr, half_pts=18):
        sz = rPr.find(W + "sz")
        if sz is None:
            sz = etree.SubElement(rPr, W + "sz")
        sz.set(W + "val", str(half_pts))
        szCs = rPr.find(W + "szCs")
        if szCs is None:
            szCs = etree.SubElement(rPr, W + "szCs")
        szCs.set(W + "val", str(half_pts))

    for s in root.iter(W + "style"):
        sid = s.get(W + "styleId")
        if sid == "SourceCode":
            # 段落级：背景色 + 边框 + 缩进 + 间距
            pPr = _ensure_pPr(s)
            # 背景色
            shd = etree.SubElement(pPr, W + "shd")
            shd.set(W + "val", "clear")
            shd.set(W + "color", "auto")
            shd.set(W + "fill", "F5F5F5")
            # 边框
            pBdr = etree.SubElement(pPr, W + "pBdr")
            for side in ("top", "left", "bottom", "right"):
                bd = etree.SubElement(pBdr, W + side)
                bd.set(W + "val", "single")
                bd.set(W + "sz", "4")
                bd.set(W + "space", "4")
                bd.set(W + "color", "DDDDDD")
            # 缩进
            ind = etree.SubElement(pPr, W + "ind")
            ind.set(W + "left", "360")
            ind.set(W + "right", "360")
            # 间距
            sp = etree.SubElement(pPr, W + "spacing")
            sp.set(W + "before", "60")
            sp.set(W + "after", "60")
            sp.set(W + "line", "240")
            sp.set(W + "lineRule", "exact")
            # 字符级：等宽字体 + 9pt
            rPr = _ensure_rPr(s)
            _set_code_fonts(rPr)
            _set_code_size(rPr, 18)

        elif sid == "VerbatimChar":
            # 行内代码：等宽字体 + 9pt
            rPr = _ensure_rPr(s)
            _set_code_fonts(rPr)
            _set_code_size(rPr, 18)

    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


# --------------------------------------------------------------------------- #
# 后处理：主流程
# --------------------------------------------------------------------------- #

def postprocess(out_docx, template_docx, meta, headings=None):
    """在 pandoc 产出的 docx 上注入模板封面 + 目录、修正样式、回填封面。"""
    out_path = out_docx
    tmp_path = out_path + ".post.docx"

    with zipfile.ZipFile(out_path, "r") as out_z, \
            zipfile.ZipFile(template_docx, "r") as tmpl_z:
        # -- 解析两份 document.xml --
        out_doc = etree.fromstring(out_z.read("word/document.xml"))
        tmpl_doc = etree.fromstring(tmpl_z.read("word/document.xml"))
        out_body = out_doc.find(W + "body")
        tmpl_body = tmpl_doc.find(W + "body")

        # -- 分离模板的封面 + 目录（直至目录分节符）--
        tmpl_children = list(tmpl_body)
        # 定位 TOC 字段：包含 "TOC" 的 instrText
        toc_idx = None
        for i, c in enumerate(tmpl_children):
            if etree.QName(c).localname != "p":
                continue
            instr = "".join(t.text or "" for t in c.iter(W + "instrText"))
            if "TOC" in instr:
                toc_idx = i
                break
        final_sectpr = tmpl_body.find(W + "sectPr")

        if toc_idx is not None:
            # 目录结束的分节符 = TOC 之后第一个含 sectPr 的段落
            break_idx = len(tmpl_children) - 1
            for i in range(toc_idx + 1, len(tmpl_children)):
                c = tmpl_children[i]
                if etree.QName(c).localname == "p" and c.find(".//" + W + "sectPr") is not None:
                    break_idx = i
                    break
            cover_children = tmpl_children[: break_idx + 1]
        else:
            # 无 TOC：只保留封面（到第一个正文标题前），尽力而为
            cover_children = [c for c in tmpl_children if etree.QName(c).localname != "sectPr"]

        cover_children = [etree.fromstring(etree.tostring(c)) for c in cover_children]

        # -- 关系映射 --
        tmpl_rels = _load_rels(tmpl_z)
        out_rels = _load_rels(out_z)

        cover_container = etree.Element(W + "body")
        for c in cover_children:
            _remap_tree(c, tmpl_rels, out_rels)
            cover_container.append(c)
        _populate_cover(cover_container, meta)

        # -- pandoc 正文（去掉末尾 sectPr）--
        out_body_children = [
            c for c in list(out_body) if etree.QName(c).localname != "sectPr"
        ]

        # -- 模板正文分节属性（替换 pandoc 的，保证正文页眉/页边距正确）--
        body_sectpr = None
        if final_sectpr is not None:
            body_sectpr = etree.fromstring(etree.tostring(final_sectpr))
            _remap_tree(body_sectpr, tmpl_rels, out_rels)

        # -- 组装新 body --
        new_body = etree.Element(W + "body")
        for c in cover_children:
            new_body.append(c)
        for c in out_body_children:
            new_body.append(c)
        if body_sectpr is not None:
            new_body.append(body_sectpr)

        # -- 表格样式映射 Table -> 模板表格样式 --
        for tbl_style in new_body.iter(W + "tblStyle"):
            if tbl_style.get(W + "val") == "Table":
                tbl_style.set(W + "val", meta.get("table_style", "1c"))

        # -- 缩放超大图片到页面可容纳范围 --
        _scale_images(new_body)

        # -- 预填充 TOC 域缓存结果 --
        if headings:
            _fill_toc_result(new_body, headings)

        out_doc.replace(out_body, new_body)

        new_document = etree.tostring(out_doc, xml_declaration=True, encoding="UTF-8", standalone=True)

        # -- styles 与 settings --
        new_styles = _style_shim(out_z.read("word/styles.xml"))
        settings = etree.fromstring(out_z.read("word/settings.xml"))
        # 移除 updateFields，避免打开时弹"域引用其他文件"提示
        for uf in settings.findall(W + "updateFields"):
            settings.remove(uf)
        new_settings = etree.tostring(settings, xml_declaration=True, encoding="UTF-8", standalone=True)

        # -- 重写 zip --
        with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as dst:
            for item in out_z.infolist():
                data = out_z.read(item.filename)
                if item.filename == "word/document.xml":
                    data = new_document
                elif item.filename == "word/styles.xml":
                    data = new_styles
                elif item.filename == "word/settings.xml":
                    data = new_settings
                dst.writestr(item, data)

    shutil.move(tmp_path, out_path)
    return out_path


# --------------------------------------------------------------------------- #
# 便捷入口
# --------------------------------------------------------------------------- #

def convert(md_text, out_path, template_docx, meta=None, workdir=None, resource_dirs=None):
    """一站式转换。meta 可为 {'title','author','version','date','path'}。

    resource_dirs: 额外的资源搜索目录列表（如 md 原始所在目录，用于查找引用的图片）。
    """
    meta = dict(meta or {})
    workdir = workdir or tempfile.mkdtemp(prefix="md2docx_")

    title, md_body = preprocess_markdown(md_text)
    if not meta.get("title"):
        meta["title"] = title or os.path.splitext(os.path.basename(out_path))[0]

    # 提取标题用于 TOC 预填充（在 mermaid 替换前提取，标题不受影响）
    headings = _extract_headings(md_body)

    md_body, _ = replace_mermaid(md_body, workdir)

    md_path = os.path.join(workdir, "input.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md_body)

    # 资源路径：workdir（含渲染的 mermaid png）+ 额外目录（含 md 引用的图片）
    resource_paths = [workdir]
    if resource_dirs:
        for d in resource_dirs:
            if d and os.path.isdir(d) and d not in resource_paths:
                resource_paths.append(d)

    pandoc_out = os.path.join(workdir, "pandoc.docx")
    run_pandoc(md_path, template_docx, pandoc_out, resource_paths)
    postprocess(pandoc_out, template_docx, meta, headings=headings)

    shutil.move(pandoc_out, out_path)
    return out_path


if __name__ == "__main__":
    import argparse
    import sys

    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    DEFAULT_TEMPLATE = os.path.join(BASE_DIR, "templates", "company-template.docx")

    parser = argparse.ArgumentParser(
        description="Markdown -> Word 转换工具（遵循模板样式，自动生成封面+目录，渲染 mermaid）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例:\n"
               "  md2docx.bat 文档.md\n"
               "  md2docx.bat 文档.md -o 输出.docx --title 标题 --author 张三\n",
    )
    parser.add_argument("input", help="输入 Markdown 文件路径")
    parser.add_argument("-o", "--output", help="输出 docx 路径（默认同名 .docx）")
    parser.add_argument("-t", "--template", default=DEFAULT_TEMPLATE,
                        help="模板 docx 路径（默认: company-template.docx）")
    parser.add_argument("--title", default="", help="文档标题（默认取第一个一级标题）")
    parser.add_argument("--author", default="", help="作者")
    parser.add_argument("--version", default="", help="版本号")
    parser.add_argument("--date", default="", help="日期（默认今天）")
    parser.add_argument("--path", default="", help="访问路径")
    args = parser.parse_args()

    # 检查输入文件
    if not os.path.isfile(args.input):
        print("[错误] 找不到输入文件: %s" % args.input, file=sys.stderr)
        sys.exit(1)
    if not os.path.isfile(args.template):
        print("[错误] 找不到模板文件: %s" % args.template, file=sys.stderr)
        sys.exit(1)

    # 读取 Markdown
    with open(args.input, "r", encoding="utf-8") as f:
        md_text = f.read()

    # 输出路径
    if args.output:
        out_path = os.path.abspath(args.output)
    else:
        out_path = os.path.splitext(os.path.abspath(args.input))[0] + ".docx"

    # 确保输出目录存在
    out_dir = os.path.dirname(out_path)
    if out_dir and not os.path.isdir(out_dir):
        os.makedirs(out_dir, exist_ok=True)

    meta = {
        "title": args.title,
        "author": args.author,
        "version": args.version,
        "date": args.date,
        "path": args.path,
    }

    # 原始 md 所在目录作为资源目录（查找引用的图片）
    resource_dirs = [os.path.dirname(os.path.abspath(args.input))]

    print("正在转换: %s -> %s" % (args.input, out_path))
    try:
        convert(md_text, out_path, args.template, meta=meta, resource_dirs=resource_dirs)
    except ConversionError as e:
        print("[错误] %s" % e, file=sys.stderr)
        sys.exit(1)
    except Exception as e:  # noqa: BLE001
        print("[错误] 转换失败: %s" % e, file=sys.stderr)
        sys.exit(1)
    print("转换完成: %s" % out_path)
