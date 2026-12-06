# -*- coding: utf-8 -*-
"""可独立测试的命理核心计算（不依赖 Streamlit）。"""

import datetime
import math

from lunar_python import Lunar, LunarYear, Solar


def equation_of_time_minutes(dt):
    """均时差（分钟）：平太阳时与真太阳时之差。dt 为 datetime。"""
    n = dt.timetuple().tm_yday
    b = math.radians(360.0 * (n - 81) / 364.0)
    return 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)


def resolve_birth_datetime(
    cal_type,
    y,
    mo,
    d,
    h,
    mi,
    is_leap_month=False,
    longitude=120.0,
    use_true_solar=False,
    zi_time_mode="晚子时",
    tz_offset_minutes=480,
):
    """把输入统一解析并做时区/经度/均时差/子时流派处理，返回排盘结果字典。

    tz_offset_minutes 为出生当地相对 UTC 的分钟数，默认 480（UTC+8）。
    """
    if cal_type == "公历":
        base_solar = Solar.fromYmdHms(y, mo, d, h, mi, 0)
    else:
        lunar_month = -mo if is_leap_month else mo
        base_solar = Lunar.fromYmdHms(y, lunar_month, d, h, mi, 0).getSolar()

    offset_minutes = 0
    if use_true_solar:
        eot = equation_of_time_minutes(
            datetime.datetime(base_solar.getYear(), base_solar.getMonth(), base_solar.getDay(), 12, 0, 0)
        )
        offset_minutes = int(round((longitude - 120.0) * 4.0 + eot))

    base_dt = datetime.datetime(
        base_solar.getYear(), base_solar.getMonth(), base_solar.getDay(),
        base_solar.getHour(), base_solar.getMinute(), 0,
    )
    # 先把用户所在时区的钟表时间换算为东八区标准时间，再叠加真太阳时修正。
    corrected_dt = base_dt + datetime.timedelta(minutes=(8 * 60 - tz_offset_minutes))
    corrected_dt = corrected_dt + datetime.timedelta(minutes=offset_minutes)

    y_used, mo_used, d_used = corrected_dt.year, corrected_dt.month, corrected_dt.day
    h_used, mi_used = corrected_dt.hour, corrected_dt.minute

    solar = Solar.fromYmdHms(y_used, mo_used, d_used, h_used, mi_used, 0)
    lunar = solar.getLunar()

    eight_solar = solar
    if zi_time_mode == "早子时" and h_used == 23:
        next_dt = corrected_dt + datetime.timedelta(days=1)
        eight_solar = Solar.fromYmdHms(next_dt.year, next_dt.month, next_dt.day, 0, 0, 0)
    eight = eight_solar.getLunar().getEightChar()

    return {
        "base_solar": base_solar,
        "solar": solar,
        "lunar": lunar,
        "eight": eight,
        "y_used": y_used,
        "mo_used": mo_used,
        "d_used": d_used,
        "h_used": h_used,
        "mi_used": mi_used,
        "offset_minutes": offset_minutes,
    }


def leap_month_of_year(year):
    return LunarYear.fromYear(year).getLeapMonth()
