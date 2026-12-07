#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""紫微斗数命盘 HTML/CSS 渲染（纯字符串生成，不依赖 Streamlit）。"""

from data_kb import GROUP_OF_ZHI, ZHI_CHONG
from ziwei_analysis import decadal_plain, yearly_palace_branches


ZBRANCH = {
    "巳": (0, 0), "午": (0, 1), "未": (0, 2), "申": (0, 3),
    "辰": (1, 0), "酉": (1, 3),
    "卯": (2, 0), "戌": (2, 3),
    "寅": (3, 0), "丑": (3, 1), "子": (3, 2), "亥": (3, 3),
}
ZCENTER = {(1, 1), (1, 2), (2, 1), (2, 2)}

ZIWEI_SHA = {"擎羊", "陀罗", "火星", "铃星", "地空", "地劫"}
ZIWEI_JI = {
    "左辅", "右弼", "文昌", "文曲", "天魁", "天钺", "禄存", "天马",
    "三台", "八座", "恩光", "天贵", "台辅", "封诰", "龙池", "凤阁",
    "天福", "天官", "天厨", "红鸾", "天喜", "天德", "月德", "龙德",
    "解神", "年解", "天寿", "天才",
}
MUTAGEN_COLOR = {"禄": "#2f9e6e", "权": "#d9822b", "科": "#3b82c4", "忌": "#d64545"}


def star_pill(name, mutagen=""):
    if name in ZIWEI_SHA:
        color = "#d64545"
    elif name in ZIWEI_JI:
        color = "#2f7d63"
    else:
        color = "#b8860b"
    mut = ""
    if mutagen:
        bg = MUTAGEN_COLOR.get(mutagen, "#555")
        mut = f'<span class="mutagen" style="background:{bg}">{mutagen}</span>'
    return f'<span class="star" style="color:{color}">{name}{mut}</span>'


def ziwei_cell_html(p, extra_cls="", show_decadal=True):
    name = p["name"]
    cls = "zw-cell" + (" " + extra_cls if extra_cls else "")
    badges = ""
    if p.get("isBodyPalace"):
        cls += " body"
        badges += '<span class="zw-badge" style="color:#2f7d63;border-color:#2f7d63">身宫</span>'
    if p.get("isOriginalPalace"):
        cls += " origin"
        badges += '<span class="zw-badge" style="color:#b8860b;border-color:#b8860b">命宫</span>'

    major = "".join(star_pill(s["name"], s.get("mutagen") or "") for s in p.get("majorStars", []))
    minor = " ".join(p.get("minorStars", [])) + (" · " + " ".join(p.get("adjectiveStars", [])) if p.get("adjectiveStars") else "")
    dec = p.get("decadal") or {}
    dec_str = f'{dec.get("range", [""])[0]}-{dec.get("range", [""])[-1]}' if (show_decadal and dec.get("range")) else ""
    return f"""
    <div class="{cls}">
        <div class="zw-head">
            <span class="zw-name">{name}{badges}</span>
            <span class="zw-gz">{p.get("heavenlyStem", "")}{p.get("earthlyBranch", "")}</span>
        </div>
        <div class="zw-stars">{major}</div>
        <div class="zw-minor">{minor}</div>
        <div class="zw-decadal">{dec_str}</div>
    </div>"""


def trine_opposite(branch):
    group = GROUP_OF_ZHI.get(branch, "")
    group_branches = [b for b, g in GROUP_OF_ZHI.items() if g == group]
    group_branches = list(dict.fromkeys(group_branches))
    opposite = ZHI_CHONG.get(branch, "")
    trines = [b for b in group_branches if b != branch]
    return opposite, trines


def decadal_branch_for_age(result, age):
    """返回覆盖指定虚岁的大限宫位地支；找不到返回 None。"""
    for p in result.get("palaces", []):
        rng = (p.get("decadal") or {}).get("range") or []
        if rng and rng[0] <= age <= rng[-1]:
            return p.get("earthlyBranch")
    return None


def decadal_list_rows(result):
    """把 iztro 输出的 decadalList 整理成 UI 可直接展示的摘要行。"""
    rows = []
    for d in result.get("decadalList") or []:
        age_range = d.get("ageRange") or ["", ""]
        year_range = d.get("yearRange") or ["", ""]
        mutagen = "、".join(d.get("mutagen") or []) or "无"
        rows.append(
            {
                "palaceName": d.get("palaceName", ""),
                "gz": f"{d.get('heavenlyStem', '')}{d.get('earthlyBranch', '')}",
                "age": f"{age_range[0]}–{age_range[-1]}",
                "year": f"{year_range[0]}–{year_range[-1]}",
                "mutagen": mutagen,
            }
        )
    return rows


def ziwei_html(result, selected_branch=None, show_decadal=True, decadal_branch=None,
               mutagen_highlight=False):
    palaces = {p["earthlyBranch"]: p for p in result.get("palaces", [])}
    highlight = set()
    if selected_branch:
        opposite, trines = trine_opposite(selected_branch)
        highlight = {selected_branch, opposite, *trines}
    mutagen_branches = set()
    if mutagen_highlight:
        mutagen_branches = {
            p["earthlyBranch"] for p in result.get("palaces", [])
            if any(s.get("mutagen") for s in p.get("majorStars", []))
        }
    cells = []
    for r in range(4):
        for c in range(4):
            key = (r, c)
            if key in ZCENTER:
                cells.append('<div class="zw-center"><div class="taiji">☯</div><div class="cap">紫微斗数</div></div>')
            else:
                p = palaces.get(next((k for k, v in ZBRANCH.items() if v == key), ""))
                if p:
                    branch = p["earthlyBranch"]
                    classes = []
                    if branch == selected_branch:
                        classes.append("selected")
                    elif branch in highlight:
                        classes.append("trine")
                    if branch == decadal_branch and branch not in highlight:
                        classes.append("decadal")
                    if mutagen_highlight and branch in mutagen_branches:
                        classes.append("mutagen-hit")
                    extra = " ".join(classes)
                    cells.append(ziwei_cell_html(p, extra, show_decadal))
                else:
                    cells.append('<div class="zw-cell"></div>')
    return f'<div class="ziwei-grid">{"".join(cells)}</div>'


def ziwei_trine_detail_html(result, selected_branch=None):
    """生成所选宫位的三方四正详情卡片（本宫 + 对宫 + 两个三合宫）。"""
    if not selected_branch:
        return ""
    palaces = {p["earthlyBranch"]: p for p in result.get("palaces", [])}
    sel = palaces.get(selected_branch)
    if not sel:
        return ""
    opposite, trines = trine_opposite(selected_branch)
    ordered = [
        ("本宫", sel),
        ("对宫", palaces.get(opposite)),
        ("三合", palaces.get(trines[0]) if trines else None),
        ("三合", palaces.get(trines[1]) if len(trines) > 1 else None),
    ]
    cards = []
    for label, p in ordered:
        if not p:
            cards.append(
                '<div class="trine-block"><div class="trine-label">' + label
                + '</div><div class="zw-cell">—</div></div>'
            )
        else:
            cards.append(
                '<div class="trine-block"><div class="trine-label">' + label
                + '</div>' + ziwei_cell_html(p, "", True) + '</div>'
            )
    return (
        '<h2>三方四正详情</h2>'
        '<p>所选宫位及其对宫、三合宫星曜组合，供合参。</p>'
        '<div class="trine-grid">' + "".join(cards) + '</div>'
    )


def ziwei_yearly_html(result):
    """生成流年盘摘要与十二宫流耀表。"""
    yearly = result.get("yearly")
    if not yearly:
        return ""
    palace_map = {p.get("name"): p for p in result.get("palaces", [])}
    sihua_order = ("禄", "权", "科", "忌")
    mutagen_text = "、".join(
        f"{star}化{sihua_order[i]}" for i, star in enumerate((yearly.get("mutagen") or [])[:4])
    ) or "无"
    rows = []
    stars = yearly.get("stars") or []
    for i, palace_name in enumerate(yearly.get("palaceNames") or []):
        p = palace_map.get(palace_name)
        branch = p.get("earthlyBranch", "") if p else ""
        star_text = "、".join(stars[i]) if i < len(stars) and stars[i] else "—"
        mark = "（流年命宫）" if i == yearly.get("index") else ""
        rows.append(f"<tr><td>{palace_name}{mark}</td><td>{branch}</td><td>{star_text}</td></tr>")
    return (
        "<h2>流年盘</h2>"
        f"<p>{yearly.get('heavenlyStem', '')}{yearly.get('earthlyBranch', '')}年 · 四化：{mutagen_text}</p>"
        '<table class="dec-table"><thead><tr><th>宫位</th><th>地支</th><th>流耀</th></tr></thead><tbody>'
        + "".join(rows)
        + "</tbody></table>"
    )


def ziwei_yearly_trine_html(result, selected_palace_name=None):
    """生成流年宫位三方四正表（流耀 + 本命星曜对照）。"""
    yearly = result.get("yearly") or {}
    palace_names = yearly.get("palaceNames") or []
    if not palace_names:
        return ""
    branches = yearly_palace_branches(result)
    stars = yearly.get("stars") or []
    index = yearly.get("index")
    if selected_palace_name in palace_names:
        sel_idx = palace_names.index(selected_palace_name)
    elif isinstance(index, int) and 0 <= index < len(palace_names):
        sel_idx = index
    else:
        return ""
    sel_branch = branches.get(sel_idx)
    if not sel_branch:
        return ""
    opposite, trines = trine_opposite(sel_branch)

    def _name_for(branch):
        for idx, br in branches.items():
            if br == branch:
                return palace_names[idx]
        return ""

    def _natal_palace(branch):
        for palace in result.get("palaces", []):
            if palace.get("earthlyBranch") == branch:
                return palace
        return None

    def _liunian_stars(idx):
        if 0 <= idx < len(stars) and stars[idx]:
            return "、".join(stars[idx])
        return "—"

    rows = []
    for branch in [sel_branch, opposite] + [b for b in trines if b]:
        name = _name_for(branch)
        idx = palace_names.index(name) if name in palace_names else -1
        natal = _natal_palace(branch)
        if natal:
            major = "".join(
                star_pill(s["name"], s.get("mutagen") or "")
                for s in natal.get("majorStars", [])
            )
            minor = " ".join(natal.get("minorStars", []))
            adjective = " ".join(natal.get("adjectiveStars", []))
            natal_text = f'<span class="star">{major}</span> <span class="zw-minor">{minor + (" · " + adjective if adjective else "")}</span>'
        else:
            natal_text = "—"
        rows.append(
            f"<tr><td>{name or branch}</td><td>{branch}</td>"
            f"<td>{_liunian_stars(idx)}</td><td>{natal_text}</td></tr>"
        )
    return (
        "<h2>流年三方四正</h2>"
        f"<p>所选流年宫位：{palace_names[sel_idx]}（{sel_branch}）</p>"
        '<table class="dec-table"><thead><tr>'
        "<th>宫位</th><th>流年地支</th><th>流耀</th><th>本命星曜</th>"
        "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table>"
    )


def ziwei_yearly_grid_html(result, selected_palace_name=None):
    """生成流年十二宫盘面网格（流耀 + 本命星曜对照）。"""
    yearly = result.get("yearly") or {}
    palace_names = yearly.get("palaceNames") or []
    if not palace_names:
        return ""
    branches = yearly_palace_branches(result)
    stars = yearly.get("stars") or []
    index = yearly.get("index")
    if selected_palace_name in palace_names:
        sel_idx = palace_names.index(selected_palace_name)
    elif isinstance(index, int) and 0 <= index < len(palace_names):
        sel_idx = index
    else:
        return ""
    sel_branch = branches.get(sel_idx)
    highlight = set()
    if sel_branch:
        opposite, trines = trine_opposite(sel_branch)
        highlight = {sel_branch, opposite, *[b for b in trines if b]}

    name_by_branch = {br: palace_names[idx] for idx, br in branches.items()}
    star_by_branch = {
        br: ("、".join(stars[idx]) if idx < len(stars) and stars[idx] else "—")
        for idx, br in branches.items()
    }
    natal_by_branch = {p["earthlyBranch"]: p for p in result.get("palaces", [])}

    cells = []
    for r in range(4):
        for c in range(4):
            key = (r, c)
            if key in ZCENTER:
                cells.append('<div class="zw-center"><div class="taiji">☯</div><div class="cap">流年盘</div></div>')
                continue
            branch = next((k for k, v in ZBRANCH.items() if v == key), "")
            name = name_by_branch.get(branch)
            if not name:
                cells.append('<div class="zw-cell"></div>')
                continue
            star_text = star_by_branch.get(branch, "—")
            natal = natal_by_branch.get(branch)
            natal_major = ""
            natal_minor = ""
            if natal:
                natal_major = "".join(
                    star_pill(s["name"], s.get("mutagen") or "")
                    for s in natal.get("majorStars", [])
                )
                natal_minor = " ".join(natal.get("minorStars", []))
                adjective = " ".join(natal.get("adjectiveStars", []))
                if adjective:
                    natal_minor += (" · " + adjective)
            classes = []
            if branch == sel_branch:
                classes.append("selected")
            elif branch in highlight:
                classes.append("trine")
            extra = " ".join(classes)
            mark = "（命）" if branch == sel_branch else ""
            cells.append(
                f'<div class="zw-cell {extra}"><div class="zw-head">'
                f'<span class="zw-name">{name}{mark}</span>'
                f'<span class="zw-gz">{branch}</span></div>'
                f'<div class="zw-minor">流耀 {star_text}</div>'
                f'<div class="zw-stars">{natal_major}</div>'
                f'<div class="zw-minor">{natal_minor}</div></div>'
            )
    return f'<div class="ziwei-grid">{"".join(cells)}</div>'


def ziwei_export_html(
    result,
    selected_branch=None,
    decadal_branch=None,
    mutagen_highlight=False,
    yearly_selected_name=None,
):
    """生成可独立打开/打印的紫微命盘 HTML，并保留当前宫位与大限高亮。"""
    decadal_rows = decadal_list_rows(result)
    if decadal_rows:
        decadal_entries = result.get("decadalList") or []
        decadal_html = (
            "<h2>大限流转</h2>"
            '<table class="dec-table"><thead><tr>'
            "<th>宫位</th><th>干支</th><th>年龄</th><th>年份</th><th>四化</th><th>大白话</th>"
            "</tr></thead><tbody>"
            + "".join(
                (
                    f"<tr><td>{r['palaceName']}</td><td>{r['gz']}</td>"
                    f"<td>{r['age']} 岁</td><td>{r['year']} 年</td><td>{r['mutagen']}</td>"
                    f"<td>{decadal_plain(result, decadal_entries[index])}</td></tr>"
                    if index < len(decadal_entries)
                    else f"<tr><td>{r['palaceName']}</td><td>{r['gz']}</td>"
                    f"<td>{r['age']} 岁</td><td>{r['year']} 年</td><td>{r['mutagen']}</td><td>—</td></tr>"
                )
                for index, r in enumerate(decadal_rows)
            )
            + "</tbody></table>"
        )
    else:
        decadal_html = ""
    trine_html = ziwei_trine_detail_html(result, selected_branch)
    yearly_html = ziwei_yearly_html(result)
    yearly_grid_html = ziwei_yearly_grid_html(result, yearly_selected_name)
    yearly_trine_html = ziwei_yearly_trine_html(result, yearly_selected_name)
    highlight_note = ""
    if selected_branch or decadal_branch or mutagen_highlight:
        labels = []
        if selected_branch:
            labels.append("所选宫位（金边/三方四正蓝边）")
        if decadal_branch:
            labels.append("当前大限（紫边）")
        if mutagen_highlight:
            labels.append("四化星（红边虚线）")
        highlight_note = "<p>导出时保留高亮：" + "、".join(labels) + "。</p>"
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>紫微斗数命盘</title>
<style>
body{{background:#faf5ea;color:#2f2a22;font-family:'Noto Serif SC','SimSun',serif;padding:24px}}
.ziwei-grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;max-width:860px}}
.zw-cell{{background:#fffdf7;border:1px solid rgba(176,58,46,0.16);border-radius:14px;padding:11px 12px;min-height:138px;position:relative}}
.zw-cell.mutagen-hit{{border-color:rgba(214,69,69,0.65);border-style:dashed;box-shadow:0 0 0 1px rgba(214,69,69,0.28),0 0 18px rgba(214,69,69,0.12)}}
.zw-cell.origin{{border-color:#b8860b}}.zw-cell.body{{border-color:#2f7d63}}
.trine-grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;max-width:860px;margin-top:12px}}
.trine-block{{display:flex;flex-direction:column}}
.trine-label{{font-size:12px;letter-spacing:2px;color:#8a7b63;margin:0 0 6px 2px}}
.zw-head{{display:flex;justify-content:space-between;margin-bottom:7px}}
.zw-name{{font-weight:700;letter-spacing:2px;color:#3a2f22}}.zw-gz{{color:#8a7b63;font-size:12px}}
.zw-badge{{font-size:10px;border:1px solid;border-radius:10px;padding:0 6px;margin-left:4px}}
.star{{display:inline-block;margin:1px 3px 1px 0;font-size:13px}}
.mutagen{{font-size:10px;margin-left:2px;padding:0 3px;border-radius:8px;color:#0b0e14}}
.zw-minor{{color:#7a7060;font-size:11px;margin-top:4px;line-height:1.5}}
.zw-decadal{{position:absolute;right:12px;bottom:9px;color:#b8860b;font-size:11px}}
.zw-center{{display:flex;flex-direction:column;align-items:center;justify-content:center;border:1px solid rgba(176,58,46,0.12);border-radius:14px;min-height:138px;color:#8a7b63;background:rgba(255,253,247,0.6)}}
.zw-center .taiji{{font-size:30px}}.zw-center .cap{{font-size:12px;letter-spacing:4px;margin-top:6px}}
h1{{color:#3a2f22;letter-spacing:2px}}p{{color:#7a7060}}
h2{{color:#3a2f22;letter-spacing:2px;margin-top:28px}}
.dec-table{{border-collapse:collapse;margin-top:12px;background:#fffdf7;border-radius:10px;overflow:hidden}}
.dec-table th,.dec-table td{{border:1px solid rgba(176,58,46,0.14);padding:8px 14px;text-align:left;font-size:13px}}
.dec-table th{{background:rgba(176,58,46,0.06);color:#8a3b2e}}
.dec-table td{{color:#4a4033}}
</style></head><body>
<h1>紫微斗数命盘</h1>
<p>{result.get('chineseDate','')} · 五行局 {result.get('fiveElementsClass','')} · 命主 {result.get('soul','')} · 身主 {result.get('body','')}</p>
{highlight_note}
{ziwei_html(result, selected_branch=selected_branch, show_decadal=True, decadal_branch=decadal_branch, mutagen_highlight=mutagen_highlight)}
{trine_html}
{yearly_html}
{yearly_grid_html}
{yearly_trine_html}
{decadal_html}
</body></html>"""
