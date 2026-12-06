# -*- coding: utf-8 -*-
"""姓名命理规则（纯函数，不依赖 Streamlit）。"""

from data_kb import (
    COMPOUND_SURNAMES,
    KANGXI_STROKES,
    KANGXI_STROKES_EXT,
    NAME_CHAR_WUXING,
    NAME_CHAR_WUXING_SHUNSHI,
    NAME_RULES,
    NAME_S2T,
    RADICAL_WUXING,
    SHUNSHI_RADICALS,
)
from name_phonetic import phonetic_note, phonetic_rank


WX_ORDER = ["木", "火", "土", "金", "水"]
RELATION_KEYS = ["补益喜用", "中和/未定", "冲忌需注意"]

# 用于“补喜用”建议的常见名字用字白名单；避免把大量姓氏用字也当成改名候选。
GIVEN_NAME_CHARS = {
    "文", "明", "华", "丽", "伟", "强", "静", "敏", "秀", "英",
    "军", "勇", "涛", "波", "海", "洋", "宇", "轩", "子", "涵",
    "雨", "泽", "诺", "佳", "欣", "诗", "思", "睿", "俊", "杰",
    "浩", "然", "天", "赐", "婉", "婷", "雅", "琳", "玉", "珍",
    "宝", "凤", "财", "福", "禄", "寿", "康", "宁", "安", "平",
    "顺", "和", "兴", "旺", "建", "国", "志", "磊", "斌", "嘉",
    "怡", "悦", "阳", "光", "亮", "春", "夏", "秋", "冬", "红",
    "青", "蓝", "紫", "黑", "白",
}


WUGE_LUCK = {
    1: "吉", 2: "凶", 3: "吉", 4: "凶", 5: "吉", 6: "吉", 7: "吉", 8: "吉",
    9: "凶", 10: "凶", 11: "吉", 12: "凶", 13: "吉", 14: "凶", 15: "吉",
    16: "吉", 17: "吉", 18: "吉", 19: "凶", 20: "凶", 21: "吉", 22: "凶",
    23: "吉", 24: "吉", 25: "吉", 26: "凶", 27: "凶", 28: "凶", 29: "吉",
    30: "凶", 31: "吉", 32: "吉", 33: "吉", 34: "凶", 35: "吉", 36: "凶",
    37: "吉", 38: "半吉", 39: "吉", 40: "半吉", 41: "吉", 42: "半吉",
    43: "半吉", 44: "凶", 45: "吉", 46: "凶", 47: "吉", 48: "吉",
    49: "半吉", 50: "半吉", 51: "半吉", 52: "吉", 53: "半吉", 54: "凶",
    55: "半吉", 56: "凶", 57: "吉", 58: "半吉", 59: "凶", 60: "凶",
    61: "吉", 62: "凶", 63: "吉", 64: "凶", 65: "吉", 66: "凶",
    67: "吉", 68: "吉", 69: "凶", 70: "凶", 71: "半吉", 72: "半吉",
    73: "半吉", 74: "凶", 75: "半吉", 76: "半吉", 77: "半吉", 78: "半吉",
    79: "半吉", 80: "半吉", 81: "吉",
}

LUCK_STYLE = {
    "吉": ("#2f7d63", "吉"),
    "半吉": ("#b8860b", "半吉"),
    "凶": ("#b03a2e", "凶"),
}

WUGE_LUCK_MEANING = {
    "吉": "根基稳固，助力顺遂，宜积极进取。",
    "半吉": "吉凶互见，需结合具体格局与流年判断。",
    "凶": "阻力较多，宜谨慎、化解或调整用字。",
}


def wuge_luck(number):
    """返回五格数理的吉凶与颜色；超出 1–81 或未收录时返回 None。"""
    status = WUGE_LUCK.get(number)
    if not status:
        return None
    color, label = LUCK_STYLE[status]
    return {
        "status": status,
        "color": color,
        "label": label,
        "desc": WUGE_LUCK_MEANING[status],
    }


def char_wuxing(ch, stroke_system="简体", wuxing_school="手工校订"):
    """返回 (五行, 笔画)。先查五行字表，再用偏旁推断。"""
    table = _wuxing_table(wuxing_school)
    hit = table.get(ch)
    wx = None
    stroke = None
    if hit:
        wx, stroke = hit
    else:
        for candidate, radicals in RADICAL_WUXING.items():
            if any(rad in ch for rad in radicals):
                wx = candidate
                break
    if stroke_system == "康熙":
        stroke = KANGXI_STROKES.get(ch, stroke)
        if stroke is None and ch in NAME_S2T:
            stroke = KANGXI_STROKES_EXT.get(NAME_S2T[ch])
    return (wx, stroke)


def detect_surname(chars):
    """识别复姓；返回 (姓氏字数, 姓氏字符串)。"""
    if len(chars) >= 2 and "".join(chars[:2]) in COMPOUND_SURNAMES:
        return 2, "".join(chars[:2])
    if chars:
        return 1, chars[0]
    return 1, ""


def compute_wuge(chars, strokes, surname_len):
    """按笔画计算三才五格；单姓 4 字及以上不强行推算。"""
    if any(s is None for s in strokes) or len(chars) < 2:
        return None
    s = strokes
    if surname_len == 2:
        if len(chars) == 3:
            return {
                "天格": s[0] + s[1],
                "人格": s[1] + s[2],
                "地格": s[2] + 1,
                "外格": 2,
                "总格": s[0] + s[1] + s[2],
            }
        if len(chars) == 4:
            return {
                "天格": s[0] + s[1],
                "人格": s[1] + s[2],
                "地格": s[2] + s[3],
                "外格": s[3] + 1,
                "总格": sum(s),
            }
        return None
    if len(chars) == 2:
        return {
            "天格": s[0] + 1,
            "人格": s[0] + s[1],
            "地格": s[1] + 1,
            "外格": 2,
            "总格": s[0] + s[1],
        }
    if len(chars) == 3:
        return {
            "天格": s[0] + 1,
            "人格": s[0] + s[1],
            "地格": s[1] + s[2],
            "外格": s[2] + 1,
            "总格": s[0] + s[1] + s[2],
        }
    return None


def _wuxing_table(wuxing_school):
    return NAME_CHAR_WUXING_SHUNSHI if wuxing_school == "顺时字典" else NAME_CHAR_WUXING


def analyze_name(name, xishen, stroke_system="简体", wuxing_school="手工校订"):
    """分析姓名用字五行与喜用神/忌神的匹配关系，并处理复姓与字数边界。"""
    chars = [ch for ch in (name or "").strip() if ch.strip()]
    surname_len, surname = detect_surname(chars)
    given = "".join(chars[surname_len:]) if len(chars) > surname_len else ""
    warnings = []
    if len(chars) == 0:
        warnings.append("姓名为空，无法分析。")
    elif len(chars) == 1:
        warnings.append("仅输入了单字（通常为姓），缺少名字，三才五格不适用。")
    elif surname_len == 2 and len(chars) == 2:
        warnings.append("已识别为复姓，但后面没有名字，三才五格不适用。")
    elif surname_len == 1 and len(chars) >= 4:
        warnings.append("单姓名字达到 4 字及以上，暂不按三才五格推算，避免静默截断。")
    elif surname_len == 2 and len(chars) >= 5:
        warnings.append("复姓名字达到 5 字及以上，暂不按三才五格推算，避免静默截断。")

    rows = []
    strokes = []
    favorite = xishen["favorite"]
    avoid = xishen["avoid"]
    for ch in chars:
        wx, stroke = char_wuxing(ch, stroke_system, wuxing_school)
        radical = SHUNSHI_RADICALS.get(ch, "")
        strokes.append(stroke)
        if wx in favorite:
            relation = "补益喜用"
        elif wx in avoid:
            relation = "冲忌需注意"
        else:
            relation = "中和/未定"
        rows.append({
            "字": ch,
            "部首": radical or "—",
            "五行": wx or "未定",
            "笔画": str(stroke) if stroke is not None else "—",
            "关系": relation,
            "说明": NAME_RULES.get(relation, ""),
        })
    wuge = compute_wuge(chars, strokes, surname_len)
    score = sum(1 for r in rows if r["关系"] == "补益喜用") - sum(1 for r in rows if r["关系"] == "冲忌需注意")
    if score > 0:
        overall = "姓名整体偏向补益喜用，较贴合八字用神。"
    elif score < 0:
        overall = "姓名整体偏带忌神，宜结合大运流年看是否可解。"
    else:
        overall = "姓名与喜忌关系偏中性，影响不明显。"
    return {
        "chars": chars,
        "surname": surname,
        "surname_len": surname_len,
        "given": given,
        "rows": rows,
        "wuge": wuge,
        "overall": overall,
        "score": score,
        "warnings": warnings,
        "stroke_system": stroke_system,
        "wuxing_school": wuxing_school,
    }


def name_suggestions(chars, favorite, avoid, stroke_system="简体", wuxing_school="手工校订", limit=16):
    """按喜用五行给出可参考的取名/改名用字，避开已用字与忌神五行。"""
    favorite_set = set(favorite or [])
    avoid_set = set(avoid or [])
    used = set(chars or [])
    order = {wx: i for i, wx in enumerate(favorite or [])}
    candidates = []
    for ch, (wx, stroke) in _wuxing_table(wuxing_school).items():
        if ch not in GIVEN_NAME_CHARS or ch in used or wx not in favorite_set:
            continue
        if stroke_system == "康熙":
            stroke = KANGXI_STROKES.get(ch, stroke)
        candidates.append({"字": ch, "五行": wx, "笔画": stroke})
    candidates.sort(
        key=lambda r: (
            order.get(r["五行"], 99),
            r["笔画"] if r["笔画"] is not None else 999,
        )
    )
    return candidates[:limit]


def _combo_result(given, wuxing, strokes, wuge, note):
    """把一个候选名字整理成可直接展示的结构。"""
    statuses = []
    if wuge:
        for value in wuge.values():
            luck = wuge_luck(value)
            statuses.append(luck["label"] if luck else "未收录")
    return {
        "名": given,
        "五行": wuxing,
        "笔画": strokes,
        "五格": wuge or {},
        "吉数": statuses.count("吉"),
        "半吉数": statuses.count("半吉"),
        "凶数": statuses.count("凶"),
        "音律": note,
    }


def name_combination_suggestions(chars, favorite, avoid, stroke_system="简体", wuxing_school="手工校订", limit=12):
    """把喜用用字与姓氏组合成单名/双名候选，并按三才五格吉凶排序。"""
    surname_len, surname = detect_surname(chars)
    surname_chars = (chars or [])[:surname_len]
    surname_strokes = [char_wuxing(ch, stroke_system, wuxing_school)[1] for ch in surname_chars]
    if not surname_chars or any(s is None for s in surname_strokes):
        return []

    favorite_set = set(favorite or [])
    used = set(chars or [])
    pool = []
    for ch in GIVEN_NAME_CHARS:
        wx, stroke = char_wuxing(ch, stroke_system, wuxing_school)
        if ch in used or wx not in favorite_set or stroke is None:
            continue
        pool.append((ch, wx, stroke))

    combos = []
    for ch, wx, stroke in pool:
        wuge = compute_wuge(surname_chars + [ch], surname_strokes + [stroke], surname_len)
        combos.append(_combo_result(ch, wx, stroke, wuge, phonetic_note([ch])))
    for ch1, wx1, st1 in pool:
        for ch2, wx2, st2 in pool:
            if ch1 == ch2:
                continue
            wuge = compute_wuge(
                surname_chars + [ch1, ch2],
                surname_strokes + [st1, st2],
                surname_len,
            )
            combos.append(
                _combo_result(
                    ch1 + ch2,
                    f"{wx1}+{wx2}",
                    (st1, st2),
                    wuge,
                    phonetic_note([ch1, ch2]),
                )
            )

    combos = [c for c in combos if c["五格"]]
    combos.sort(
        key=lambda c: (
            c["凶数"],
            -c["吉数"],
            -c["半吉数"],
            phonetic_rank(c["音律"]),
            -len(c["名"]),
        )
    )
    return combos[:limit]


def name_distribution(rows):
    """把逐字结果汇总为关系分布与五行分布，供图表展示。"""
    relation_counts = {
        key: sum(1 for r in rows if r.get("关系") == key)
        for key in RELATION_KEYS
    }
    wx_counts = {
        w: sum(1 for r in rows if r.get("五行") == w)
        for w in WX_ORDER
    }
    return relation_counts, wx_counts
