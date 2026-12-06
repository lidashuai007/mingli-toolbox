# -*- coding: utf-8 -*-
"""命例档案导出与导入解析（纯文本生成，不依赖 Streamlit）。"""

import csv
import datetime
import io
import json


CSV_COLUMNS = ["id", "created_at", "module", "name", "category", "note", "payload"]


def history_rows_to_csv(rows):
    """把历史记录 dict 列表转成 CSV 文本。"""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=CSV_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: row.get(key, "") for key in CSV_COLUMNS})
    return buf.getvalue()


def history_rows_to_markdown(rows):
    """把历史记录 dict 列表转成 Markdown 文本。"""
    lines = ["# 命例档案导出", ""]
    for row in rows:
        lines.append(
            f"## [{row.get('module', '')}] {row.get('name') or '未命名'}"
            f"（{row.get('created_at', '')}）"
        )
        lines.append("")
        lines.append(f"- 分类：{row.get('category') or '—'}")
        lines.append(f"- 备注：{row.get('note') or '—'}")
        payload = row.get("payload", "")
        if isinstance(payload, str):
            payload_text = payload
        else:
            import json

            payload_text = json.dumps(payload, ensure_ascii=False, indent=2)
        lines.append("")
        lines.append("```json")
        lines.append(payload_text)
        lines.append("```")
        lines.append("")
    return "\n".join(lines)


def history_row_to_markdown(row):
    """把单条历史记录 dict 转成 Markdown 文本。"""
    return history_rows_to_markdown([row])


def history_row_to_json(row):
    """把单条历史记录 dict 转成可读 JSON 文本。"""
    return json.dumps(row, ensure_ascii=False, indent=2)


def history_rows_to_json(rows):
    """把历史记录 dict 列表转成可导入的命例 JSON（含格式标识）。"""
    records = []
    for row in rows:
        payload = row.get("payload", "")
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except Exception:
                payload = {"raw": payload}
        tags = row.get("tags") or []
        if isinstance(tags, str):
            try:
                tags = json.loads(tags)
            except Exception:
                tags = []
        if not isinstance(tags, list):
            tags = []
        records.append(
            {
                "module": row.get("module", ""),
                "name": row.get("name") or "",
                "category": row.get("category") or "",
                "note": row.get("note") or "",
                "tags": [str(t) for t in tags if str(t).strip()],
                "payload": payload,
            }
        )
    return json.dumps(
        {
            "format": "mingli_profiles",
            "schema_version": 1,
            "exported_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "profiles": records,
        },
        ensure_ascii=False,
        indent=2,
    )


def parse_profiles_json(text):
    """解析命例 JSON 文本，返回 (profiles, error)。

    支持三种结构：
    1. {"format": "mingli_profiles", "profiles": [...]}
    2. 单条记录对象 {"module": ..., "payload": ...}
    3. 记录对象数组 [{...}, {...}]
    """
    try:
        data = json.loads(text)
    except Exception as exc:
        return [], f"JSON 解析失败：{exc}"

    if isinstance(data, dict):
        if isinstance(data.get("profiles"), list):
            items = data["profiles"]
        elif "payload" in data:
            items = [data]
        else:
            return [], "无法识别的 JSON 结构（需包含 profiles 数组或单条记录）"
    elif isinstance(data, list):
        items = data
    else:
        return [], "无法识别的 JSON 结构（需为对象或数组）"

    profiles = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            return [], f"第 {idx + 1} 条不是对象"
        if "payload" not in item:
            return [], f"第 {idx + 1} 条缺少 payload"
        profiles.append(
            {
                "module": item.get("module") or "导入",
                "name": item.get("name") or "",
                "category": item.get("category") or "",
                "note": item.get("note") or "",
                "tags": item.get("tags") or [],
                "payload": item["payload"],
            }
        )
    if not profiles:
        return [], "JSON 中没有可导入的命例记录"
    return profiles, None
