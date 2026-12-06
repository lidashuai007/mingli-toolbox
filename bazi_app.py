#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""八字命理排盘 · 离线版（调用本地 bazi.py，无 AI、无联网）。"""

import os
import re
import subprocess
import sys

import streamlit as st

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BAZI_DIR = os.path.join(BASE_DIR, "bazi")
BAZI_SCRIPT = os.path.join(BAZI_DIR, "bazi.py")


st.set_page_config(page_title="八字命理排盘 · 离线版", layout="wide")
st.title("八字命理排盘 · 离线版")
st.caption("四柱八字 · 五行 · 大运 · 神煞，纯本地运行")

col1, col2 = st.columns(2)
with col1:
    cal = st.radio("历法", ["公历", "农历"], horizontal=True)
    d = st.date_input("出生日期")
with col2:
    gender = st.radio("性别", ["男", "女"], horizontal=True)
    h = st.number_input("出生时辰（0–23 点）", 0, 23, 12)
    simple = st.checkbox("简化排盘", value=True)

leap = False
if cal == "农历":
    leap = st.checkbox("是闰月")

if st.button("开始排盘", type="primary", use_container_width=True):
    args = [sys.executable, BAZI_SCRIPT]
    if cal == "公历":
        args.append("-g")
    if simple:
        args.append("-s")
    if gender == "女":
        args.append("-n")
    if cal == "农历" and leap:
        args.append("-r")
    args += [str(d.year), str(d.month), str(d.day), str(h)]

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"

    try:
        proc = subprocess.run(
            args,
            cwd=BAZI_DIR,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        out = re.sub(r"\x1b\[[0-9;]*m", "", proc.stdout or "")
        if proc.stderr and proc.stderr.strip():
            st.warning(proc.stderr.strip())
        if out.strip():
            st.text(out)
        else:
            st.info("没有输出。")
    except Exception as exc:
        st.error(f"排盘出错：{exc}")
