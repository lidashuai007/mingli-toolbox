# -*- coding: utf-8 -*-
"""紫微大限/流年大白话分析（纯文本生成，不依赖 Streamlit）。"""

from data_kb import PALACE_MEANING, SIHUA


ZHI_ORDER = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]


def yearly_palace_branches(result):
    """推算出流年十二宫各自的地支（宫位列表索引 → 地支）。

    流年命宫地支即流年岁支；其余宫位按固定十二宫顺序逐位前进一位。
    """
    yearly = result.get("yearly") or {}
    palace_names = yearly.get("palaceNames") or []
    index = yearly.get("index")
    year_branch = yearly.get("earthlyBranch")
    if (
        not palace_names
        or not isinstance(index, int)
        or not (0 <= index < len(palace_names))
        or year_branch not in ZHI_ORDER
    ):
        return {}
    start = ZHI_ORDER.index(year_branch)
    branches = {}
    for offset, _name in enumerate(palace_names):
        list_idx = (index + offset) % len(palace_names)
        branches[list_idx] = ZHI_ORDER[(start + offset) % 12]
    return branches


def palace_major_stars(palace):
    return "、".join(
        star.get("name", "")
        for star in ((palace or {}).get("majorStars") or [])
        if star.get("name")
    )


def format_sihua(stars):
    """把紫微四化星列表转成「星化禄（含义）」的提示片段。"""
    order = ("禄", "权", "科", "忌")
    parts = []
    for index, star in enumerate((stars or [])[:4]):
        kind = order[index]
        parts.append(f"{star}化{kind}（{SIHUA.get(kind, '')}）")
    return "；".join(parts)


def decadal_plain(result, decadal):
    """某个大限的大白话：宫位主题 + 主星 + 四化吉凶。"""
    palace_name = decadal.get("palaceName", "")
    meaning = PALACE_MEANING.get(palace_name, "大限主题")
    palace = next(
        (p for p in result.get("palaces", []) if p.get("name") == palace_name),
        None,
    )
    majors = palace_major_stars(palace)
    sihua = format_sihua(decadal.get("mutagen"))
    text = f"{palace_name}主{meaning}。"
    if majors:
        text += f"本大限重点星：{majors}。"
    if sihua:
        text += "四化提示：" + sihua + "。"
    else:
        text += "此大限四化不明显，以宫位与主星庙旺为断。"
    return text


def yearly_plain(result, target_year, age):
    """流年盘的大白话：流年命宫主题 + 四化提示。"""
    yearly = result.get("yearly") or {}
    palace_names = yearly.get("palaceNames") or []
    index = yearly.get("index")
    palace_name = palace_names[index] if isinstance(index, int) and 0 <= index < len(palace_names) else ""
    meaning = PALACE_MEANING.get(palace_name, "当年主轴")
    text = (
        f"{target_year} 年（约 {age} 虚岁）流年命宫在「{palace_name or '—'}」，"
        f"主{meaning}。"
    )
    sihua = format_sihua(yearly.get("mutagen"))
    if sihua:
        text += "流年四化：" + sihua + "。"
    if any("化忌" in part for part in sihua.split("；")):
        text += "见化忌，当年宜稳、防执念与冲突。"
    return text
