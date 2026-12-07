# -*- coding: utf-8 -*-
"""紫微大限/流年大白话分析（纯文本生成，不依赖 Streamlit）。"""

from data_kb import GROUP_OF_ZHI, PALACE_MEANING, SIHUA, ZHI_CHONG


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


def yearly_trine_summary_lines(result, selected_palace_name=None):
    """返回流年宫位三方四正的摘要行（流耀 + 本命支），供综合报告复用。"""
    yearly = result.get("yearly") or {}
    palace_names = yearly.get("palaceNames") or []
    if not palace_names:
        return []
    branches = yearly_palace_branches(result)
    stars = yearly.get("stars") or []
    index = yearly.get("index")
    if selected_palace_name in palace_names:
        sel_idx = palace_names.index(selected_palace_name)
    elif isinstance(index, int) and 0 <= index < len(palace_names):
        sel_idx = index
    else:
        return []
    sel_branch = branches.get(sel_idx)
    if not sel_branch:
        return []
    group = GROUP_OF_ZHI.get(sel_branch, "")
    trines = [b for b, g in GROUP_OF_ZHI.items() if g == group and b != sel_branch]
    opposite = ZHI_CHONG.get(sel_branch, "")

    def _name_for(branch):
        for idx, br in branches.items():
            if br == branch:
                return palace_names[idx]
        return ""

    def _star_for(name):
        if name in palace_names:
            i = palace_names.index(name)
            if i < len(stars) and stars[i]:
                return "、".join(stars[i])
        return "—"

    lines = [f"- 流年三方四正（{palace_names[sel_idx]}·{sel_branch}）："]
    for branch in [sel_branch, opposite] + [b for b in trines if b]:
        name = _name_for(branch)
        lines.append(f"  - {name or branch}（{branch}）：流耀 {_star_for(name)}")
    return lines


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
