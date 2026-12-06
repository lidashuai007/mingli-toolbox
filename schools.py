# -*- coding: utf-8 -*-
"""命理多流派规则引擎（确定性、可单测，不依赖 Streamlit）。

八字五派：子平用神 / 神煞 / 纳音 / 调候 / 旺衰。
同一生辰（四柱）跑多派规则，输出结构化结论；再按流派权重投票：
重合者为高置信，分歧者列为「矛盾变量」。
"""

from data_kb import (
    TIANGAN,
    DIZHI,
    NAYIN,
    SHEN_SHA,
    GEJU,
    SCHOOL_META,
    TIAOHOU,
)

GAN_WUXING = {g: d["五行"] for g, d in TIANGAN.items()}
GAN_YINYANG = {g: d["阴阳"] for g, d in TIANGAN.items()}
ZHI_WUXING = {z: d["五行"] for z, d in DIZHI.items()}
ZHI_HIDE = {z: list(d["藏干"]) for z, d in DIZHI.items()}

WX_SHENG = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
WX_KE = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}
WX_ORDER = ["木", "火", "土", "金", "水"]

ZHI_ORDER = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]

GROUP_OF_ZHI = {
    "申": "申子辰", "子": "申子辰", "辰": "申子辰",
    "寅": "寅午戌", "午": "寅午戌", "戌": "寅午戌",
    "巳": "巳酉丑", "酉": "巳酉丑", "丑": "巳酉丑",
    "亥": "亥卯未", "卯": "亥卯未", "未": "亥卯未",
}
TIANYI_ZHI = {
    "甲": ["丑", "未"], "乙": ["子", "申"], "丙": ["亥", "酉"], "丁": ["亥", "酉"],
    "戊": ["丑", "未"], "己": ["子", "申"], "庚": ["丑", "未"], "辛": ["午", "寅"],
    "壬": ["卯", "巳"], "癸": ["卯", "巳"],
}
WENCHANG_ZHI = {
    "甲": "巳", "乙": "午", "丙": "申", "丁": "酉", "戊": "申",
    "己": "酉", "庚": "亥", "辛": "子", "壬": "寅", "癸": "卯",
}
LUSHEN_ZHI = {
    "甲": "寅", "乙": "卯", "丙": "巳", "丁": "午", "戊": "巳",
    "己": "午", "庚": "申", "辛": "酉", "壬": "亥", "癸": "子",
}
YANGREN_ZHI = {"甲": "卯", "丙": "午", "戊": "午", "庚": "酉", "壬": "子"}
TAOHUA_ZHI = {"申子辰": "酉", "寅午戌": "卯", "巳酉丑": "午", "亥卯未": "子"}
YIMA_ZHI = {"申子辰": "寅", "寅午戌": "申", "巳酉丑": "亥", "亥卯未": "巳"}
HUAGAI_ZHI = {"申子辰": "辰", "寅午戌": "戌", "巳酉丑": "丑", "亥卯未": "未"}
JIANGXING_ZHI = {"申子辰": "子", "寅午戌": "午", "巳酉丑": "酉", "亥卯未": "卯"}
JIESHA_ZHI = {"申子辰": "巳", "寅午戌": "亥", "巳酉丑": "寅", "亥卯未": "申"}
HONGLUAN_ZHI = {
    "子": "卯", "丑": "寅", "寅": "丑", "卯": "子", "辰": "亥", "巳": "戌",
    "午": "酉", "未": "申", "申": "未", "酉": "午", "戌": "巳", "亥": "辰",
}
GEJU_SHISHEN = {
    "正官": "正官格", "七杀": "七杀格", "正财": "正财格", "偏财": "偏财格",
    "正印": "正印格", "偏印": "偏印格", "食神": "食神格", "伤官": "伤官格",
}

HIDDEN_WEIGHTS = [1.0, 0.6, 0.3]


def zhi_hidden_weighted(zhi):
    return [(g, HIDDEN_WEIGHTS[i]) for i, g in enumerate(ZHI_HIDE.get(zhi, []))]


def shishen_of(day_gan, other_gan):
    day_wx = GAN_WUXING[day_gan]
    other_wx = GAN_WUXING[other_gan]
    same = GAN_YINYANG[day_gan] == GAN_YINYANG[other_gan]
    if other_wx == day_wx:
        return "比肩" if same else "劫财"
    if WX_SHENG.get(day_wx) == other_wx:
        return "食神" if same else "伤官"
    if WX_KE.get(day_wx) == other_wx:
        return "偏财" if same else "正财"
    if WX_KE.get(other_wx) == day_wx:
        return "七杀" if same else "正官"
    return "偏印" if same else "正印"


def element_roles(day_wx):
    sheng_wo = next(w for w in WX_ORDER if WX_SHENG.get(w) == day_wx)
    ke_wo = next(w for w in WX_ORDER if WX_KE.get(w) == day_wx)
    return {"印": sheng_wo, "比劫": day_wx, "食伤": WX_SHENG[day_wx], "财": WX_KE[day_wx], "官杀": ke_wo}


def analyze_strength(pairs, day_gan):
    day_wx = GAN_WUXING[day_gan]
    roles = element_roles(day_wx)
    support = {roles["印"], roles["比劫"]}
    oppose = {roles["食伤"], roles["财"], roles["官杀"]}
    pos = 0.0
    neg = 0.0
    for idx, (gan, _zhi) in enumerate(pairs):
        wx = GAN_WUXING[gan]
        if idx == 2:
            pos += 1.0
            continue
        if wx in support:
            pos += 1.2
        else:
            neg += 1.2
    for _gan, zhi in pairs:
        zhi_wx = ZHI_WUXING[zhi]
        if zhi_wx in support:
            pos += 1.0
        else:
            neg += 1.0
        for hidden_gan, weight in zhi_hidden_weighted(zhi):
            hidden_wx = GAN_WUXING[hidden_gan]
            if hidden_wx in support:
                pos += weight
            else:
                neg += weight
    month_zhi = pairs[1][1]
    if ZHI_WUXING[month_zhi] in support:
        pos += 2.0
    else:
        neg += 2.0
    if ZHI_WUXING[pairs[2][1]] in support:
        pos += 1.0
    else:
        neg += 1.0
    total = pos + neg
    ratio = pos / total if total else 0.5
    if ratio >= 0.65:
        level = "身强"
    elif ratio >= 0.55:
        level = "偏强"
    elif ratio >= 0.45:
        level = "中和"
    elif ratio >= 0.35:
        level = "偏弱"
    else:
        level = "身弱"
    return {"level": level, "ratio": ratio, "support": sorted(support), "oppose": sorted(oppose)}


def derive_xishen(day_gan, ratio):
    day_wx = GAN_WUXING[day_gan]
    roles = element_roles(day_wx)
    if ratio < 0.5:
        favorite = [roles["印"], roles["比劫"]]
        avoid = [roles["官杀"], roles["食伤"], roles["财"]]
    else:
        favorite = [roles["官杀"], roles["食伤"], roles["财"]]
        avoid = [roles["印"], roles["比劫"]]
    return {"favorite": set(favorite), "avoid": set(avoid), "favorite_list": favorite, "avoid_list": avoid}


def compute_geju(day_gan, month_zhi, four_gans):
    hidden = ZHI_HIDE.get(month_zhi, [])
    visible = set(four_gans)
    for idx, hidden_gan in enumerate(hidden):
        shen = shishen_of(day_gan, hidden_gan)
        if shen in ("比肩", "劫财") and idx == 0:
            name = "建禄格" if shen == "比肩" else "月刃格"
            return {"name": name, "meaning": GEJU.get(name, ""), "透干": True}
        pattern = GEJU_SHISHEN.get(shen)
        if pattern and hidden_gan in visible:
            return {"name": pattern, "meaning": GEJU.get(pattern, ""), "透干": True}
    main_gan = hidden[0] if hidden else None
    main_shen = shishen_of(day_gan, main_gan) if main_gan else "日主"
    return {"name": "月令主气", "meaning": f"月令主气为{main_shen}，未透干，格局较普通。", "透干": False}


def _zhi_positions(pairs, expected):
    labels = ["年柱", "月柱", "日柱", "时柱"]
    return [labels[i] for i, (_g, z) in enumerate(pairs) if z in expected]


def compute_shensha(pairs, day_gan):
    year_zhi = pairs[0][1]
    group = GROUP_OF_ZHI[year_zhi]
    hongluan = HONGLUAN_ZHI[year_zhi]
    tianxi = ZHI_ORDER[(ZHI_ORDER.index(hongluan) + 6) % 12]
    specs = [
        ("天乙贵人", TIANYI_ZHI.get(day_gan, [])),
        ("文昌", [WENCHANG_ZHI[day_gan]]),
        ("禄神", [LUSHEN_ZHI[day_gan]]),
        ("羊刃", [YANGREN_ZHI[day_gan]] if day_gan in YANGREN_ZHI else []),
        ("桃花", [TAOHUA_ZHI[group]]),
        ("驿马", [YIMA_ZHI[group]]),
        ("华盖", [HUAGAI_ZHI[group]]),
        ("将星", [JIANGXING_ZHI[group]]),
        ("劫煞", [JIESHA_ZHI[group]]),
        ("红鸾", [hongluan]),
        ("天喜", [tianxi]),
    ]
    entries = []
    for name, expected in specs:
        positions = _zhi_positions(pairs, expected)
        if positions:
            entries.append({"name": name, "positions": positions, "meaning": SHEN_SHA.get(name, "")})
    return entries


def gz_xishen_vote(gz, xishen):
    gan, zhi = gz[0], gz[1]
    score = 0.0
    def vote(wx, weight):
        nonlocal score
        if wx in xishen["favorite"]:
            score += weight
        elif wx in xishen["avoid"]:
            score -= weight
    vote(GAN_WUXING[gan], 1.0)
    vote(ZHI_WUXING[zhi], 1.0)
    for hidden_gan, weight in zhi_hidden_weighted(zhi):
        vote(GAN_WUXING[hidden_gan], weight)
    if score >= 1:
        return "吉"
    if score <= -1:
        return "凶"
    return "平"


def nayin_wuxing(gz):
    name = NAYIN.get(gz, "")
    return name[-1] if name else ""


def wangshuai_yongshen(pairs, day_gan, strength):
    """旺衰病药派：找出最旺的忌神为「病」，以克其者为「药」。"""
    day_wx = GAN_WUXING[day_gan]
    avoid = set(derive_xishen(day_gan, strength["ratio"])["avoid"])
    counts = {wx: 0 for wx in WX_ORDER}
    for gan, zhi in pairs:
        counts[GAN_WUXING[gan]] += 1
        counts[ZHI_WUXING[zhi]] += 1
        for hidden_gan, _w in zhi_hidden_weighted(zhi):
            counts[GAN_WUXING[hidden_gan]] += 0.5
    bing = max(avoid, key=lambda wx: counts.get(wx, 0))
    yao = next((w for w in WX_ORDER if WX_KE.get(w) == bing), None)
    if yao:
        favorite = [yao]
    else:
        favorite = derive_xishen(day_gan, strength["ratio"])["favorite_list"]
    return {"favorite": set(favorite), "avoid": set(avoid), "favorite_list": favorite,
            "avoid_list": sorted(avoid), "病": bing, "药": yao}


def build_chart(pairs):
    day_gan = pairs[2][0]
    strength = analyze_strength(pairs, day_gan)
    return {
        "pairs": pairs,
        "day_gan": day_gan,
        "day_zhi": pairs[2][1],
        "month_zhi": pairs[1][1],
        "year_zhi": pairs[0][1],
        "year_gz": pairs[0][0] + pairs[0][1],
        "strength": strength,
        "ziping_xishen": derive_xishen(day_gan, strength["ratio"]),
        "wangshuai_xishen": wangshuai_yongshen(pairs, day_gan, strength),
        "shensha": compute_shensha(pairs, day_gan),
        "geju": compute_geju(day_gan, pairs[1][1], [g for g, _z in pairs]),
        "year_nayin_wx": nayin_wuxing(pairs[0][0] + pairs[0][1]),
    }


def _dim(value, basis, cites):
    return {"value": value, "basis": basis, "cites": cites}


def school_ziping(chart):
    s = chart["strength"]
    xs = chart["ziping_xishen"]
    return {
        "school": "子平用神",
        "用神": _dim(sorted(xs["favorite"]), f"日主{chart['day_gan']}「{s['level']}」，按旺衰取用", SCHOOL_META["子平用神"]["引用"]),
        "身强弱": _dim(s["level"], f"得令得地得势占比 {s['ratio']*100:.0f}%", SCHOOL_META["子平用神"]["引用"]),
        "格局": _dim(chart["geju"]["name"], chart["geju"]["meaning"], SCHOOL_META["子平用神"]["引用"]),
    }


def school_wangshuai(chart):
    s = chart["strength"]
    xs = chart["wangshuai_xishen"]
    basis = f"病在「{xs.get('病','')}」，以「{xs.get('药','')}」为药" if xs.get("药") else f"日主{s['level']}取克泄耗/生扶"
    return {
        "school": "旺衰",
        "身强弱": _dim(s["level"], f"旺衰占比 {s['ratio']*100:.0f}%", SCHOOL_META["旺衰"]["引用"]),
        "用神": _dim(sorted(xs["favorite"]), basis, SCHOOL_META["旺衰"]["引用"]),
    }


def school_tiaohou(chart):
    t = TIAOHOU.get(chart["month_zhi"], {})
    return {
        "school": "调候",
        "用神": _dim(t.get("喜", []), t.get("说", ""), SCHOOL_META["调候"]["引用"]),
    }


def school_nayin(chart):
    day_wx = GAN_WUXING[chart["day_gan"]]
    nwx = chart["year_nayin_wx"]
    if not nwx:
        level = "中和"
        reason = "年柱纳音缺失"
    elif WX_SHENG.get(nwx) == day_wx or nwx == day_wx:
        level = "身强"
        reason = f"年命纳音{NAYIN.get(chart['year_gz'], nwx)}生扶日主"
    elif WX_KE.get(nwx) == day_wx:
        level = "身弱"
        reason = f"年命纳音{NAYIN.get(chart['year_gz'], nwx)}克日主"
    elif WX_KE.get(day_wx) == nwx:
        level = "身强"
        reason = "日主克纳音，任财有力"
    else:
        level = "中和"
        reason = "年命纳音与日主生耗，旺衰不显"
    ratio = 0.6 if level == "身强" else (0.4 if level == "身弱" else 0.5)
    xs = derive_xishen(chart["day_gan"], ratio)
    return {
        "school": "纳音",
        "身强弱": _dim(level, reason, SCHOOL_META["纳音"]["引用"]),
        "用神": _dim(sorted(xs["favorite"]), "以年命纳音定强弱后取用", SCHOOL_META["纳音"]["引用"]),
    }


def school_shensha(chart):
    ji = sum(1 for e in chart["shensha"] if e["name"] in ("天乙贵人", "文昌", "禄神", "将星", "红鸾", "天喜", "桃花"))
    sha = sum(1 for e in chart["shensha"] if e["name"] in ("羊刃", "劫煞"))
    if ji > sha:
        value = "吉多"
    elif sha > ji:
        value = "凶多"
    else:
        value = "吉凶互见"
    names = "、".join(e["name"] for e in chart["shensha"][:8]) or "无明显神煞"
    return {
        "school": "神煞",
        "神煞": _dim(value, f"命中吉神 {ji}、凶煞 {sha}（{names}）", SCHOOL_META["神煞"]["引用"]),
    }


def run_all_schools(pairs):
    chart = build_chart(pairs)
    return [school_ziping(chart), school_shensha(chart), school_nayin(chart), school_tiaohou(chart), school_wangshuai(chart)], chart


def school_verdict(school_key, chart, gz):
    if school_key == "子平用神":
        return gz_xishen_vote(gz, chart["ziping_xishen"])
    if school_key == "旺衰":
        return gz_xishen_vote(gz, chart["wangshuai_xishen"])
    if school_key == "调候":
        t = TIAOHOU.get(chart["month_zhi"], {})
        score = 0
        for wx in (GAN_WUXING[gz[0]], ZHI_WUXING[gz[1]]):
            if wx in t.get("喜", []):
                score += 1
            elif wx in t.get("忌", []):
                score -= 1
        return "吉" if score >= 1 else ("凶" if score <= -1 else "平")
    if school_key == "纳音":
        nwx = nayin_wuxing(gz)
        year_wx = chart["year_nayin_wx"]
        if not nwx or not year_wx:
            return "平"
        if WX_SHENG.get(nwx) == year_wx or nwx == year_wx:
            return "吉"
        if WX_KE.get(nwx) == year_wx:
            return "凶"
        return "平"
    if school_key == "神煞":
        day_gan = chart["day_gan"]
        year_zhi = chart["year_zhi"]
        group = GROUP_OF_ZHI[year_zhi]
        zhi = gz[1]
        good = set(TIANYI_ZHI.get(day_gan, [])) | {WENCHANG_ZHI[day_gan], LUSHEN_ZHI[day_gan],
                TAOHUA_ZHI[group], JIANGXING_ZHI[group], HONGLUAN_ZHI[year_zhi]}
        bad = set(JIESHA_ZHI[group]) | ({YANGREN_ZHI[day_gan]} if day_gan in YANGREN_ZHI else set())
        score = (1 if zhi in good else 0) - (1 if zhi in bad else 0)
        return "吉" if score > 0 else ("凶" if score < 0 else "平")
    return "平"


def verdicts(chart, gz):
    return {key: school_verdict(key, chart, gz) for key in SCHOOL_META}


def norm_strength(level):
    if level in ("身强", "偏强"):
        return "强"
    if level in ("身弱", "偏弱"):
        return "弱"
    return "中"


def categorical_vote(outputs, dimension, weights=None):
    weights = weights or {}
    tally = {}
    details = []
    total_weight = 0.0
    for out in outputs:
        dim = out.get(dimension)
        if not dim:
            continue
        w = weights.get(out["school"], 1.0)
        v = dim["value"]
        tally[v] = tally.get(v, 0.0) + w
        total_weight += w
        details.append({"school": out["school"], "value": v, "weight": w, "basis": dim.get("basis", "")})
    if not tally:
        return {"confidence": 0.0, "winner": None, "contradictions": [], "details": details, "voter_count": 0}
    winner = max(tally, key=tally.get)
    confidence = tally[winner] / total_weight if total_weight else 0.0
    contradictions = [d for d in details if d["value"] != winner]
    return {"confidence": confidence, "winner": winner, "tally": tally, "contradictions": contradictions, "details": details, "voter_count": len(details)}


def yongshen_consensus(outputs, weights=None):
    weights = weights or {}
    support = {}
    details = []
    for out in outputs:
        dim = out.get("用神")
        if not dim:
            continue
        w = weights.get(out["school"], 1.0)
        for wx in dim["value"]:
            support[wx] = support.get(wx, 0.0) + w
        details.append({"school": out["school"], "value": list(dim["value"]), "weight": w, "basis": dim.get("basis", "")})
    ranked = sorted(support.items(), key=lambda kv: -kv[1])
    return {"support": support, "ranked": ranked, "details": details}


def level_from_confidence(confidence, voter_count):
    if confidence >= 0.6 and voter_count >= 2:
        return "高"
    if confidence < 0.4:
        return "低"
    return "中"
