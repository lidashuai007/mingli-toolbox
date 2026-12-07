#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""综合报告工具：把一次会话的计算结果拼成 Markdown 并导出到 exports/。

本模块只做纯文本组装与文件写入，不依赖 Streamlit，不参与任何排盘计算。
报告内容一律标注「（规则生成）」或「AI 生成内容」以区分来源。
"""

import base64
import io
import math
import os
import re
import subprocess
import tempfile
from datetime import datetime

from PIL import Image

import data_kb
from ziwei_render import decadal_list_rows
from version import ENGINE_VERSION, SCHEMA_VERSION


EXPORT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "exports")

RULE_TAG = "（规则生成）"
AI_DISCLAIMER = "> ⚠️ AI 生成内容，仅供参考，不作为决策依据。"

MODULE_SOURCE_KEYS = {
    "八字": ["十神", "五行", "天干", "地支", "纳音", "旺衰", "用神", "神煞", "格局", "大运"],
    "紫微": ["紫微星曜", "紫微宫位"],
    "生肖": ["生肖"],
    "姓名": ["姓名"],
}

REPORT_MODULES = (
    ("八字", "八字"),
    ("紫微", "紫微斗数"),
    ("生肖", "生肖"),
    ("姓名", "姓名"),
    ("周易", "周易占卜"),
    ("流派合参", "八字五派合参"),
    ("每日运势", "每日运势"),
    ("古书合参", "古书合参"),
)


def _brief_inputs_line(inputs):
    """把输入参数压缩成一行，供简洁版报告使用。"""
    if not inputs:
        return "（无）"
    return "；".join(f"{key}：{value}" for key, value in inputs)


def _ai_summary_lines(ai, limit=180):
    """从各模块 AI 消息中抽取最近一条助手回复，截断为一行摘要。"""
    lines = []
    for module, title in (
        ("八字", "八字"),
        ("紫微", "紫微"),
        ("姓名", "姓名"),
        ("古书合参", "古书合参"),
    ):
        messages = ai.get(module) or []
        latest = None
        for msg in reversed(messages):
            if msg.get("role") != "user":
                latest = msg
                break
        if not latest:
            continue
        content = " ".join((latest.get("content") or "").strip().split())
        if len(content) > limit:
            content = content[:limit] + "……"
        stamp = latest.get("time") or latest.get("timestamp") or ""
        prefix = f"[{stamp}] " if stamp else ""
        lines.append(f"- **{title}**：{prefix}{content}")
    return lines


def _brief_rule_lines(rules):
    """保留各模块顶层结论，去掉紫微大限等嵌套明细。"""
    lines = []
    for module, title in REPORT_MODULES:
        block = rules.get(module) or []
        kept = [line for line in block if not line.startswith("  ")]
        lines.append(f"### {title} {RULE_TAG}")
        lines.append("")
        lines.extend(kept or ["未计算"])
        lines.append("")
    return lines


def _citation_lines(modules):
    """按已计算模块生成引用来源清单。"""
    lines = []
    for module, title in (("八字", "八字"), ("紫微", "紫微"), ("生肖", "生肖"), ("姓名", "姓名")):
        if not modules.get(module):
            continue
        sources = []
        for key in MODULE_SOURCE_KEYS.get(module, []):
            source = data_kb.SOURCES.get(key, "")
            if source and source not in sources:
                sources.append(source)
        lines.append(f"- **{title}**：{'；'.join(sources) if sources else '—'}")
    return lines


def build_report_markdown(snapshot, brief=False):
    """把快照组装成 Markdown 报告文本。

    snapshot 结构：
      inputs:   [(标签, 值), ...]
      rules:    {模块名: [行文本, ...] 或 None}
      ai:       {模块名: [{role, content}, ...] 或 None}
      modules:  {模块名: bool}
      generated_at: str
      brief:    True 时生成简洁版（摘要 + 顶层规则 + AI 结论节选）
    """
    now = snapshot.get("generated_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    inputs = snapshot.get("inputs") or []
    rules = snapshot.get("rules") or {}
    ai = snapshot.get("ai") or {}
    modules = snapshot.get("modules") or {}

    if brief:
        lines = ["# 命理工具箱 · 综合报告（简洁版）", ""]
        lines.append(f"> 生成时间：{now}")
        lines.append(f"> 引擎版本：{ENGINE_VERSION} ｜ 数据结构版本：{SCHEMA_VERSION}")
        lines.append("")
        lines.append("## 输入参数")
        lines.append("")
        lines.append(_brief_inputs_line(inputs))
        lines.append("")
        lines.append("## 规则摘要")
        lines.append("")
        lines.extend(_brief_rule_lines(rules))
        ai_lines = _ai_summary_lines(ai)
        lines.append("## AI 结论节选")
        lines.append("")
        if ai_lines:
            lines.append(AI_DISCLAIMER)
            lines.append("")
            lines.extend(ai_lines)
        else:
            lines.append("未计算（本次会话尚未手动触发 AI 分析）。")
        lines.append("")
        lines.append("## 引用来源")
        lines.append("")
        citation_lines = _citation_lines(modules)
        lines.extend(citation_lines or ["（暂无已计算模块）"])
        lines.append("")
        lines.append("## 引用原文定位")
        lines.append("")
        cite_lines = snapshot.get("citations") or []
        if cite_lines:
            lines.extend(cite_lines)
        else:
            lines.append("（本次会话未检索到相关古籍原文。）")
        lines.append("")
        lines.append("## 元信息")
        lines.append("")
        lines.append(f"- 引擎版本：{ENGINE_VERSION} ｜ 数据结构版本：{SCHEMA_VERSION} ｜ 生成时间：{now}")
        status = "；".join(f"{m}：{'已计算' if ok else '未计算'}" for m, ok in modules.items())
        lines.append(f"- 模块状态：{status or '（无）'}")
        lines.append("")
        lines.append("> 本页为简洁版摘录；切换“完整版”可查看全部规则明细与 AI 对话原文。")
        lines.append("")
        return "\n".join(lines)

    lines = ["# 命理工具箱 · 综合报告", ""]
    lines.append(f"> 生成时间：{now}")
    lines.append(f"> 引擎版本：{ENGINE_VERSION} ｜ 数据结构版本：{SCHEMA_VERSION}")
    lines.append("")

    # 一、输入参数
    lines.append("## 一、输入参数")
    lines.append("")
    lines.append("| 项目 | 内容 |")
    lines.append("| --- | --- |")
    for key, value in inputs:
        lines.append(f"| {key} | {value} |")
    lines.append("")

    # 二、规则生成区
    lines.append("## 二、规则生成区")
    lines.append("")
    for module, title in REPORT_MODULES:
        lines.append(f"### {title} {RULE_TAG}")
        lines.append("")
        block = rules.get(module)
        if block:
            lines.extend(block)
        else:
            lines.append("未计算")
        lines.append("")

    # 三、AI 生成区
    lines.append("## 三、AI 生成区")
    lines.append("")
    has_ai = False
    for module, title in (
        ("八字", "八字"),
        ("紫微", "紫微"),
        ("姓名", "姓名"),
        ("古书合参", "古书合参"),
    ):
        messages = ai.get(module) or []
        if messages:
            has_ai = True
            lines.append(f"### {title}")
            lines.append("")
            lines.append(AI_DISCLAIMER)
            lines.append("")
            for msg in messages:
                role = "你" if msg.get("role") == "user" else "AI"
                stamp = msg.get("time") or msg.get("timestamp") or ""
                prefix = f"[{stamp}] " if stamp else ""
                lines.append(f"- **{role}**：{prefix}{msg.get('content', '')}")
            lines.append("")
    if not has_ai:
        lines.append("未计算（本次会话尚未手动触发 AI 分析）。")
        lines.append("")

    # 四、引用来源清单
    lines.append("## 四、引用来源清单")
    lines.append("")
    citation_lines = _citation_lines(modules)
    lines.extend(citation_lines or ["（暂无已计算模块）"])
    lines.append("")

    # 五、引用原文定位
    lines.append("## 五、引用原文定位")
    lines.append("")
    cite_lines = snapshot.get("citations") or []
    if cite_lines:
        lines.extend(cite_lines)
    else:
        lines.append("（本次会话未检索到相关古籍原文。）")
    lines.append("")

    # 六、元信息
    lines.append("## 六、元信息")
    lines.append("")
    lines.append(f"- 引擎版本：{ENGINE_VERSION}")
    lines.append(f"- 数据结构版本：{SCHEMA_VERSION}")
    lines.append(f"- 生成时间：{now}")
    for module, ok in modules.items():
        lines.append(f"- {module}：{'已计算' if ok else '未计算'}")
    lines.append("")

    return "\n".join(lines)


def ziwei_decadal_report_lines(ziwei_result):
    """把紫微 decadalList 转成综合报告用的大限流转行。"""
    rows = decadal_list_rows(ziwei_result or {})
    if not rows:
        return []
    lines = ["- 大限流转："]
    for row in rows:
        lines.append(
            f"  - {row['palaceName']}（{row['gz']}）{row['age']} 岁 · "
            f"{row['year']} 年 · 四化：{row['mutagen']}"
        )
    return lines


def copy_button_html(text, label="📋 一键复制原始 Markdown", button_id="copy-report-btn"):
    """生成一个可点击复制文本到剪贴板的 HTML 组件片段。"""
    payload = base64.b64encode((text or "").encode("utf-8")).decode("ascii")
    return f"""
<button id="{button_id}" style="background:#b03a2e;color:#fffdf7;border:none;border-radius:8px;padding:7px 14px;font-size:13px;cursor:pointer;">
  {label}
</button>
<script>
(function(){{
  const payload = "{payload}";
  const bytes = Uint8Array.from(atob(payload), c => c.charCodeAt(0));
  const text = new TextDecoder('utf-8').decode(bytes);
  const btn = document.getElementById('{button_id}');
  btn.addEventListener('click', async () => {{
    try {{
      await navigator.clipboard.writeText(text);
    }} catch (err) {{
      const ta = document.createElement('textarea');
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
    }}
    btn.textContent = '✅ 已复制';
    setTimeout(() => {{ btn.textContent = '{label}'; }}, 2000);
  }});
}})();
</script>
"""


def _safe_name(name):
    safe_name = (name or "").strip()
    if safe_name:
        safe_name = "".join(ch for ch in safe_name if ch not in '\\/:*?"<>|')
    return safe_name


def _safe_stamp(stamp):
    return "".join(ch for ch in (stamp or "") if ch.isalnum() or ch in "_-")


def report_filename(name="", generated_at="", variant=""):
    """生成报告文件名（含姓名或时间戳）。"""
    stamp = _safe_stamp(generated_at) or datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_name = _safe_name(name)
    safe_variant = _safe_name(variant)
    parts = [p for p in ("综合报告", safe_variant, safe_name, stamp) if p]
    filename = "_".join(parts) + ".md"
    return filename


def export_report_markdown(markdown, name="", generated_at="", variant=""):
    """把 Markdown 写入 exports/，返回写入后的文件绝对路径。"""
    os.makedirs(EXPORT_DIR, exist_ok=True)
    filename = report_filename(name, generated_at, variant)
    path = os.path.join(EXPORT_DIR, filename)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(markdown)
    return path


def report_html_filename(name="", generated_at="", variant=""):
    """生成与 Markdown 同名的 .html 文件名，方便同一次会话导出的文件成对。"""
    return report_filename(name, generated_at, variant).replace(".md", ".html")


def export_report_html(html, name="", generated_at="", variant=""):
    """把自包含 HTML 写入 exports/，返回写入后的文件绝对路径。"""
    os.makedirs(EXPORT_DIR, exist_ok=True)
    filename = report_html_filename(name, generated_at, variant)
    path = os.path.join(EXPORT_DIR, filename)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html)
    return path


def _html_escape(text):
    return (
        str(text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def _inline_md(text):
    text = _html_escape(text or "")
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text, flags=re.S)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    return text


def _rule_list_items(lines):
    items = []
    for line in lines or []:
        text = (line or "").strip()
        if not text:
            continue
        if text.startswith("- "):
            text = text[2:]
        items.append(f"<li>{_inline_md(text)}</li>")
    return "".join(items)


def _ai_message_html(messages):
    parts = []
    for msg in messages or []:
        role = msg.get("role")
        who = "你" if role == "user" else "AI"
        stamp = msg.get("time") or msg.get("timestamp") or ""
        stamp_html = f'<div class="ai-stamp">{_html_escape(stamp)}</div>' if stamp else ""
        cls = "user" if role == "user" else "assistant"
        parts.append(
            f'<div class="ai-msg {cls}">'
            f'<div class="ai-who">{who}</div>'
            f'<div class="ai-body">{_inline_md(msg.get("content", ""))}</div>'
            f'{stamp_html}'
            f'</div>'
        )
    return "".join(parts)


def build_report_html(snapshot, brief=False):
    """把报告快照渲染成自包含 HTML，供无头浏览器转 PDF/PNG。"""
    now = snapshot.get("generated_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    inputs = snapshot.get("inputs") or []
    rules = snapshot.get("rules") or {}
    ai = snapshot.get("ai") or {}
    modules = snapshot.get("modules") or {}
    variant = "简洁版" if brief else "完整版"

    input_html = ""
    if brief:
        input_html = f'<p class="brief-input">{_html_escape(_brief_inputs_line(inputs))}</p>'
    else:
        rows = "".join(
            f"<tr><th>{_html_escape(k)}</th><td>{_html_escape(str(v))}</td></tr>"
            for k, v in inputs
        )
        input_html = f'<table class="inputs"><tbody>{rows}</tbody></table>'

    rule_html = ""
    for module, title in REPORT_MODULES:
        block = rules.get(module) or []
        if brief:
            block = [ln for ln in block if not (ln or "").startswith("  ")]
        items = _rule_list_items(block)
        if not items:
            items = '<p class="muted">未计算</p>'
        else:
            items = f"<ul>{items}</ul>"
        rule_html += (
            f'<section class="card"><h3>{_html_escape(title)}'
            f'<span class="tag">{RULE_TAG}</span></h3>{items}</section>'
        )

    ai_html = ""
    has_ai = False
    for module, title in (
        ("八字", "八字"),
        ("紫微", "紫微"),
        ("姓名", "姓名"),
        ("古书合参", "古书合参"),
    ):
        messages = ai.get(module) or []
        if not messages:
            continue
        has_ai = True
        ai_note = AI_DISCLAIMER.lstrip("> ").strip()
        ai_html += (
            f'<section class="card ai-card"><h3>{_html_escape(title)}</h3>'
            f'<p class="disclaimer">{_html_escape(ai_note)}</p>'
            f'{_ai_message_html(messages)}'
            f'</section>'
        )
    if not has_ai:
        ai_html = '<section class="card"><h3>AI 生成区</h3><p class="muted">未计算（本次会话尚未手动触发 AI 分析）。</p></section>'

    citation_items = _rule_list_items(_citation_lines(modules)) or '<li>（暂无已计算模块）</li>'
    citation_html = f'<section class="card"><h3>引用来源清单</h3><ul>{citation_items}</ul></section>'

    cite_lines = snapshot.get("citations") or []
    if cite_lines:
        cite_parts = []
        for line in cite_lines:
            text = (line or "").strip()
            if text.startswith("- "):
                text = text[2:]
            if text.startswith("【"):
                cite_parts.append(f'<div class="cite-module">{_html_escape(text)}</div>')
            else:
                cite_parts.append(f'<div class="cite-line">{_inline_md(text)}</div>')
        cite_content = "".join(cite_parts)
    else:
        cite_content = '<p class="muted">本次会话未检索到相关古籍原文。</p>'
    citations_html = f'<section class="card"><h3>引用原文定位</h3>{cite_content}</section>'

    module_status = "".join(
        f'<span class="pill {'on' if ok else 'off'}">{_html_escape(m)}：{"已计算" if ok else "未计算"}</span>'
        for m, ok in modules.items()
    )
    meta_html = (
        f'<section class="card"><h3>元信息</h3>'
        f'<p>引擎版本：{ENGINE_VERSION}　·　数据结构版本：{SCHEMA_VERSION}　·　生成时间：{_html_escape(now)}</p>'
        f'<div class="pills">{module_status}</div>'
        f'</section>'
    )

    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_html_escape('命理工具箱 · 综合报告')}</title>
<style>
  :root {{
    --paper: #faf5ea;
    --ink: #2f2a22;
    --cinnabar: #b03a2e;
    --gold: #c9a227;
    --line: rgba(176,58,46,.16);
    --muted: #8a7b63;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    background: #f4ecdb;
    color: var(--ink);
    font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "SimSun", serif;
    line-height: 1.75;
  }}
  .page {{
    max-width: 880px;
    margin: 24px auto;
    padding: 32px 30px 24px;
    background:
      radial-gradient(900px 320px at 12% -4%, rgba(184,134,11,.10), transparent 55%),
      radial-gradient(760px 300px at 100% 0%, rgba(176,58,46,.06), transparent 55%),
      var(--paper);
    border: 1px solid var(--line);
    border-radius: 18px;
    box-shadow: 0 18px 48px rgba(120,90,40,.12);
  }}
  header {{ text-align: center; border-bottom: 1px solid var(--line); padding-bottom: 18px; margin-bottom: 20px; }}
  .seal {{
    display: inline-flex; align-items: center; justify-content: center;
    width: 46px; height: 46px; margin-bottom: 8px;
    writing-mode: vertical-rl; text-orientation: upright;
    background: var(--cinnabar); color: #fff8ef; border-radius: 10px;
    font-size: 18px; letter-spacing: 4px; font-family: "SimSun", serif;
  }}
  h1 {{ font-size: 26px; letter-spacing: 4px; margin: 0; color: #3a2f22; }}
  .sub {{ color: var(--muted); font-size: 12px; letter-spacing: 1px; margin-top: 6px; }}
  h3 {{ margin: 0 0 10px; font-size: 17px; letter-spacing: 2px; color: var(--cinnabar); }}
  .card {{ background: #fffdf7; border: 1px solid var(--line); border-radius: 14px; padding: 16px 18px; margin: 14px 0; }}
  .tag {{ display: inline-block; margin-left: 8px; font-size: 11px; color: #fff; background: linear-gradient(135deg,#b03a2e,#c9a227); border-radius: 20px; padding: 1px 8px; vertical-align: middle; }}
  ul {{ margin: 0; padding-left: 20px; }}
  li {{ margin: 4px 0; }}
  .muted {{ color: var(--muted); }}
  table.inputs {{ width: 100%; border-collapse: collapse; }}
  table.inputs th, table.inputs td {{ border: 1px solid var(--line); padding: 7px 10px; text-align: left; font-size: 13px; }}
  table.inputs th {{ background: rgba(176,58,46,.06); width: 140px; color: #6b5d3f; font-weight: 600; }}
  .brief-input {{ color: #6b5d3f; }}
  .disclaimer {{ color: #a04a1f; font-size: 12px; background: rgba(201,162,39,.10); border-left: 3px solid var(--gold); border-radius: 6px; padding: 6px 10px; }}
  .ai-msg {{ margin: 10px 0; padding: 10px 12px; border-radius: 10px; }}
  .ai-msg.user {{ background: #f4ecdb; }}
  .ai-msg.assistant {{ background: #faf6ee; border-left: 3px solid var(--cinnabar); }}
  .ai-who {{ font-size: 12px; font-weight: 700; color: var(--cinnabar); margin-bottom: 4px; }}
  .ai-body {{ white-space: pre-wrap; font-size: 14px; }}
  .ai-stamp {{ color: var(--muted); font-size: 11px; margin-top: 6px; }}
  .cite-module {{ margin: 10px 0 4px; color: var(--cinnabar); font-weight: 700; }}
  .cite-line {{ margin: 3px 0 3px 12px; font-size: 13px; color: #4a3f2e; }}
  .pills {{ display: flex; flex-wrap: wrap; gap: 8px; }}
  .pill {{ font-size: 12px; border-radius: 20px; padding: 2px 10px; }}
  .pill.on {{ background: rgba(47,125,99,.12); color: #2f7d63; }}
  .pill.off {{ background: rgba(138,123,99,.12); color: #8a7b63; }}
  footer {{ margin-top: 22px; text-align: center; color: #5f5748; font-size: 12px; letter-spacing: 1px; }}
  .cover-page {{ display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; min-height: 72vh; }}
  .cover-page .seal {{ width: 64px; height: 64px; font-size: 26px; margin-bottom: 18px; }}
  .cover-title {{ font-size: 32px; letter-spacing: 6px; color: #3a2f22; margin: 0 0 10px; }}
  .cover-meta {{ color: #8a7b63; font-size: 13px; letter-spacing: 1px; line-height: 2.1; }}
  .cover-disclaimer {{ margin-top: 24px; color: #a04a1f; font-size: 12px; border-top: 1px dashed rgba(201,162,39,.35); padding-top: 14px; max-width: 560px; }}
  .print-footer {{ display: none; }}
  @page {{ size: A4; margin: 12mm; }}
  @media print {{
    body {{ background: #fff; }}
    .page {{ margin: 0 0 10mm; box-shadow: none; border: none; }}
    .card {{ break-inside: avoid; }}
    .cover-page {{ page-break-after: always; }}
    .print-footer {{ display: block; position: fixed; bottom: 0; left: 0; right: 0; text-align: center; color: #8a7b63; font-size: 10px; letter-spacing: 1px; padding: 6px 0; background: #fff; }}
  }}
</style>
</head>
<body>
<div class="page cover-page">
  <div class="seal">命理</div>
  <div class="cover-title">☯ 命理工具箱 · 综合报告</div>
  <div class="cover-meta">
    {_html_escape(variant)}<br/>
    引擎版本 {ENGINE_VERSION}　·　数据结构版本 {SCHEMA_VERSION}<br/>
    生成时间 {_html_escape(now)}
  </div>
  <div class="cover-disclaimer">本报告由本地规则生成，AI 生成内容已单独标注；仅供传统文化研究与娱乐参考，不构成任何决策建议。</div>
</div>
<div class="page">
  <header>
    <div class="seal">命理</div>
    <h1>☯ 命理工具箱 · 综合报告</h1>
    <div class="sub">{_html_escape(variant)}　·　生成时间 {_html_escape(now)}　·　引擎 v{ENGINE_VERSION}</div>
  </header>
  <section class="card"><h3>输入参数</h3>{input_html}</section>
  {rule_html}
  {ai_html}
  {citation_html}
  {citations_html}
  {meta_html}
  <footer>本工具仅供传统文化研究与娱乐参考，不构成任何决策建议。</footer>
</div>
<div class="print-footer">命理工具箱 · 引擎 v{ENGINE_VERSION} · 数据结构 v{SCHEMA_VERSION} · 仅供传统文化参考，不构成决策建议</div>
</body>
</html>"""
    return html


def _find_headless_chrome():
    candidates = []
    env_path = os.environ.get("CHROME_PATH") or os.environ.get("EDGE_PATH")
    if env_path:
        candidates.append(env_path)
    candidates.extend([
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/usr/bin/google-chrome",
        "/usr/bin/chromium-browser",
        "/usr/bin/chromium",
    ])
    for path in candidates:
        if path and os.path.exists(path):
            return path
    return None


def _estimate_png_height(text):
    text = re.sub(r"<style.*?</style>", "", text or "", flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    lines = 0
    lines = max(1, math.ceil(len(text) / 46))
    height = int(lines * 26 + 520)
    return max(1400, min(height, 16000))


def _crop_png_bottom(png_bytes, pad=48):
    """去掉长图底部多余空白（Chrome 固定窗口高度截图会留下大片背景）。"""
    img = Image.open(io.BytesIO(png_bytes))
    rgb = img.convert("RGB")
    width, height = rgb.size
    px = rgb.load()
    bg = (244, 236, 219)
    bottom = height - 1
    while bottom > 0:
        has_content = False
        for x in range(0, width, 8):
            r, g, b = px[x, bottom]
            if abs(r - bg[0]) > 12 or abs(g - bg[1]) > 12 or abs(b - bg[2]) > 12:
                has_content = True
                break
        if has_content:
            break
        bottom -= 1
    crop_h = min(height, bottom + pad)
    cropped = img.crop((0, 0, width, crop_h))
    buf = io.BytesIO()
    cropped.save(buf, format="PNG")
    return buf.getvalue()


def _render_html_via_chrome(html, kind):
    """把自包含 HTML 转成 PDF 或 PNG，返回二进制内容。"""
    chrome = _find_headless_chrome()
    if not chrome:
        raise RuntimeError("未找到本机 Chrome/Edge，无法生成 PDF/图片。请安装 Chrome 或 Edge。")
    with tempfile.TemporaryDirectory() as tmp:
        html_path = os.path.join(tmp, "report.html")
        with open(html_path, "w", encoding="utf-8") as fh:
            fh.write(html)
        url = "file:///" + html_path.replace("\\", "/")
        profile = os.path.join(tmp, "profile")
        if kind == "pdf":
            out_path = os.path.join(tmp, "report.pdf")
            cmd = [
                chrome, "--headless=new", "--disable-gpu", "--no-sandbox",
                f"--user-data-dir={profile}", "--no-pdf-header-footer",
                f"--print-to-pdf={out_path}", url,
            ]
        else:
            out_path = os.path.join(tmp, "report.png")
            height = max(9000, _estimate_png_height(html))
            cmd = [
                chrome, "--headless=new", "--disable-gpu", "--no-sandbox",
                f"--user-data-dir={profile}", "--hide-scrollbars",
                f"--window-size=1200,{height}", f"--screenshot={out_path}", url,
            ]
        try:
            proc = subprocess.run(
                cmd, timeout=120, capture_output=True, text=True,
                encoding="utf-8", errors="replace",
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("PDF/图片生成超时，请稍后重试。") from exc
        if proc.returncode != 0 or not os.path.exists(out_path):
            detail = (proc.stderr or "")[-400:]
            raise RuntimeError(f"浏览器渲染失败：{detail}")
        with open(out_path, "rb") as fh:
            data = fh.read()
        if kind == "png":
            return _crop_png_bottom(data)
        return data


def render_report_pdf(html):
    return _render_html_via_chrome(html, "pdf")


def render_report_png(html):
    return _render_html_via_chrome(html, "png")
