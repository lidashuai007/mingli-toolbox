# -*- coding: utf-8 -*-
"""传统文化问候与节气/时辰短句（纯函数，不依赖 Streamlit）。"""

import datetime

from lunar_python import Solar


SOLAR_TERM_GREETINGS = {
    "冬至": "一阳初生，宜静养蓄力，早睡晚起。",
    "小寒": "天寒地冻，宜温补藏精，减少妄动。",
    "大寒": "寒气至极，宜守正待时，养护根本。",
    "立春": "东风解冻，宜立志启新，顺势而为。",
    "雨水": "春雨润物，宜柔润待人，稳步推进。",
    "惊蛰": "春雷始鸣，宜醒神振作，果断行动。",
    "春分": "阴阳相半，宜守中求衡，不急不躁。",
    "清明": "气清景明，宜澄心明志，慎终追远。",
    "谷雨": "雨生百谷，宜深耕积累，勤勉有成。",
    "立夏": "万物繁茂，宜积极进取，防躁防急。",
    "小满": "小得盈满，宜知足守成，留有余地。",
    "芒种": "忙而不乱，宜抢时而作，张弛有度。",
    "夏至": "阳极阴生，宜收敛锋芒，养心安神。",
    "小暑": "暑气渐盛，宜避热防湿，清淡养心。",
    "大暑": "湿热交蒸，宜避暑祛湿，静以消烦。",
    "立秋": "暑去凉来，宜收敛神气，稳中求进。",
    "处暑": "暑气将止，宜整理收束，蓄势待发。",
    "白露": "露凝而白，宜添衣护体，慎言守静。",
    "秋分": "昼夜均平，宜公平处事，取舍有度。",
    "寒露": "露寒将凝，宜防寒润燥，守正勿冒进。",
    "霜降": "气肃而凝，宜收藏收敛，稳健落地。",
    "立冬": "万物闭藏，宜养精蓄锐，减少外耗。",
    "小雪": "气寒将雪，宜温养身心，防寒保暖。",
    "大雪": "雪盛而藏，宜藏锋守拙，静待时机。",
}


HOUR_GREETINGS = {
    "子": "夜半子时，宜安睡养神，勿耗心神。",
    "丑": "鸡鸣丑时，宜深眠养肝，放下思虑。",
    "寅": "平旦寅时，阳气初动，宜缓起舒展。",
    "卯": "日出卯时，宜梳洗振作，从容开启一日。",
    "辰": "食时辰时，宜进食养胃，安排要务。",
    "巳": "隅中巳时，精力渐盛，宜处理繁难之事。",
    "午": "日中午时，宜小憩养心，忌过劳急躁。",
    "未": "日昳未时，宜稳中求进，细水长流。",
    "申": "晡时申时，宜复盘调整，增进见闻。",
    "酉": "日入酉时，宜收敛心神，家人相伴。",
    "戌": "黄昏戌时，宜静读散步，不宜争执。",
    "亥": "人定亥时，宜沐浴安神，准备就寝。",
}


def cultural_greeting(dt, time_zhi=None):
    """返回一行传统文化问候。

    参数：
    - dt: datetime.date 或 datetime.datetime；为空时使用今天。
    - time_zhi: 十二时辰地支，如「子」「午」；为空时取当前时辰。
    """
    if isinstance(dt, datetime.datetime):
        date_obj = dt.date()
    elif isinstance(dt, datetime.date):
        date_obj = dt
    else:
        date_obj = datetime.date.today()

    solar = Solar.fromYmd(date_obj.year, date_obj.month, date_obj.day)
    lunar = solar.getLunar()
    if time_zhi is None:
        time_zhi = lunar.getTimeZhi()

    prev_jieqi = lunar.getPrevJieQi()
    next_jieqi = lunar.getNextJieQi()
    prev_name = prev_jieqi.getName()
    next_name = next_jieqi.getName()
    prev_day = prev_jieqi.getSolar().toYmd()

    term_greeting = SOLAR_TERM_GREETINGS.get(prev_name, "顺应天时，静心守中。")
    hour_greeting = HOUR_GREETINGS.get(time_zhi, "起居有常，劳逸有度。")
    ganzhi = lunar.getYearInGanZhi()
    month_cn = lunar.getMonthInChinese()
    day_cn = lunar.getDayInChinese()

    return (
        f"今日农历{ganzhi}年{month_cn}{day_cn}，节气「{prev_name}」至「{next_name}」。"
        f"{term_greeting}{hour_greeting}"
    )


def list_solar_term_greetings():
    return dict(SOLAR_TERM_GREETINGS)


def list_hour_greetings():
    return dict(HOUR_GREETINGS)

