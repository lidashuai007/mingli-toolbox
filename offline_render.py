#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 mget_bookgua_details 返回的列表渲染成可读文本。"""


def format_details(result):
    guayao, ben, zhi, yao_results, explanation = result
    lines = []
    lines.append(f"六爻值：{guayao}")
    lines.append(f"本卦：{ben}    之卦：{zhi}")
    if explanation:
        lines.append("断卦：")
        for item in explanation:
            lines.append(f"  · {item}")
    lines.append("卦爻辞：")
    for key in sorted(yao_results):
        lines.append(f"  {key}: {yao_results[key]}")
    return "\n".join(lines)
