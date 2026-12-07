# -*- coding: utf-8 -*-
"""每日运势：今日黄历宜忌 + 十二生肖逐日运势。

纯本地确定性规则，不调用 AI、不联网，也不依赖排盘内核；仅用 lunar_python
做农历/干支/黄历换算，再按「日支与生肖支」的合冲刑害破关系给出逐日运势。
"""

import datetime

from lunar_python import Solar

from data_kb import SHENGXIAO, SHENGXIAO_FULL, GROUP_OF_ZHI, ZHI_CHONG
from daily_fortune_kb import (
    SOURCES as ZEJI_SOURCES,
    jianchu_info,
    huanghei_info,
    pengzu_info,
)


GAN_WUXING = {
    "甲": "木", "乙": "木", "丙": "火", "丁": "火", "戊": "土",
    "己": "土", "庚": "金", "辛": "金", "壬": "水", "癸": "水",
}
ZHI_WUXING = {
    "子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土", "巳": "火",
    "午": "火", "未": "土", "申": "金", "酉": "金", "戌": "土", "亥": "水",
}

# 地支六合 / 六害 / 六破 / 刑（含自刑与三刑）。
ZHI_HE = {
    "子": "丑", "丑": "子", "寅": "亥", "亥": "寅", "卯": "戌", "戌": "卯",
    "辰": "酉", "酉": "辰", "巳": "申", "申": "巳", "午": "未", "未": "午",
}
ZHI_HAI = {
    "子": "未", "未": "子", "丑": "午", "午": "丑", "寅": "巳", "巳": "寅",
    "卯": "辰", "辰": "卯", "申": "亥", "亥": "申", "酉": "戌", "戌": "酉",
}
ZHI_PO = {
    "子": "酉", "酉": "子", "卯": "午", "午": "卯", "辰": "丑", "丑": "辰",
    "未": "戌", "戌": "未", "寅": "亥", "亥": "寅", "巳": "申", "申": "巳",
}
ZHI_XING = {
    "子": ["卯"], "卯": ["子"],
    "寅": ["巳", "申"], "巳": ["寅", "申"], "申": ["寅", "巳"],
    "丑": ["戌", "未"], "戌": ["丑", "未"], "未": ["丑", "戌"],
    "辰": ["辰"], "午": ["午"], "酉": ["酉"], "亥": ["亥"],
}

ZHI_ANIMAL = {zhi: animal for animal, (zhi, _wx, _desc) in SHENGXIAO.items()}

WX_LUCKY = {
    "木": {"颜色": "绿、青", "数字": "3、8", "方位": "东方"},
    "火": {"颜色": "红、紫", "数字": "2、7", "方位": "南方"},
    "土": {"颜色": "黄、棕", "数字": "5、10", "方位": "中央"},
    "金": {"颜色": "白、金", "数字": "4、9", "方位": "西方"},
    "水": {"颜色": "蓝、黑", "数字": "1、6", "方位": "北方"},
}

RELATIONS = {
    "六合": {"score": 2, "label": "大吉", "text": "人缘和顺，合作、洽谈、感情皆宜，宜主动推进重要事务。",
            "cite": "《三命通會·論支元六合》"},
    "三合": {"score": 1, "label": "吉", "text": "贵人相助、气场顺畅，适合推进计划、拜访与签约。",
            "cite": "《三命通會·論支元三合》"},
    "相冲": {"score": -3, "label": "凶", "text": "气场对冲、变动较大，宜守不宜攻，避免重要决策与长途出行。",
            "cite": "《淵海子平·論沖》"},
    "相刑": {"score": -2, "label": "小凶", "text": "易生口舌是非与情绪摩擦，谨言慎行，少论是非。",
            "cite": "《淵海子平·論刑》"},
    "相害": {"score": -2, "label": "小凶", "text": "注意误会、小人或沟通不畅，重要事项再三确认。",
            "cite": "《淵海子平·論害》"},
    "相破": {"score": -1, "label": "平偏阻", "text": "小有阻滞、细节易出岔，耐心处理即可化解。",
            "cite": "《三命通會·論破》"},
}

ANIMAL_ORDER = ["鼠", "牛", "虎", "兔", "龙", "蛇", "马", "羊", "猴", "鸡", "狗", "猪"]


def _rating_from_score(score):
    if score >= 2:
        return "大吉", "万事顺遂，宜大胆推进。"
    if score == 1:
        return "吉", "顺中有助，稳步向前。"
    if score == 0:
        return "平", "平常之日，按部就班即可。"
    if score == -1:
        return "平偏阻", "小有阻滞，耐心化解。"
    if score == -2:
        return "小凶", "略有不顺，谨言慎行。"
    return "凶", "波动较大，宜守不宜攻。"


def relation_to_day(animal_zhi, day_zhi):
    """返回某生肖支与今日日支的全部关系：[(关系名, 关系定义), ...]。"""
    found = []
    if ZHI_HE.get(animal_zhi) == day_zhi:
        found.append(("六合", RELATIONS["六合"]))
    if day_zhi in GROUP_OF_ZHI.get(animal_zhi, ""):
        found.append(("三合", RELATIONS["三合"]))
    if ZHI_CHONG.get(animal_zhi) == day_zhi:
        found.append(("相冲", RELATIONS["相冲"]))
    if day_zhi in ZHI_XING.get(animal_zhi, []):
        found.append(("相刑", RELATIONS["相刑"]))
    if ZHI_HAI.get(animal_zhi) == day_zhi:
        found.append(("相害", RELATIONS["相害"]))
    if ZHI_PO.get(animal_zhi) == day_zhi:
        found.append(("相破", RELATIONS["相破"]))
    return found


def animal_daily(animal, day_zhi):
    """单个生肖的今日运势。"""
    zhi, _wx, desc = SHENGXIAO[animal]
    rels = relation_to_day(zhi, day_zhi)
    score = sum(defn["score"] for _name, defn in rels)
    rating, advice = _rating_from_score(score)
    lucky = SHENGXIAO_FULL.get(animal, {}).get("幸运", "")
    cites = "、".join(sorted({defn["cite"] for _name, defn in rels})) or "—"
    return {
        "animal": animal,
        "zhi": zhi,
        "element": _wx,
        "desc": desc,
        "rating": rating,
        "advice": advice,
        "score": score,
        "relations": [name for name, _defn in rels] or ["无"],
        "relation_text": "、".join(defn["text"] for _name, defn in rels) or "与今日日支无特殊冲合关系，运势平稳。",
        "cite": cites,
        "lucky": lucky,
    }


def daily_action_plan(animal, day_zhi, jianchu_value=None):
    """按建除值神宜忌 + 生肖与日支冲合，给出某生肖的今日宜忌行动规划。

    返回：
    {
        "yi": [今日宜做事项],
        "ji": [今日忌做事项],
        "cite": "规划依据（建除 + 关系引用）",
    }
    """
    zhi, _wx, _desc = SHENGXIAO[animal]
    rels = relation_to_day(zhi, day_zhi)
    jc = jianchu_info(jianchu_value) if jianchu_value else None

    yi = list(jc.get("宜", []) if jc else [])
    ji = list(jc.get("忌", []) if jc else [])
    cites = [ZEJI_SOURCES["建除"]] if jc else []

    rel_extra = {
        "六合": (["合作、洽谈、会友"], ["孤军作战、无谓争执"]),
        "三合": (["拜访贵人、推进计划"], ["闭门造车、错失助力"]),
        "相冲": ([], ["重要决策、长途出行"]),
        "相刑": ([], ["口舌争讼、冲动签约"]),
        "相害": ([], ["轻信他人、重要签约"]),
        "相破": ([], ["赶工粗心、忽略细节"]),
    }
    for name, _defn in rels:
        extra_yi, extra_ji = rel_extra.get(name, ([], []))
        yi.extend(extra_yi)
        ji.extend(extra_ji)
        cites.append(_defn["cite"])

    return {
        "yi": list(dict.fromkeys(yi)),
        "ji": list(dict.fromkeys(ji)),
        "cite": "、".join(sorted(set(cites))),
    }


def daily_fortune(date=None):
    """生成某日（默认今天）的黄历概览与十二生肖逐日运势。"""
    d = date or datetime.date.today()
    solar = Solar.fromYmdHms(d.year, d.month, d.day, 12, 0, 0)
    lunar = solar.getLunar()
    day_gz = lunar.getDayInGanZhi()
    day_gan = lunar.getDayGan()
    day_zhi = lunar.getDayZhi()
    day_animal = ZHI_ANIMAL.get(day_zhi, "—")
    day_zhi_wx = ZHI_WUXING.get(day_zhi, "")
    overview = {
        "date": d.isoformat(),
        "week": f"星期{lunar.getWeekInChinese()}",
        "lunar": lunar.toString(),
        "year_gz": lunar.getYearInGanZhi(),
        "month_gz": lunar.getMonthInGanZhi(),
        "day_gz": day_gz,
        "day_gan": day_gan,
        "day_zhi": day_zhi,
        "day_animal": day_animal,
        "day_gan_wx": GAN_WUXING.get(day_gan, ""),
        "day_zhi_wx": day_zhi_wx,
        "jieqi": lunar.getJieQi() or "—",
        "yi": lunar.getDayYi(),
        "ji": lunar.getDayJi(),
        "jishen": lunar.getDayJiShen(),
        "xiongsha": lunar.getDayXiongSha(),
        "lucky": WX_LUCKY.get(day_zhi_wx, {}),
        "positions": {
            "喜神": lunar.getDayPositionXiDesc(),
            "财神": lunar.getDayPositionCaiDesc(),
            "福神": lunar.getDayPositionFuDesc(),
            "阳贵": lunar.getDayPositionYangGuiDesc(),
            "阴贵": lunar.getDayPositionYinGuiDesc(),
        },
        "xiu": {
            "name": lunar.getXiu(),
            "luck": lunar.getXiuLuck(),
            "song": lunar.getXiuSong(),
        },
        "zhi_xing": {
            "value": lunar.getZhiXing(),
            "info": jianchu_info(lunar.getZhiXing()),
            "cite": ZEJI_SOURCES["建除"],
        },
        "tian_shen": {
            "name": lunar.getDayTianShen(),
            "luck": lunar.getDayTianShenLuck(),
            "type": lunar.getDayTianShenType(),
            "info": huanghei_info(lunar.getDayTianShen()),
            "cite": ZEJI_SOURCES["黄黑道"],
        },
        "pengzu": {
            "gan": {"text": lunar.getPengZuGan(), "info": pengzu_info(day_gan)},
            "zhi": {"text": lunar.getPengZuZhi(), "info": pengzu_info(day_zhi)},
            "cite": ZEJI_SOURCES["彭祖"],
        },
        "day_lu": {"text": lunar.getDayLu(), "cite": ZEJI_SOURCES["禄神"]},
        "day_na_yin": {"text": lunar.getDayNaYin(), "cite": ZEJI_SOURCES["纳音"]},
        "day_chong_shengxiao": lunar.getDayChongShengXiao(),
        "day_sha": lunar.getDaySha(),
    }
    jianchu_value = lunar.getZhiXing()
    animals = []
    for animal in ANIMAL_ORDER:
        item = animal_daily(animal, day_zhi)
        item["plan"] = daily_action_plan(animal, day_zhi, jianchu_value)
        animals.append(item)
    return {"overview": overview, "animals": animals}


if __name__ == "__main__":
    import json
    print(json.dumps(daily_fortune(), ensure_ascii=False, indent=2))
