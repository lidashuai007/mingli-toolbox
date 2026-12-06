# -*- coding: utf-8 -*-
"""姓名候选的轻量音律粗筛（不引入第三方拼音库）。"""


# 常用名字用字的声母/韵母表。仅用于粗筛叠韵、双声，未收录字跳过。
# 零声母字以空字符串表示；y/w 开头按简化拼音的 y/w 计，便于比较。
PINYIN_FEATURES = {
    "文": ("w", "en"), "明": ("m", "ing"), "华": ("h", "ua"),
    "丽": ("l", "i"), "伟": ("w", "ei"), "强": ("q", "iang"),
    "静": ("j", "ing"), "敏": ("m", "in"), "秀": ("x", "iu"),
    "英": ("y", "ing"), "军": ("j", "un"), "勇": ("y", "ong"),
    "涛": ("t", "ao"), "波": ("b", "o"), "海": ("h", "ai"),
    "洋": ("y", "ang"), "宇": ("y", "u"), "轩": ("x", "uan"),
    "子": ("z", "i"), "涵": ("h", "an"), "雨": ("y", "u"),
    "泽": ("z", "e"), "诺": ("n", "uo"), "佳": ("j", "ia"),
    "欣": ("x", "in"), "诗": ("sh", "i"), "思": ("s", "i"),
    "睿": ("r", "ui"), "俊": ("j", "un"), "杰": ("j", "ie"),
    "浩": ("h", "ao"), "然": ("r", "an"), "天": ("t", "ian"),
    "赐": ("c", "i"), "婉": ("w", "an"), "婷": ("t", "ing"),
    "雅": ("y", "a"), "琳": ("l", "in"), "玉": ("y", "u"),
    "珍": ("zh", "en"), "宝": ("b", "ao"), "凤": ("f", "eng"),
    "财": ("c", "ai"), "福": ("f", "u"), "禄": ("l", "u"),
    "寿": ("sh", "ou"), "康": ("k", "ang"), "宁": ("n", "ing"),
    "安": ("", "an"), "平": ("p", "ing"), "顺": ("sh", "un"),
    "和": ("h", "e"), "兴": ("x", "ing"), "旺": ("w", "ang"),
    "建": ("j", "ian"), "国": ("g", "uo"), "志": ("zh", "i"),
    "磊": ("l", "ei"), "斌": ("b", "in"), "嘉": ("j", "ia"),
    "怡": ("y", "i"), "悦": ("y", "ue"), "阳": ("y", "ang"),
    "光": ("g", "uang"), "亮": ("l", "iang"), "春": ("ch", "un"),
    "夏": ("x", "ia"), "秋": ("q", "iu"), "冬": ("d", "ong"),
    "红": ("h", "ong"), "青": ("q", "ing"), "蓝": ("l", "an"),
    "紫": ("z", "i"), "黑": ("h", "ei"), "白": ("b", "ai"),
}


# 常见名字用字的偏旁分组（仅收录无歧义的组，用于提示“同旁”）。
SHAPE_GROUPS = {
    "水": {"涛", "波", "海", "洋", "泽", "涵", "浩"},
    "心": {"思", "志", "悦", "怡"},
    "日": {"明", "阳", "光", "亮", "春", "旺"},
    "玉": {"琳", "玉", "珍"},
    "宀": {"宇", "安", "宝", "宁"},
    "亻": {"伟", "俊", "佳"},
    "禾": {"秀", "秋", "和"},
    "女": {"婉", "婷"},
    "艹": {"英", "蓝"},
    "讠": {"诺", "诗"},
    "贝": {"赐", "财"},
    "礻": {"福", "禄"},
    "夂": {"夏", "冬"},
}


def shape_note(chars):
    """返回两个名字用字是否同属一个偏旁分组；不是则返回空字符串。"""
    if len(chars) < 2:
        return ""
    for group, members in SHAPE_GROUPS.items():
        if chars[0] in members and chars[1] in members:
            return f"同旁{group}"
    return ""


def phonetic_note(chars):
    """返回两字名（或单字名）的音律粗筛提示。"""
    if len(chars) == 1:
        return "单名"
    if len(chars) < 2:
        return "平顺"
    a = PINYIN_FEATURES.get(chars[0])
    b = PINYIN_FEATURES.get(chars[1])
    notes = []
    if a and b:
        if a[1] and a[1] == b[1]:
            notes.append("叠韵")
        if a[0] and a[0] == b[0]:
            notes.append("双声")
    shape = shape_note(chars)
    if shape:
        notes.append(shape)
    return "、".join(notes) if notes else "平顺"


def phonetic_rank(note):
    """把音律/字形提示映射为排序惩罚值。"""
    if "叠韵" in note:
        return 3
    if "双声" in note:
        return 2
    if "同旁" in note:
        return 2
    if note == "单名":
        return 1
    return 0
