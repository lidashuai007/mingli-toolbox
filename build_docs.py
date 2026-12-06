#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把桌面说明文档导出为离线自包含 HTML + PDF。

依赖：
- 网络（首次下载 mermaid / marked / MathJax 静态资源，之后幂等）
- Google Chrome（headless 打印 PDF）

用法：
    python -X utf8 build_docs.py
"""

import datetime
import json
import os
import subprocess
import sys
import urllib.request


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "docs", "assets")

DOCS_DIR = r"C:\Users\Administrator\Desktop\命理工具箱文档"
SOURCE_MD = os.path.join(DOCS_DIR, "命理工具箱-项目说明.md")
OUT_HTML = os.path.join(DOCS_DIR, "命理工具箱-项目说明.html")
OUT_PDF = os.path.join(DOCS_DIR, "命理工具箱-项目说明.pdf")

CHROME_PATHS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]

ASSETS = {
    "mermaid.min.js": "https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js",
    "marked.min.js": "https://cdn.jsdelivr.net/npm/marked@4.3.0/marked.min.js",
    "mathjax-tex-svg.js": "https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-svg.js",
}


def log(message):
    print("[build_docs]", message, flush=True)


def ensure_assets():
    """下载缺失的静态资源，已存在且非空则跳过（幂等）。"""
    os.makedirs(ASSETS_DIR, exist_ok=True)
    for name, url in ASSETS.items():
        path = os.path.join(ASSETS_DIR, name)
        if os.path.exists(path) and os.path.getsize(path) > 0:
            continue
        log(f"下载 {name} ...")
        req = urllib.request.Request(url, headers={"User-Agent": "build-docs/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
        if not data:
            raise RuntimeError(f"下载失败（空内容）：{url}")
        with open(path, "wb") as fh:
            fh.write(data)
        log(f"已保存 {name}（{len(data)} 字节）")


def read_text(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def inline_script(path):
    """读取 JS 文件并转义 </script>，避免提前终止 script 标签。"""
    content = read_text(path)
    return content.replace("</script", "<\\/script")


def find_chrome():
    for path in CHROME_PATHS:
        if os.path.exists(path):
            return path
    return None


def build_html():
    source = read_text(SOURCE_MD)
    mermaid_js = inline_script(os.path.join(ASSETS_DIR, "mermaid.min.js"))
    marked_js = inline_script(os.path.join(ASSETS_DIR, "marked.min.js"))
    mathjax_js = inline_script(os.path.join(ASSETS_DIR, "mathjax-tex-svg.js"))
    source_json = json.dumps(source, ensure_ascii=False)

    template = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>命理工具箱 · 项目说明</title>
<style>
:root {
    --paper: #faf5ea;
    --ink: #2f2a22;
    --cinnabar: #b03a2e;
    --gold: #c9a227;
    --muted: #8a7b63;
    --line: rgba(176,58,46,0.16);
}
* { box-sizing: border-box; }
body {
    margin: 0;
    background: linear-gradient(180deg, #faf5ea 0%, #f4ecdb 55%, #efe5d2 100%);
    color: var(--ink);
    font-family: "Noto Serif SC", "STSong", "SimSun", "Songti SC", serif;
    line-height: 1.75;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
}
.wrap { max-width: 880px; margin: 0 auto; padding: 32px 28px 72px; }
h1, h2, h3, h4 { color: #3a2f22; letter-spacing: 1px; }
h1 { font-size: 30px; border-bottom: 2px solid var(--gold); padding-bottom: 12px; }
h2 {
    font-size: 23px;
    margin-top: 36px;
    padding-left: 14px;
    border-left: 6px solid var(--cinnabar);
    border-bottom: 1px solid rgba(201,162,39,0.35);
    padding-bottom: 6px;
}
h3 { font-size: 18px; margin-top: 26px; color: #6b5d3f; }
h4 { font-size: 16px; color: #6b5d3f; }
a { color: var(--cinnabar); text-decoration: none; }
a:hover { text-decoration: underline; }
code {
    background: rgba(201,162,39,0.12);
    border-radius: 4px;
    padding: 1px 5px;
    font-family: Consolas, "Courier New", monospace;
    font-size: 0.9em;
}
pre {
    background: #fffdf7;
    border: 1px solid var(--line);
    border-radius: 10px;
    padding: 14px 16px;
    overflow-x: auto;
    page-break-inside: avoid;
}
pre code { background: none; padding: 0; }
blockquote {
    margin: 14px 0;
    padding: 8px 16px;
    border-left: 4px solid var(--gold);
    background: rgba(201,162,39,0.08);
    border-radius: 0 8px 8px 0;
    color: #6b5d3f;
}
table {
    border-collapse: collapse;
    width: 100%;
    margin: 14px 0;
    background: #fffdf7;
}
th, td {
    border: 1px solid var(--line);
    padding: 7px 11px;
    text-align: left;
    font-size: 14px;
}
th { background: rgba(201,162,39,0.12); color: #6b5d3f; }
img, svg { max-width: 100%; }
.mermaid { text-align: center; }
.mermaid svg { height: auto; }
hr { border: none; border-top: 1px dashed var(--line); margin: 26px 0; }
li { margin: 4px 0; }
@media print {
    body { background: #fff; }
    .wrap { max-width: none; padding: 0; }
    h2 { break-after: avoid; }
    pre, table, .mermaid { break-inside: avoid; }
}
</style>
</head>
<body>
<div class="wrap markdown-body" id="content"></div>

<script type="application/json" id="markdown-source">__SOURCE_JSON__</script>

<script>__MARKED_JS__</script>
<script>__MERMAID_JS__</script>
<script>
window.MathJax = {
    tex: { inlineMath: [["$", "$"], ["\\(", "\\)"]], displayMath: [["$$", "$$"], ["\\[", "\\]"]] },
    svg: { fontCache: "global" },
    startup: { typeset: false }
};
</script>
<script>__MATHJAX_JS__</script>

<script>
(async function () {
    var source = JSON.parse(document.getElementById("markdown-source").textContent);
    document.getElementById("content").innerHTML = marked.parse(source);
    mermaid.initialize({ startOnLoad: false, theme: "neutral", securityLevel: "loose" });
    try {
        await mermaid.run({ querySelector: ".language-mermaid" });
    } catch (err) {
        console.warn("mermaid render skipped:", err);
    }
    try {
        await MathJax.typesetPromise([document.getElementById("content")]);
    } catch (err) {
        console.warn("mathjax render skipped:", err);
    }
    document.title = "命理工具箱 · 项目说明 · 已渲染";
})();
</script>
</body>
</html>
"""
    html_text = (
        template
        .replace("__SOURCE_JSON__", source_json)
        .replace("__MARKED_JS__", marked_js)
        .replace("__MERMAID_JS__", mermaid_js)
        .replace("__MATHJAX_JS__", mathjax_js)
    )
    with open(OUT_HTML, "w", encoding="utf-8") as fh:
        fh.write(html_text)
    log(f"已生成 HTML：{OUT_HTML}（{len(html_text)} 字节）")


def export_pdf():
    chrome = find_chrome()
    if not chrome:
        log("未找到 Chrome/Edge，跳过 PDF 导出。")
        return False
    from pathlib import Path

    uri = Path(OUT_HTML).as_uri()
    cmd = [
        chrome,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--print-to-pdf-no-header",
        f"--print-to-pdf={OUT_PDF}",
        "--virtual-time-budget=15000",
        uri,
    ]
    log("正在用 Chrome 导出 PDF ...")
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        log(f"Chrome 退出码 {proc.returncode}：{proc.stderr[:500]}")
        return False
    if os.path.exists(OUT_PDF) and os.path.getsize(OUT_PDF) > 0:
        log(f"已生成 PDF：{OUT_PDF}（{os.path.getsize(OUT_PDF)} 字节）")
        return True
    log("PDF 未生成。")
    return False


def main():
    if not os.path.exists(SOURCE_MD):
        sys.exit(f"找不到源文档：{SOURCE_MD}")
    ensure_assets()
    build_html()
    export_pdf()
    log("完成。")


if __name__ == "__main__":
    main()
