#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""综合报告工具：把一次会话的计算结果拼成 Markdown 并导出到 exports/。

本模块只做纯文本组装与文件写入，不依赖 Streamlit，不参与任何排盘计算。
报告内容一律标注「（规则生成）」或「AI 生成内容」以区分来源。
"""

import base64
import os
from datetime import datetime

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
    for module, title in (("八字", "八字"), ("紫微", "紫微斗数"), ("生肖", "生肖"), ("姓名", "姓名")):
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
    for module, title in (("八字", "八字"), ("紫微", "紫微斗数"), ("生肖", "生肖"), ("姓名", "姓名")):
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

    # 五、元信息
    lines.append("## 五、元信息")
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
