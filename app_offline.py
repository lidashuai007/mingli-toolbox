#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""离线版周易筮法 Streamlit 界面（已移除 AI 依赖，纯本地运行）。"""

import datetime
import os
import sys

import streamlit as st

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from ichingshifa import ichingshifa
from offline_render import format_details


st.set_page_config(page_title="周易筮法 · 离线版", layout="wide")
st.title("周易筮法六爻卜卦 · 离线版")
st.caption("纯本地运行，无 AI 依赖，无需联网。")

mode = st.sidebar.radio("起卦方式", ["随机大衍起卦", "按时间起卦", "手动输入爻值"])

result = None

if mode == "随机大衍起卦":
    if st.button("起卦", type="primary", use_container_width=True):
        result = format_details(ichingshifa.Iching().bookgua_details())

elif mode == "按时间起卦":
    d = st.sidebar.date_input("日期", datetime.date.today())
    t = st.sidebar.time_input("时间", datetime.time(12, 0))
    if st.button("起卦", type="primary", use_container_width=True):
        result = ichingshifa.Iching().display_pan(
            d.year, d.month, d.day, t.hour, t.minute
        )

else:
    lines = st.sidebar.text_input(
        "六爻值（初爻→上爻，6/7/8/9）", value="789789", max_chars=6
    )
    if st.button("起卦", type="primary", use_container_width=True):
        if len(lines) == 6 and set(lines) <= set("6789"):
            result = format_details(ichingshifa.Iching().mget_bookgua_details(lines))
        else:
            st.error("请输入 6 位数字，每爻为 6/7/8/9")

if result:
    st.text(result)
