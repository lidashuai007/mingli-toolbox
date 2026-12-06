# -*- coding: utf-8 -*-
"""八字流年详批导出（纯文本生成，不依赖 Streamlit）。"""

import csv
import io


LIUNIAN_COLUMNS = ["年份", "年龄", "干支", "十神", "五行", "喜忌", "白话提示"]


def liunian_rows_to_csv(rows):
    """把流年详批 dict 列表转成 CSV 文本。"""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=LIUNIAN_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: row.get(key, "") for key in LIUNIAN_COLUMNS})
    return buf.getvalue()


def liunian_rows_to_markdown(rows):
    """把流年详批 dict 列表转成 Markdown 表格文本。"""
    lines = ["# 八字流年详批导出", ""]
    lines.append("| " + " | ".join(LIUNIAN_COLUMNS) + " |")
    lines.append("| " + " | ".join("---" for _ in LIUNIAN_COLUMNS) + " |")
    for row in rows:
        lines.append(
            "| "
            + " | ".join(str(row.get(key, "")).replace("|", "\\|") for key in LIUNIAN_COLUMNS)
            + " |"
        )
    return "\n".join(lines)
