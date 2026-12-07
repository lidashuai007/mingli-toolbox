#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命理工具箱 · 本地离线统一入口

功能：八字排盘 / 周易占卜 / 紫微斗数 / 生肖命理
依赖：streamlit、lunar_python、iztro(node)、ichingshifa(纯本地)
"""

import datetime
import hashlib
import json
import os
import subprocess
import sys
import threading
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE_DIR, "src"))
sys.path.insert(0, os.path.join(BASE_DIR, "bazi"))
sys.path.insert(0, BASE_DIR)

import streamlit as st
import pandas as pd
from lunar_python import LunarYear

from ichingshifa import ichingshifa
from data_kb import (
    SHISHEN,
    WUXING,
    TIANGAN,
    DIZHI,
    NAYIN,
    ZIWEI_STAR,
    SIHUA,
    PALACE_MEANING,
    SHENGXIAO,
    SHENGXIAO_FULL,
    GUA64,
    SOURCES,
    STRENGTH_LEVELS,
    XISHEN_RULES,
    SHEN_SHA,
    GEJU,
    SHISHEN_EVENT,
    KANGXI_STROKES,
    ZIWEI_BRIGHTNESS,
    GROUP_OF_ZHI,
    ZHI_CHONG,
    TIMEZONE_OFFSETS,
)
from datas import shengxiaos, zhi_atts
import db
from city_coords import CITY_LON, PROVINCE_LON, REGION_TREE
from mingli_core import resolve_birth_datetime
import schools
from ai_layer import (
    stream_chat,
    stream_bazi_reading,
    stream_ziwei_reading,
    _ollama_status,
    _ollama_models,
    _ollama_latency_ms,
    selected_model_status,
)
from ziwei_render import (
    ziwei_html,
    ziwei_export_html,
    ziwei_yearly_grid_html,
    trine_opposite,
    decadal_branch_for_age,
    decadal_list_rows,
    ZIWEI_SHA,
    ZIWEI_JI,
)
from shengxiao_render import zodiac_export_html, zodiac_relation_matrix_html
import report_utils
import profile_export
import ziwei_analysis
import prefs
import bazi_export
import classics_export
import culture_ui
import daily_fortune
from version import ENGINE_VERSION, SCHEMA_VERSION
from name_rules import (
    WUGE_LUCK_MEANING,
    analyze_name,
    name_combination_suggestions,
    name_distribution,
    name_suggestions,
    wuge_luck,
)


def _ai_now():
    return datetime.datetime.now().strftime("%H:%M:%S")


def _ai_status_caption():
    status = selected_model_status()
    if status["ollama_connected"] and status["local_model"]:
        return (
            f"当前本地模型：{status['local_model']}　·　超时 {status['timeout_seconds']} 秒"
            "（可用环境变量 OLLAMA_TIMEOUT_SECONDS 调整）。"
            "点「重新生成」会绕过旧缓存，强制重新调用模型。"
        )
    return "本地模型未连接；生成会等待 Ollama，请确认服务已启动。"


AI_DEPTH_TOKENS = {
    "⚡ 快速": 700,
    "☕ 标准": 1600,
    "📚 详细": 2600,
}


def _ai_depth_tokens():
    """根据侧边栏选择的生成深度返回最大输出 token 数。"""
    depth = st.session_state.get("ai_depth", "☕ 标准")
    return AI_DEPTH_TOKENS.get(depth, 1600)


def _start_ai_job(kind, gen_factory, messages_key, fallback, append=False):
    """在后台线程中启动一次 AI 生成，进度与取消状态写入 st.session_state["ai_job"]。"""
    state = {
        "cancel": threading.Event(),
        "text": "",
        "done": False,
        "error": None,
        "started_at": time.time(),
        "elapsed_seconds": None,
    }
    st.session_state["ai_job"] = {
        "kind": kind,
        "messages_key": messages_key,
        "fallback": fallback,
        "append": append,
        "state": state,
    }

    def worker():
        parts = []
        try:
            for piece in gen_factory(state["cancel"]):
                if state["cancel"].is_set():
                    break
                parts.append(piece)
                state["text"] = "".join(parts)
            if state["cancel"].is_set():
                parts.append("\n\n〔已取消，未生成完整内容〕")
            state["text"] = "".join(parts)
            state["elapsed_seconds"] = round(time.time() - state["started_at"], 1)
            state["done"] = True
        except Exception as exc:  # noqa: BLE001
            state["error"] = str(exc)
            state["elapsed_seconds"] = round(time.time() - state["started_at"], 1)
            state["done"] = True

    threading.Thread(target=worker, daemon=True).start()
    st.rerun()


def _finalize_ai_job(job):
    """把后台生成结果写回对应消息列表，并清空任务。"""
    state = job.get("state", {})
    if state.get("error"):
        text = (job.get("fallback") or "") + (
            f"\n\n（AI 暂不可用，已展示本地解读。原因：{state['error']}）"
        )
    else:
        text = state.get("text") or ""
    new_message = {
        "role": "assistant",
        "content": text,
        "time": _ai_now(),
        "elapsed_seconds": state.get("elapsed_seconds"),
        "chars": len(text),
    }
    if job.get("append"):
        messages = st.session_state.get(job["messages_key"], [])
        if not isinstance(messages, list):
            messages = []
        st.session_state[job["messages_key"]] = messages + [new_message]
    else:
        st.session_state[job["messages_key"]] = [new_message]
    st.session_state.pop("ai_job", None)
    st.rerun(scope="app")


@st.fragment(run_every="0.6s")
def _ai_job_fragment():
    """轮询后台 AI 任务：显示生成进度、提供停止按钮，完成后写入结果。"""
    job = st.session_state.get("ai_job")
    if not job:
        return
    state = job.get("state", {})
    if state.get("done") or state.get("error"):
        _finalize_ai_job(job)
        return
    with st.status("🤖 AI 正在生成……（首次加载模型会较慢）", expanded=True):
        text = state.get("text") or ""
        st.write(text or "正在等待首个字……")
        elapsed = time.time() - state.get("started_at", time.time())
        st.caption(f"已生成 {len(text)} 字 · 已用 {elapsed:.1f} 秒 · 可点下方停止。")
    if st.button("⏹ 停止生成", key="stop_ai_job"):
        state["cancel"].set()
        st.rerun(scope="app")


def _ai_grounding_keywords(module):
    """按已计算结果提炼可溯源关键词，供 AI 回答下方附注本地古籍。"""
    keywords = []
    if module == "bazi":
        rp = st.session_state.get("rp_bazi") or {}
        for stem, branch in rp.get("pairs", []):
            keywords.extend([stem, branch, GAN_WUXING.get(stem, ""), ZHI_WUXING.get(branch, "")])
        keywords.extend(rp.get("xishen", {}).get("favorite_list", []))
        keywords.append(rp.get("geju", {}).get("name", ""))
        keywords.extend(item.get("name", "") for item in rp.get("shensha", [])[:3])
    elif module == "ziwei":
        rp = st.session_state.get("rp_ziwei") or {}
        keywords.extend([rp.get("fiveElementsClass", ""), rp.get("soul", ""), rp.get("body", "")])
        for palace in rp.get("palaces", []):
            if palace.get("name") in ("命宫", "身宫"):
                keywords.extend(s.get("name", "") for s in palace.get("majorStars", []))
        for text in collect_mutagen(rp):
            keywords.append(text.split("（", 1)[0])
    elif module == "name":
        rp = st.session_state.get("rp_name") or {}
        for row in rp.get("analysis", {}).get("rows", []):
            keywords.extend([row.get("字", ""), row.get("五行", ""), row.get("部首", "")])
    seen = set()
    cleaned = []
    for kw in keywords:
        kw = (kw or "").strip()
        if kw and kw not in seen and 1 <= len(kw) <= 4:
            seen.add(kw)
            cleaned.append(kw)
    return cleaned


def _ai_grounding_block(module):
    """在 AI 回答下方展示本地古籍原文佐证，标注书名·章节与命中上下文。"""
    terms = _ai_grounding_keywords(module)
    blocks = []
    for kw in terms[:5]:
        try:
            ranked = db.rank_classic_hits(db.search_classics(kw, context_chars=60))
        except Exception:
            continue
        if ranked:
            blocks.append((kw, ranked[:2]))
    if not blocks:
        return
    module_label = {"bazi": "八字", "ziwei": "紫微", "name": "姓名"}.get(module, module)
    with st.expander(f"📚 本地古籍佐证（{module_label}）", expanded=False):
        st.caption("按命盘关键术语自动检索本地古籍；原文只作佐证，不等同于 AI 结论。")
        for kw, ranked in blocks:
            st.markdown(f"**{kw}**")
            for entry in ranked:
                for item in entry["items"][:2]:
                    st.markdown(f"- 《{entry['book']}》·{item['title']}：{item['snippet']}")


def _render_ai_messages(messages, module=None, fingerprint=None):
    """统一渲染 AI 消息；助手消息带生成字数与耗时，并按需持久化。"""
    if module and fingerprint:
        if messages:
            db.save_ai_messages(module, fingerprint, messages)
        else:
            db.clear_ai_messages(module, fingerprint)
    for msg in messages or []:
        with st.chat_message(msg.get("role", "assistant")):
            st.markdown(msg.get("content", ""))
            if msg.get("role", "assistant") == "assistant":
                st.caption("⚠️ AI 生成内容，仅供参考，不作为决策依据。")
            if msg.get("elapsed_seconds") is not None:
                st.caption(
                    f"本次生成 {msg.get('chars', 0)} 字 · 耗时 {msg['elapsed_seconds']} 秒"
                )
    if module in ("bazi", "ziwei", "name") and messages:
        _ai_grounding_block(module)


# ---------------------------------------------------------------------------
# 基础五行 / 生肖数据
# ---------------------------------------------------------------------------

GAN_WUXING = {
    "甲": "木", "乙": "木", "丙": "火", "丁": "火", "戊": "土",
    "己": "土", "庚": "金", "辛": "金", "壬": "水", "癸": "水",
}
ZHI_WUXING = {
    "子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土", "巳": "火",
    "午": "火", "未": "土", "申": "金", "酉": "金", "戌": "土", "亥": "水",
}
ZHI_HIDE = {
    "子": ["癸"], "丑": ["己", "癸", "辛"], "寅": ["甲", "丙", "戊"],
    "卯": ["乙"], "辰": ["戊", "乙", "癸"], "巳": ["丙", "戊", "庚"],
    "午": ["丁", "己"], "未": ["己", "丁", "乙"], "申": ["庚", "壬", "戊"],
    "酉": ["辛"], "戌": ["戊", "辛", "丁"], "亥": ["壬", "甲"],
}
ZHI_ANIMAL = {
    "子": "鼠", "丑": "牛", "寅": "虎", "卯": "兔", "辰": "龙", "巳": "蛇",
    "午": "马", "未": "羊", "申": "猴", "酉": "鸡", "戌": "狗", "亥": "猪",
}
WX_COLOR = {
    "木": "#2f7d63", "火": "#c0392b", "土": "#b07d2b",
    "金": "#b8860b", "水": "#2b6cb0",
}
WX_ORDER = ["木", "火", "土", "金", "水"]

GAN_YINYANG = {
    "甲": "阳", "乙": "阴", "丙": "阳", "丁": "阴", "戊": "阳",
    "己": "阴", "庚": "阳", "辛": "阴", "壬": "阳", "癸": "阴",
}

WX_SHENG = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
WX_KE = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}

ZHI_ORDER = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
DISHI_STATES = ["长生", "沐浴", "冠带", "临官", "帝旺", "衰", "病", "死", "墓", "绝", "胎", "养"]
DISHI_START = {
    "甲": "亥", "乙": "午", "丙": "寅", "丁": "酉", "戊": "寅",
    "己": "酉", "庚": "巳", "辛": "子", "壬": "申", "癸": "卯",
}
DISHI_REVERSE = {"乙", "丁", "己", "辛", "癸"}

DISHI_MEANING = {
    "长生": "生机初现，适合起步、学习、布局",
    "沐浴": "情绪多变，注意桃花、口舌、是非",
    "冠带": "渐入佳境，适合展现才干、争取机会",
    "临官": "事业稳定上升，适合积极进取、担责",
    "帝旺": "走到顶峰，宜乘势而为，但防物极必反",
    "衰": "由盛转平，宜守成、稳健经营",
    "病": "状态偏低，适合休养、调整、蓄力",
    "死": "低谷停滞，宜静不宜动，减少冒险",
    "墓": "收藏内敛，适合积累、沉淀、暗中准备",
    "绝": "旧事告一段落，适合断舍离、重新规划",
    "胎": "暗中酝酿，宜耐心等待时机",
    "养": "慢慢恢复，宜养精蓄锐、恢复元气",
}

WX_REL_MEANING = {
    "比和": "同类相助，也代表竞争，主要靠自身实力",
    "我生·泄气": "才华外泄、付出较多，注意劳逸结合",
    "生我·得助": "易得长辈、贵人助力，适合学习进修",
    "我克·任事": "利求财、任事、主动进取",
    "克我·压力": "压力与磨砺并存，宜守规矩、防小人",
}

WUXING_GUIDE = {
    "木": {
        "颜色": "绿、青",
        "方位": "东方",
        "数字": "3、8",
        "行业": "文教、林业、纺织、医药、出版、园艺",
        "季节": "春季",
        "趋": "多近草木水边、读书进修、早睡早起，往东方或绿化好的环境发展。",
        "避": "少熬夜伤肝，避免长期压抑；少久处金属肃杀、干燥之地。",
    },
    "火": {
        "颜色": "红、紫、橙",
        "方位": "南方",
        "数字": "2、7",
        "行业": "能源、餐饮、传媒、电子、照明、美业",
        "季节": "夏季",
        "趋": "多社交表达、展现才华，靠近明亮热络环境，往南方或热闹之地发展。",
        "避": "忌急躁上火，少熬夜与暴怒，注意心血管与用眼。",
    },
    "土": {
        "颜色": "黄、棕、米",
        "方位": "中央、东北、西南",
        "数字": "5、10",
        "行业": "地产、农业、建筑、仓储、餐饮、咨询",
        "季节": "四季交季（辰戌丑未月）",
        "趋": "重稳扎稳打、守信积累，宜居中或向西南、东北发展。",
        "避": "少久坐不动，注意脾胃消化，避免过度操劳积压。",
    },
    "金": {
        "颜色": "白、金、银",
        "方位": "西方",
        "数字": "4、9",
        "行业": "金融、机械、五金、法律、汽车、医疗",
        "季节": "秋季",
        "趋": "重规则纪律、果断决策，往西方或制度规范行业进取。",
        "避": "少与人争执动气，注意呼吸道与筋骨，避免锋芒过露。",
    },
    "水": {
        "颜色": "蓝、黑、灰",
        "方位": "北方",
        "数字": "1、6",
        "行业": "物流、贸易、旅游、信息、传媒、水产",
        "季节": "冬季",
        "趋": "多流动学习、灵活变通，往北方或近水环境发展。",
        "避": "注意肾脏泌尿与寒湿，忌久居阴冷、作息紊乱。",
    },
}

YAO_POS = ["初爻", "二爻", "三爻", "四爻", "五爻", "上爻"]
YAO_OPTIONS = ["老陰", "少陽", "少陰", "老陽"]
YAO_CODE = {"老陰": "6", "少陽": "7", "少陰": "8", "老陽": "9"}


# ---------------------------------------------------------------------------
# 全局主题
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="命理工具箱 · 八字 · 周易 · 紫微 · 生肖",
    page_icon="☯️",
    layout="wide",
    initial_sidebar_state="expanded",
)
THEME_CSS = """
<style>
:root {
    --paper: #faf5ea;
    --paper-deep: #f4ecdb;
    --ink: #2f2a22;
    --cinnabar: #b03a2e;
    --gold: #c9a227;
    --line: rgba(176,58,46,0.16);
    --muted: #8a7b63;
}
.stApp {
    background:
        radial-gradient(1100px 520px at 12% -6%, rgba(184,134,11,0.10), transparent 55%),
        radial-gradient(900px 520px at 100% 0%, rgba(176,58,46,0.06), transparent 55%),
        linear-gradient(180deg, #faf5ea 0%, #f4ecdb 55%, #efe5d2 100%);
    color: #2f2a22;
}
[data-testid="stSidebar"] {
    background: rgba(255,253,247,0.55);
    border-right: 1px solid rgba(176,58,46,0.14);
}
h1, h2, h3, h4 {
    color: #3a2f22;
    letter-spacing: 1px;
}
.stTabs [data-baseweb="tab-list"] {
    gap: 8px;
}
.stTabs [data-baseweb="tab"] {
    height: 46px;
    border-radius: 10px 10px 0 0;
    color: #7a7060;
    letter-spacing: 2px;
}
.stTabs [aria-selected="true"] {
    color: #b03a2e;
    background: rgba(255,253,247,0.7);
}
div[data-testid="stMetric"] {
    background: #fffdf7;
    border: 1px solid rgba(176,58,46,0.16);
    border-radius: 14px;
    padding: 14px 16px;
}
div[data-testid="stMetricValue"] {
    color: #2f2a22;
}

/* 四柱卡片 */
.pillar-row {
    display: flex;
    gap: 12px;
    flex-wrap: wrap;
    margin: 4px 0 6px;
}
.pillar-card {
    flex: 1 1 180px;
    min-width: 170px;
    background:
        radial-gradient(120% 100% at 50% 0%, rgba(184,134,11,0.07), transparent 60%),
        #fffdf7;
    border: 1px solid rgba(176,58,46,0.16);
    border-radius: 16px;
    padding: 16px 14px;
    text-align: center;
    position: relative;
}
.pillar-title {
    font-size: 13px;
    color: #8a7b63;
    letter-spacing: 3px;
}
.pillar-shishen {
    position: absolute;
    top: 12px;
    right: 12px;
    font-size: 12px;
    color: #b03a2e;
    border: 1px solid rgba(176,58,46,0.4);
    border-radius: 20px;
    padding: 1px 9px;
}
.pillar-gan {
    font-size: 52px;
    font-weight: 700;
    line-height: 1.1;
    margin: 6px 0 2px;
    font-family: "SimSun", "Songti SC", "Noto Serif SC", "Source Han Serif SC", serif;
    text-shadow: 0 0 14px rgba(176,58,46,0.06);
}
.pillar-zhi {
    font-size: 40px;
    font-weight: 500;
    line-height: 1.1;
    font-family: "SimSun", "Songti SC", "Noto Serif SC", "Source Han Serif SC", serif;
    text-shadow: 0 0 14px rgba(176,58,46,0.06);
}
.pillar-meta {
    font-size: 12px;
    color: #7a7060;
    margin-top: 6px;
    line-height: 1.6;
}
.hide-gan {
    display: inline-block;
    color: #5c5240;
    border: 1px solid rgba(0,0,0,0.10);
    border-radius: 6px;
    padding: 0 5px;
    margin: 0 1px;
    font-size: 12px;
}

/* 四柱罗盘 */
.luopan {
    display: grid;
    grid-template-columns: 1fr 1fr 1fr;
    grid-template-rows: auto auto auto;
    gap: 12px;
    align-items: stretch;
    justify-items: stretch;
    margin: 6px 0 8px;
}
.lp-top { grid-column: 2; grid-row: 1; }
.lp-right { grid-column: 3; grid-row: 2; }
.lp-center { grid-column: 2; grid-row: 2; }
.lp-bottom { grid-column: 2; grid-row: 3; }
.lp-left { grid-column: 1; grid-row: 2; }
.lp-cell {
    background:
        radial-gradient(120% 100% at 50% 0%, rgba(184,134,11,0.07), transparent 60%),
        #fffdf7;
    border: 1px solid rgba(176,58,46,0.16);
    border-radius: 16px;
    padding: 14px 12px;
    text-align: center;
    position: relative;
    min-width: 0;
}
.lp-cell .pillar-gan { font-size: 40px; }
.lp-cell .pillar-zhi { font-size: 30px; }
.lp-center {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    background:
        radial-gradient(70% 70% at 50% 50%, rgba(184,134,11,0.18), transparent 70%),
        #fffdf7;
    border: 1px solid rgba(201,162,39,0.45);
    border-radius: 50%;
    aspect-ratio: 1 / 1;
    min-height: 120px;
    box-shadow: 0 0 0 4px rgba(201,162,39,0.10), 0 8px 22px rgba(120,90,40,0.12);
}
.lp-center-cap { color: #8a7b63; font-size: 12px; letter-spacing: 2px; }
.lp-center-gan {
    font-size: 46px;
    font-weight: 700;
    line-height: 1.1;
    font-family: "SimSun","Songti SC","Noto Serif SC","Source Han Serif SC",serif;
}
.lp-center-ming { color: #8a6d1f; font-size: 12px; margin-top: 4px; }

/* 五行条 */
.wx-row {
    display: flex;
    align-items: center;
    gap: 12px;
    margin: 8px 0;
}
.wx-label {
    width: 22px;
    font-weight: 700;
    font-size: 18px;
}
.wx-track {
    flex: 1;
    height: 14px;
    background: rgba(0,0,0,0.06);
    border-radius: 20px;
    overflow: hidden;
}
.wx-fill {
    height: 100%;
    border-radius: 20px;
    box-shadow: 0 0 10px rgba(0,0,0,0.08);
}
.wx-num {
    width: 26px;
    color: #5c5240;
    text-align: right;
}

/* 卦象 */
.hex-wrap {
    background:
        radial-gradient(80% 100% at 50% 0%, rgba(184,134,11,0.08), transparent 60%),
        #fffdf7;
    border: 1px solid rgba(176,58,46,0.16);
    border-radius: 16px;
    padding: 18px 22px;
}
.hex-row {
    display: flex;
    align-items: center;
    gap: 14px;
    margin: 7px 0;
}
.hex-pos {
    width: 44px;
    color: #8a7b63;
    font-size: 12px;
    text-align: right;
    letter-spacing: 1px;
}
.yao {
    flex: 1;
    display: flex;
    align-items: center;
    gap: 12px;
    height: 12px;
    position: relative;
}
.yao .seg {
    height: 4px;
    background: #c9a227;
    border-radius: 2px;
    flex: 1;
    box-shadow: 0 0 8px rgba(201,162,39,0.25);
}
.yao.yin .seg {
    flex: 0 0 42%;
}
.yao .gap {
    flex: 0 0 16%;
}
.yao .moving {
    color: #b03a2e;
    font-weight: 700;
    font-size: 18px;
    margin-left: 6px;
}
.hex-name {
    text-align: center;
    font-size: 20px;
    color: #b03a2e;
    letter-spacing: 4px;
    margin-top: 12px;
}

/* 紫微盘 */
.ziwei-grid {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 10px;
}
.zw-cell {
    background: #fffdf7;
    border: 1px solid rgba(176,58,46,0.16);
    border-radius: 14px;
    padding: 11px 12px;
    min-height: 138px;
    position: relative;
}
.zw-cell.mutagen-hit {
    border-color: rgba(214,69,69,0.65);
    border-style: dashed;
    box-shadow: 0 0 0 1px rgba(214,69,69,0.28), 0 0 18px rgba(214,69,69,0.12);
}
.zw-cell.origin {
    border-color: #b8860b;
    box-shadow: 0 0 0 1px rgba(184,134,11,0.30), 0 0 20px rgba(184,134,11,0.12);
}
.zw-cell.body {
    border-color: #2f7d63;
    box-shadow: 0 0 0 1px rgba(47,125,99,0.30), 0 0 20px rgba(47,125,99,0.12);
}
.zw-cell.selected {
    border-color: #b8860b;
    background: rgba(184,134,11,0.10);
    box-shadow: 0 0 0 1px rgba(184,134,11,0.45), 0 0 26px rgba(184,134,11,0.22);
}
.zw-cell.trine {
    border-color: rgba(59,130,196,0.55);
    box-shadow: 0 0 0 1px rgba(59,130,196,0.30), 0 0 16px rgba(59,130,196,0.12);
}
.zw-cell.decadal {
    border-color: rgba(122,89,168,0.60);
    box-shadow: 0 0 0 1px rgba(122,89,168,0.30), 0 0 16px rgba(122,89,168,0.14);
}
.zw-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 7px;
}
.zw-name {
    color: #3a2f22;
    font-weight: 700;
    letter-spacing: 2px;
}
.zw-gz {
    color: #8a7b63;
    font-size: 12px;
}
.zw-badge {
    font-size: 10px;
    border-radius: 10px;
    padding: 0 6px;
    margin-left: 4px;
    border: 1px solid;
}
.zw-stars {
    min-height: 34px;
}
.star {
    display: inline-block;
    margin: 1px 3px 1px 0;
    font-size: 13px;
}
.mutagen {
    font-size: 10px;
    margin-left: 2px;
    padding: 0 3px;
    border-radius: 8px;
    color: #0b0e14;
}
.zw-minor {
    color: #7a7060;
    font-size: 11px;
    margin-top: 4px;
    line-height: 1.5;
}
.zw-decadal {
    position: absolute;
    right: 12px;
    bottom: 9px;
    color: #b8860b;
    font-size: 11px;
}
.zw-center {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    background:
        radial-gradient(70% 70% at 50% 50%, rgba(184,134,11,0.10), transparent 70%),
        rgba(255,253,247,0.6);
    border: 1px solid rgba(176,58,46,0.12);
    border-radius: 14px;
    min-height: 138px;
    color: #8a7b63;
}
.zw-center .taiji {
    font-size: 30px;
}
.zw-center .cap {
    font-size: 12px;
    letter-spacing: 4px;
    margin-top: 6px;
}

/* 通用 */
.mystic-card {
    background: #fffdf7;
    border: 1px solid rgba(176,58,46,0.16);
    border-radius: 16px;
    padding: 16px 18px;
}
.mystic-card h4 {
    margin-top: 0;
}
.chip {
    display: inline-block;
    border: 1px solid rgba(184,134,11,0.35);
    color: #8a6d1f;
    border-radius: 20px;
    padding: 4px 14px;
    margin: 3px 4px 3px 0;
    font-size: 13px;
}
.rel-good {
    color: #2f7d63;
}
.rel-bad {
    color: #b03a2e;
}

/* 大运时间线 */
.dayun-timeline { position:relative; margin:12px 0 4px; padding-left:28px; }
.dayun-timeline::before { content:""; position:absolute; left:11px; top:6px; bottom:6px; width:2px; background:linear-gradient(180deg, #c9a227, #b03a2e); opacity:.45; border-radius:2px; }
.dayun-node { position:relative; margin-bottom:12px; }
.dayun-dot { position:absolute; left:-28px; top:14px; width:14px; height:14px; border-radius:50%; background:#b03a2e; border:3px solid #fffdf7; box-shadow:0 0 0 1px rgba(176,58,46,.3); }
.dayun-card { background:#fffdf7; border:1px solid rgba(176,58,46,.16); border-radius:12px; padding:12px 14px; }
.dayun-head { display:flex; justify-content:space-between; align-items:baseline; gap:8px; }
.dayun-gz { font-size:22px; font-weight:700; color:#3a2f22; letter-spacing:2px; }
.dayun-meta { color:#8a7b63; font-size:12px; }
.dayun-text { color:#5c5240; font-size:13px; margin-top:8px; line-height:1.6; }
.liunian-list { margin-top:10px; border-top:1px dashed rgba(176,58,46,.18); padding-top:8px; }
.liunian-list summary { color:#b03a2e; font-size:12px; cursor:pointer; }
.liunian-item { display:flex; gap:8px; font-size:12px; color:#7a7060; padding:2px 0; }
.liunian-item b { color:#3a2f22; min-width:110px; }
.dayun-cite { margin:8px 0 0; padding:6px 10px; background:rgba(184,134,11,0.06); border-left:3px solid #c9a227; border-radius:6px; color:#6b5d3f; font-size:12px; line-height:1.6; }
.dayun-cite b { color:#8a6d1f; }

/* 生肖关系矩阵 */
.sx-matrix { width:100%; border-collapse:separate; border-spacing:2px; margin-top:10px; }
.sx-matrix th, .sx-matrix td { border:1px solid rgba(176,58,46,.12); border-radius:6px; padding:6px 4px; text-align:center; font-size:11px; background:#fffdf7; }
.sx-matrix th.axis { background:rgba(184,134,11,.08); color:#8a6d1f; font-weight:700; white-space:nowrap; }
.sx-matrix td.self { background:#f3ead4; color:#3a2f22; font-weight:700; }
.sx-matrix td.current { outline:2px solid rgba(176,58,46,.35); }

/* 顶部状态栏 */
.status-strip {
    display:flex;
    flex-wrap:wrap;
    gap:8px;
    justify-content:center;
    align-items:center;
    margin:0 0 16px;
}
.status-pill {
    display:inline-flex;
    align-items:center;
    gap:4px;
    background:rgba(255,253,247,.78);
    border:1px solid rgba(176,58,46,.14);
    color:#6b5d3f;
    border-radius:999px;
    padding:5px 12px;
    font-size:12px;
    letter-spacing:1px;
    white-space:nowrap;
}
.status-pill.status-ai {
    color:#2f7d63;
    border-color:rgba(47,125,99,.30);
    background:rgba(245,252,249,.85);
}

/* 首页总览模块卡片 */
.module-grid {
    display:grid;
    grid-template-columns:repeat(auto-fit,minmax(220px,1fr));
    gap:14px;
    margin:8px 0 16px;
}
.module-card {
    background:
        radial-gradient(120% 100% at 50% 0%, rgba(184,134,11,.08), transparent 60%),
        #fffdf7;
    border:1px solid rgba(176,58,46,.16);
    border-radius:18px;
    padding:18px 16px;
    transition:box-shadow .2s ease, transform .2s ease, border-color .2s ease;
}
.module-card:hover {
    border-color:rgba(176,58,46,.38);
    box-shadow:0 14px 32px rgba(120,90,40,.12);
    transform:translateY(-2px);
}
.module-icon {
    font-size:30px;
    line-height:1;
}
.module-name {
    margin:10px 0 6px;
    font-size:17px;
    font-weight:700;
    color:#3a2f22;
    letter-spacing:2px;
}
.module-desc {
    color:#7a7060;
    font-size:12px;
    line-height:1.6;
}

/* 吸顶页签，切换更顺手 */
.stTabs [data-baseweb="tab-list"] {
    position:sticky;
    top:0;
    z-index:30;
    gap:6px;
    padding:5px;
    margin-bottom:10px;
    border:1px solid rgba(176,58,46,.12);
    border-radius:16px;
    background:rgba(250,245,234,.92);
    backdrop-filter:blur(10px);
}

/* 卡片悬浮层次 */
.mystic-card, .pillar-card, .hex-wrap, .zw-cell, .dayun-card {
    transition:box-shadow .2s ease, border-color .2s ease;
}
.mystic-card:hover, .pillar-card:hover, .hex-wrap:hover {
    border-color:rgba(176,58,46,.30);
    box-shadow:0 12px 30px rgba(120,90,40,.10);
}

/* 按钮统一宣纸质感 */
.stButton > button,
.stDownloadButton > button,
div[data-testid="stFormSubmitButton"] button {
    border-radius:12px !important;
    border:1px solid rgba(176,58,46,.16) !important;
    background:linear-gradient(180deg,#fffdf7,#f3ead4) !important;
    color:#3a2f22 !important;
    font-weight:600;
    letter-spacing:1px;
    transition:all .18s ease;
}
.stButton > button:hover,
.stDownloadButton > button:hover,
div[data-testid="stFormSubmitButton"] button:hover {
    border-color:rgba(176,58,46,.45) !important;
    box-shadow:0 8px 18px rgba(176,58,46,.12);
    transform:translateY(-1px);
}
button[kind="primary"],
.stButton > button[kind="primary"],
div[data-testid="stFormSubmitButton"] button[kind="primary"] {
    border:none !important;
    background:linear-gradient(135deg,#b03a2e,#c9a227) !important;
    color:#fff !important;
    box-shadow:0 8px 20px rgba(176,58,46,.18);
}
button[kind="primary"]:hover,
.stButton > button[kind="primary"]:hover,
div[data-testid="stFormSubmitButton"] button[kind="primary"]:hover {
    box-shadow:0 12px 26px rgba(176,58,46,.28);
    transform:translateY(-1px);
}

/* 折叠卡与表格更柔和 */
[data-testid="stExpander"] details {
    background:rgba(255,253,247,.72);
    border:1px solid rgba(176,58,46,.12);
    border-radius:14px;
    padding:2px 10px;
    margin:6px 0;
}
[data-testid="stExpander"] summary {
    color:#8a6d1f;
    letter-spacing:1px;
}
[data-testid="stDataFrame"] {
    border:1px solid rgba(176,58,46,.14);
    border-radius:12px;
    overflow:hidden;
}

/* 顶部主视觉 */
.hero-card {
    background:linear-gradient(135deg,rgba(255,253,247,.90),rgba(243,234,212,.74));
    border:1px solid rgba(176,58,46,.14);
    border-radius:24px;
    padding:22px 18px 16px;
    margin:2px 0 16px;
    text-align:center;
}
.hero-title {
    font-size:34px;
    font-weight:700;
    letter-spacing:6px;
    color:#3a2f22;
}
.hero-sub {
    color:#8a7b63;
    letter-spacing:2px;
    margin-top:6px;
}
.hero-seal {
    display:inline-flex;
    align-items:center;
    justify-content:center;
    width:54px;
    height:54px;
    margin:0 auto 8px;
    writing-mode:vertical-rl;
    text-orientation:upright;
    background:var(--cinnabar);
    color:#fff8ef;
    border-radius:10px;
    box-shadow:0 6px 14px rgba(176,58,46,.22);
    font-family:"SimSun","Songti SC","Noto Serif SC","Source Han Serif SC",serif;
    font-size:22px;
    letter-spacing:5px;
}
.hero-copy {
    margin-bottom:10px;
}
.hero-greeting {
    margin-top:10px;
    color:#6b5d3f;
    font-size:13px;
    letter-spacing:1px;
    line-height:1.8;
}
.hero-input {
    margin-top:8px;
    color:#8a6d1f;
    font-size:12px;
    letter-spacing:1px;
    line-height:1.7;
}
.hero-pillars {
    display:flex;
    gap:8px;
    justify-content:center;
    flex-wrap:wrap;
    margin-top:10px;
}
.hero-pillar {
    display:inline-flex;
    align-items:center;
    gap:4px;
    background:rgba(255,253,247,.82);
    border:1px solid rgba(176,58,46,.16);
    border-radius:12px;
    padding:5px 11px;
    box-shadow:0 2px 10px rgba(120,90,40,.07);
}
.hero-pillar em {
    font-style:normal;
    font-size:10px;
    color:#8a7b63;
    letter-spacing:1px;
}
.hero-pillar b {
    font-size:20px;
    line-height:1;
    font-family:"SimSun","Songti SC","Noto Serif SC","Source Han Serif SC",serif;
}
.hero-pillar b + b {
    font-size:17px;
}

/* 宣纸雅韵·精修 */
::selection {
    background: rgba(201,162,39,.28);
    color: #2f2a22;
}
mark {
    background: rgba(201,162,39,.30);
    color: #3a2f22;
    padding: 0 3px;
    border-radius: 4px;
    font-weight: 700;
}
::-webkit-scrollbar { width: 10px; height: 10px; }
::-webkit-scrollbar-track { background: #f4ecdb; }
::-webkit-scrollbar-thumb { background: rgba(176,58,46,.28); border-radius: 8px; }
::-webkit-scrollbar-thumb:hover { background: rgba(176,58,46,.45); }

h2, h3 {
    position: relative;
    padding-left: 14px;
}
h2::before, h3::before {
    content: "";
    position: absolute;
    left: 0;
    top: 0.28em;
    bottom: 0.24em;
    width: 5px;
    border-radius: 4px;
    background: linear-gradient(180deg, #b03a2e, #c9a227);
    box-shadow: 0 0 10px rgba(176,58,46,.25);
}
h4 {
    color: #6b5d3f;
    border-bottom: 1px dashed rgba(201,162,39,.35);
    padding-bottom: 6px;
}

.hero-card {
    position: relative;
    overflow: hidden;
}
.hero-card::before {
    content: "";
    position: absolute;
    inset: 8px;
    border: 1px solid rgba(201,162,39,.22);
    border-radius: 18px;
    pointer-events: none;
}
.hero-card::after {
    content: "";
    position: absolute;
    left: 18px; right: 18px; top: 0;
    height: 3px;
    background: linear-gradient(90deg, transparent, rgba(201,162,39,.55), #b03a2e, rgba(201,162,39,.55), transparent);
    border-radius: 3px;
}

[data-testid="stCaptionContainer"] p,
[data-testid="stMarkdownContainer"] p {
    line-height: 1.8;
}

.stTabs [aria-selected="true"] {
    box-shadow: inset 0 -3px 0 #b03a2e;
}

/* App 化功能导航：吸顶胶囊分段控件 */
.stMainBlockContainer > [data-testid="stVerticalBlock"] {
    width: 100% !important;
}
.st-key-_nav_seg {
    position: sticky;
    top: 60px;
    z-index: 24;
    width: 100% !important;
    max-width: 100% !important;
    background: rgba(250, 245, 234, 0.92);
    backdrop-filter: blur(12px);
    border: 1px solid rgba(176, 58, 46, 0.14);
    border-radius: 16px;
    padding: 5px;
    box-shadow: 0 10px 28px rgba(120, 90, 40, 0.10);
}
.st-key-_nav_seg .stButtonGroup,
.st-key-_nav_seg [role="radiogroup"] {
    width: 100% !important;
    max-width: 100% !important;
}
.st-key-_nav_seg [role="radiogroup"] {
    gap: 3px;
    flex-wrap: wrap;
}
.st-key-_nav_seg [role="radiogroup"] > label,
.st-key-_nav_seg [role="radiogroup"] > div {
    flex: 1 1 0;
    min-width: max-content;
}
.st-key-_nav_seg [role="radiogroup"] button[data-variant="segmented_control"] {
    width: 100%;
}
button[data-variant="segmented_control"] {
    border: none !important;
    background: transparent !important;
    color: var(--muted) !important;
    font-weight: 600;
    letter-spacing: 0;
    font-size: 12px;
    padding: 6px 9px !important;
    white-space: nowrap;
    transition: background 0.18s ease, color 0.18s ease, box-shadow 0.18s ease;
}
button[data-variant="segmented_control"]:hover {
    background: rgba(176, 58, 46, 0.08) !important;
    color: var(--cinnabar) !important;
}
button[data-variant="segmented_control"][aria-checked="true"] {
    background: linear-gradient(135deg, #b03a2e, #c9a227) !important;
    color: #fff !important;
    border-radius: 12px !important;
    box-shadow: 0 8px 18px rgba(176, 58, 46, 0.24);
}
button[data-variant="segmented_control"][aria-checked="true"] p,
button[data-variant="segmented_control"][aria-checked="true"] span {
    color: #fff !important;
}
.st-key-_nav_seg button[data-variant="segmented_control"] [data-testid="stMarkdownContainer"] p {
    font-size: 12px;
}
.st-key-_nav_seg button[data-variant="segmented_control"] [data-testid="stIconEmoji"] {
    font-size: 13px;
}

/* 窄屏自适应 */
@media (max-width: 768px) {
    .hero-card { padding:14px 10px 12px; border-radius:18px; }
    .hero-title { font-size:26px; letter-spacing:3px; }
    .hero-sub { letter-spacing:1px; }
    .module-grid { grid-template-columns:1fr; }
    .pillar-card { min-width:100%; }
    .stTabs [data-baseweb="tab"] { padding:0 8px; letter-spacing:0; }
    div[data-testid="stMetric"] { padding:10px 12px; }
    .st-key-_nav_seg {
        top: 60px;
        border-radius: 14px;
        padding: 4px;
    }
    .st-key-_nav_seg [role="radiogroup"] {
        flex-wrap: nowrap !important;
        overflow-x: auto;
        scrollbar-width: none;
    }
    .st-key-_nav_seg [role="radiogroup"]::-webkit-scrollbar {
        display: none;
    }
    .st-key-_nav_seg button[data-variant="segmented_control"] {
        flex: 0 0 auto;
    }
    button[data-variant="segmented_control"] {
        padding: 7px 10px !important;
        font-size: 12px;
        letter-spacing: 0;
    }
}
</style>
"""

DYNAMIC_CSS = """
<style>
/* 动态网页模式：流动背景 + 玻璃质感 + 微动效 */
.stApp {
    background:linear-gradient(-45deg,#fbf6ec,#f3e7d2,#eaf2f4,#f6e8dd);
    background-size:400% 400%;
    animation:mingli-gradient 18s ease infinite;
}
@keyframes mingli-gradient {
    0% { background-position:0% 50%; }
    50% { background-position:100% 50%; }
    100% { background-position:0% 50%; }
}
[data-testid="stSidebar"] {
    background:rgba(255,253,247,.55);
    backdrop-filter:blur(14px);
    border-right:1px solid rgba(176,58,46,.14);
}
.hero-card {
    position:relative;
    overflow:hidden;
    background:linear-gradient(135deg,rgba(255,253,247,.82),rgba(243,234,212,.72));
    border:1px solid rgba(176,58,46,.16);
    border-radius:24px;
    padding:22px 18px 16px;
    box-shadow:0 18px 40px rgba(120,90,40,.14);
    backdrop-filter:blur(12px);
}
.hero-card::after {
    content:"";
    position:absolute;
    left:18px; right:18px; top:0;
    height:3px;
    background:linear-gradient(90deg,transparent,rgba(201,162,39,.55),#b03a2e,rgba(201,162,39,.55),transparent);
    border-radius:3px;
}
.hero-seal {
    animation:mingli-seal 4s ease-in-out infinite;
    box-shadow:0 6px 20px rgba(176,58,46,.32), 0 0 0 4px rgba(255,253,247,.35);
}
@keyframes mingli-seal {
    0%,100% { transform:translateY(0) rotate(0deg); }
    50% { transform:translateY(-3px) rotate(-2deg); }
}
.module-card, .mystic-card, .pillar-card, .hex-wrap, .zw-cell, .dayun-card, .status-pill {
    backdrop-filter:blur(8px);
    background:rgba(255,253,247,.72);
    box-shadow:0 10px 26px rgba(120,90,40,.08);
    border-color:rgba(176,58,46,.14);
}
.module-card {
    transition:box-shadow .25s ease, transform .25s ease, border-color .25s ease;
}
.module-card:hover {
    border-color:rgba(176,58,46,.40);
    box-shadow:0 18px 40px rgba(120,90,40,.16);
    transform:translateY(-4px);
}
.stTabs [data-baseweb="tab-list"] {
    background:rgba(255,253,247,.70);
    backdrop-filter:blur(12px);
}
.stTabs [aria-selected="true"] {
    background:linear-gradient(135deg,#b03a2e,#c9a227) !important;
    color:#fff !important;
    border-radius:10px;
    box-shadow:0 8px 20px rgba(176,58,46,.22);
}
.stButton > button,
.stDownloadButton > button,
div[data-testid="stFormSubmitButton"] button {
    backdrop-filter:blur(6px);
}
[data-testid="stExpander"] details {
    backdrop-filter:blur(8px);
    background:rgba(255,253,247,.72);
}
.st-key-_nav_seg {
    background: rgba(255, 253, 247, 0.72);
    backdrop-filter: blur(14px);
    border-color: rgba(176, 58, 46, 0.16);
}
button[data-variant="segmented_control"][aria-checked="true"] {
    background: linear-gradient(135deg, #b03a2e, #c9a227) !important;
    color: #fff !important;
    border-radius: 12px !important;
    box-shadow: 0 10px 22px rgba(176, 58, 46, 0.28);
}
</style>
"""

st.markdown(THEME_CSS, unsafe_allow_html=True)


@st.cache_resource
def _ensure_db():
    db.init_db()


_ensure_db()
DB_STATS = db.stats()


# ---------------------------------------------------------------------------
# 渲染辅助
# ---------------------------------------------------------------------------

def pillar_card(title, gan, zhi, shishen, nayin, hide, dishi, xunkong):
    gcolor = WX_COLOR[GAN_WUXING[gan]]
    zcolor = WX_COLOR[ZHI_WUXING[zhi]]
    hide_html = "".join(f'<span class="hide-gan">{h}</span>' for h in hide)
    return f"""
    <div class="pillar-card">
        <div class="pillar-title">{title}</div>
        <div class="pillar-shishen">{shishen}</div>
        <div class="pillar-gan" style="color:{gcolor}">{gan}</div>
        <div class="pillar-zhi" style="color:{zcolor}">{zhi}</div>
        <div class="pillar-meta">藏干 {hide_html}</div>
        <div class="pillar-meta">纳音 · {nayin}</div>
        <div class="pillar-meta">长生 · {dishi}　旬空 · {xunkong}</div>
    </div>"""


def pillar_luopan(pillars, day_gan, ming_gong):
    """四柱罗盘：年/月/日/时四柱按上右下左排列，中心为日主与命宫。"""
    pos_map = {"年柱": "lp-top", "月柱": "lp-right", "日柱": "lp-bottom", "时柱": "lp-left"}
    cells = []
    for title, gan, zhi, shishen, nayin, hide, dishi, xunkong in pillars:
        gcolor = WX_COLOR[GAN_WUXING[gan]]
        zcolor = WX_COLOR[ZHI_WUXING[zhi]]
        hide_html = "".join(f'<span class="hide-gan">{h}</span>' for h in hide)
        cells.append(
            f'<div class="lp-cell {pos_map.get(title, "")}">'
            f'<div class="pillar-title">{title}</div>'
            f'<div class="pillar-shishen">{shishen}</div>'
            f'<div class="pillar-gan" style="color:{gcolor}">{gan}</div>'
            f'<div class="pillar-zhi" style="color:{zcolor}">{zhi}</div>'
            f'<div class="pillar-meta">藏干 {hide_html}</div>'
            f'<div class="pillar-meta">纳音 · {nayin}</div>'
            f'<div class="pillar-meta">长生 · {dishi}　旬空 · {xunkong}</div>'
            f'</div>'
        )
    day_color = WX_COLOR[GAN_WUXING[day_gan]]
    center = (
        f'<div class="lp-center">'
        f'<div class="lp-center-cap">日主</div>'
        f'<div class="lp-center-gan" style="color:{day_color}">{day_gan}</div>'
        f'<div class="lp-center-ming">命宫 {ming_gong}</div>'
        f'</div>'
    )
    return f'<div class="luopan">{"".join(cells)}{center}</div>'


def wuxing_bars(counts):
    total = max(sum(counts.values()), 1)
    rows = []
    for w in WX_ORDER:
        c = counts.get(w, 0)
        pct = int(round(c / total * 100))
        color = WX_COLOR[w]
        rows.append(
            f'<div class="wx-row">'
            f'<span class="wx-label" style="color:{color}">{w}</span>'
            f'<div class="wx-track"><div class="wx-fill" style="width:{pct}%;background:{color}"></div></div>'
            f'<span class="wx-num">{c}</span>'
            f'</div>'
        )
    return "".join(rows)


def wuxing_radar(counts):
    """五行能量雷达图（纯 SVG，离线）。五个轴按木火土金水排列。"""
    import math

    order = list(WX_ORDER)
    values = [counts.get(w, 0) for w in order]
    max_v = max(values) or 1
    cx, cy, r = 160.0, 132.0, 88.0
    angles = [-90 + i * 72 for i in range(5)]

    def pt(index, scale):
        rad = math.radians(angles[index])
        return (cx + r * scale * math.cos(rad), cy + r * scale * math.sin(rad))

    rings = []
    for level in (0.25, 0.5, 0.75, 1.0):
        points = " ".join(f"{pt(i, level)[0]:.1f},{pt(i, level)[1]:.1f}" for i in range(5))
        rings.append(
            f'<polygon points="{points}" fill="none" '
            f'stroke="rgba(176,58,46,0.16)" stroke-width="1"/>'
        )
    axes = []
    for i in range(5):
        x, y = pt(i, 1.0)
        axes.append(
            f'<line x1="{cx}" y1="{cy}" x2="{x:.1f}" y2="{y:.1f}" '
            f'stroke="rgba(176,58,46,0.22)" stroke-width="1"/>'
        )
    data_points = " ".join(f"{pt(i, values[i] / max_v)[0]:.1f},{pt(i, values[i] / max_v)[1]:.1f}" for i in range(5))
    labels = []
    for i in range(5):
        lx, ly = pt(i, 1.22)
        vx, vy = pt(i, 1.42)
        labels.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" dominant-baseline="middle" '
            f'fill="{WX_COLOR[order[i]]}" font-size="16" font-weight="700">{order[i]}</text>'
        )
        labels.append(
            f'<text x="{vx:.1f}" y="{vy:.1f}" text-anchor="middle" dominant-baseline="middle" '
            f'fill="#5c5240" font-size="12">{values[i]}</text>'
        )
    return (
        '<svg viewBox="0 0 320 300" xmlns="http://www.w3.org/2000/svg" '
        'style="width:100%;max-width:380px;display:block;margin:0 auto;">'
        + "".join(rings)
        + "".join(axes)
        + f'<polygon points="{data_points}" fill="rgba(176,58,46,0.20)" '
        f'stroke="#b03a2e" stroke-width="2" stroke-linejoin="round"/>'
        + "".join(labels)
        + "</svg>"
    )


def hex_html(code):
    rows = []
    for i in range(5, -1, -1):
        v = code[i]
        yin = v in ("6", "8")
        mark = "×" if v == "6" else ("○" if v == "9" else "")
        cls = "yin" if yin else "yang"
        bar = (
            '<span class="seg"></span><span class="gap"></span><span class="seg"></span>'
            if yin
            else '<span class="seg"></span>'
        )
        m = f'<span class="moving">{mark}</span>' if mark else ""
        rows.append(
            f'<div class="hex-row"><span class="hex-pos">{YAO_POS[i]}</span>'
            f'<div class="yao {cls}">{bar}{m}</div></div>'
        )
    return "".join(rows)


DOMAIN_BOOKS = {
    "八字": [
        "淵海子平",
        "滴天髓",
        "滴天髓闡微",
        "子平真詮",
        "窮通寶鑑",
        "三命通會",
        "神峰通考",
        "李虛中命書",
        "珞琭子三命消息賦注",
        "玉照定真經",
        "五行大義",
    ],
    "紫微": ["紫微斗數全書"],
    "周易": ["周易"],
    "姓名": ["說文解字", "康熙字典", "百家姓", "淵海子平"],
    "综合": ["太上感應篇"],
}


def build_citations(terms, domain):
    """按术语检索古书，返回 [(book, [(title, snippet, term), ...]), ...]。"""
    primary = DOMAIN_BOOKS.get(domain, [])
    by_book = {}
    seen = set()
    for term in terms:
        if not term:
            continue
        for row in db.search_classics(term, context_chars=80):
            snippet = row["snippet"]
            key = (row["book"], row["title"], snippet)
            if key in seen:
                continue
            seen.add(key)
            by_book.setdefault(row["book"], []).append((row["title"], snippet, row["term"]))

    def sort_key(item):
        book, entries = item
        if book in primary:
            return (0, primary.index(book), 0)
        return (1, 0, -len(entries))

    return sorted(by_book.items(), key=sort_key)


def render_citations(terms, domain):
    groups = build_citations(terms, domain)
    if not groups:
        return
    st.divider()
    st.subheader("📖 古籍佐证 · 原文引用")
    for book, entries in groups:
        with st.expander(f"《{book}》 · 命中 {len(entries)} 条", expanded=True):
            title_groups = {}
            for title, snippet, term in entries:
                title_groups.setdefault(title, []).append((snippet, term))
            for title, grouped in title_groups.items():
                st.markdown(f"**{title}**（{len(grouped)} 条）")
                for snippet, term in grouped:
                    st.markdown(f"- 《{book}》·{title}：{snippet}")
            copy_text = "\n".join(
                f"《{book}》·{title}：{snippet}"
                for title, grouped in title_groups.items()
                for snippet, _term in grouped
            )
            copy_id = "copy-cite-" + hashlib.md5(
                (domain + book).encode("utf-8")
            ).hexdigest()[:10]
            st.html(
                report_utils.copy_button_html(
                    copy_text,
                    label="📋 复制本页引用",
                    button_id=copy_id,
                ),
                unsafe_allow_javascript=True,
            )


def citation_html_for_term(term, domain, limit=1):
    groups = build_citations([term], domain)
    parts = []
    count = 0
    for book, entries in groups:
        for title, snippet, _term in entries:
            parts.append(f'<div class="dayun-cite"><b>《{book}》·{title}</b>：{snippet}</div>')
            count += 1
            if count >= limit:
                return "".join(parts)
    return "".join(parts)


def shishen_of(day_gan, other_gan):
    day_wx = GAN_WUXING[day_gan]
    other_wx = GAN_WUXING[other_gan]
    same_yy = GAN_YINYANG[day_gan] == GAN_YINYANG[other_gan]
    if other_wx == day_wx:
        return "比肩" if same_yy else "劫财"
    if WX_SHENG.get(day_wx) == other_wx:
        return "食神" if same_yy else "伤官"
    if WX_KE.get(day_wx) == other_wx:
        return "偏财" if same_yy else "正财"
    if WX_KE.get(other_wx) == day_wx:
        return "七杀" if same_yy else "正官"
    return "偏印" if same_yy else "正印"


def element_roles(day_wx):
    """返回日主五行的生克角色：印、比劫、食伤、财、官杀。"""
    sheng_wo = next(w for w in WX_ORDER if WX_SHENG.get(w) == day_wx)
    ke_wo = next(w for w in WX_ORDER if WX_KE.get(w) == day_wx)
    return {
        "印": sheng_wo,
        "比劫": day_wx,
        "食伤": WX_SHENG[day_wx],
        "财": WX_KE[day_wx],
        "官杀": ke_wo,
    }


HIDDEN_WEIGHTS = [1.0, 0.6, 0.3]


def zhi_hidden_weighted(zhi):
    return [(g, HIDDEN_WEIGHTS[i]) for i, g in enumerate(ZHI_HIDE.get(zhi, []))]


def analyze_strength(pairs, day_gan):
    """按 得令/得地/得势 估算日主强弱，返回等级、占比与白话说明。"""
    day_wx = GAN_WUXING[day_gan]
    roles = element_roles(day_wx)
    support = {roles["印"], roles["比劫"]}
    oppose = {roles["食伤"], roles["财"], roles["官杀"]}

    pos = 0.0
    neg = 0.0

    # 得势：日主自身 + 其余三干
    for idx, (gan, _zhi) in enumerate(pairs):
        wx = GAN_WUXING[gan]
        if idx == 2:
            pos += 1.0
            continue
        if wx in support:
            pos += 1.2
        else:
            neg += 1.2

    # 得地：四支主气 + 藏干
    for idx, (_gan, zhi) in enumerate(pairs):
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

    # 得令：月令权重最高
    month_zhi = pairs[1][1]
    month_wx = ZHI_WUXING[month_zhi]
    month_help = month_wx in support
    if month_help:
        pos += 2.0
    else:
        neg += 2.0

    # 日支为坐下，额外计一次
    day_zhi_wx = ZHI_WUXING[pairs[2][1]]
    day_help = day_zhi_wx in support
    if day_help:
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

    return {
        "level": level,
        "ratio": ratio,
        "pos": pos,
        "neg": neg,
        "support": sorted(support),
        "oppose": sorted(oppose),
        "month_zhi": month_zhi,
        "month_wx": month_wx,
        "month_help": month_help,
        "day_help": day_help,
    }


def derive_xishen(day_gan, ratio):
    """根据强弱取喜用神与忌神，弱则生扶，强则克泄耗，中和随旺衰倾向。"""
    day_wx = GAN_WUXING[day_gan]
    roles = element_roles(day_wx)
    weak = ratio < 0.5
    if weak:
        favorite = [roles["印"], roles["比劫"]]
        avoid = [roles["官杀"], roles["食伤"], roles["财"]]
        label = "身弱宜生扶"
        explain = (
            f"日主{day_gan}{day_wx}偏弱，喜「{roles['印']}（生我）、{roles['比劫']}（同我）」来扶身；"
            f"忌「{roles['官杀']}（克我）、{roles['食伤']}（我生）、{roles['财']}（我克）」过多克泄耗。"
        )
    else:
        favorite = [roles["官杀"], roles["食伤"], roles["财"]]
        avoid = [roles["印"], roles["比劫"]]
        label = "身强宜克泄耗"
        explain = (
            f"日主{day_gan}{day_wx}偏旺，喜「{roles['官杀']}（克我）、{roles['食伤']}（我生）、{roles['财']}（我克）」来平衡；"
            f"忌「{roles['印']}（生我）、{roles['比劫']}（同我）」再生扶。"
        )

    return {
        "favorite": set(favorite),
        "avoid": set(avoid),
        "favorite_list": favorite,
        "avoid_list": avoid,
        "label": label,
        "explain": explain,
    }


def gz_xishen_vote(gz, xishen, include_hidden=True):
    """计算某个干支组合相对喜用神是喜、忌还是平。"""
    gan, zhi = gz[0], gz[1]
    score = 0.0
    fav = []
    avoid = []

    def vote(wx, weight):
        nonlocal score
        if wx in xishen["favorite"]:
            score += weight
            fav.append(wx)
        elif wx in xishen["avoid"]:
            score -= weight
            avoid.append(wx)

    vote(GAN_WUXING[gan], 1.0)
    vote(ZHI_WUXING[zhi], 1.0)
    if include_hidden:
        for hidden_gan, weight in zhi_hidden_weighted(zhi):
            vote(GAN_WUXING[hidden_gan], weight)

    if score >= 1:
        status = "喜"
        mark = "✅喜"
    elif score <= -1:
        status = "忌"
        mark = "⚠️忌"
    else:
        status = "平"
        mark = "➖平"

    fav_unique = list(dict.fromkeys(fav))
    avoid_unique = list(dict.fromkeys(avoid))
    if status == "喜":
        text = (
            f"此运多现喜用「{'、'.join(fav_unique)}」，宜主动、进取、抓机会；"
            f"兼见「{'、'.join(avoid_unique)}」时也要防过。"
        )
    elif status == "忌":
        text = (
            f"此运多现忌神「{'、'.join(avoid_unique)}」，宜稳、守、防破耗；"
            f"若兼见喜用「{'、'.join(fav_unique)}」可缓解。"
        )
    else:
        text = (
            f"此运喜忌互见（喜「{'、'.join(fav_unique) or '无'}」/ 忌「{'、'.join(avoid_unique) or '无'}」），"
            f"吉凶参半，宜择机而行。"
        )

    return {"status": status, "mark": mark, "text": text, "fav": fav_unique, "avoid": avoid_unique}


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


def _zhi_positions(pairs, expected):
    labels = ["年柱", "月柱", "日柱", "时柱"]
    return [labels[i] for i, (_g, z) in enumerate(pairs) if z in expected]


def compute_shensha(pairs, day_gan, day_xunkong):
    """按日干与年支查神煞，返回命中神煞列表。"""
    year_zhi = pairs[0][1]
    group = GROUP_OF_ZHI[year_zhi]
    day_zhi_index = ZHI_ORDER.index(pairs[2][1])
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
            entries.append({
                "name": name,
                "positions": positions,
                "zhi": "、".join(expected),
                "meaning": SHEN_SHA.get(name, ""),
            })

    xunkong_zhi = [ch for ch in day_xunkong if ch in ZHI_ORDER]
    xunkong_positions = _zhi_positions(pairs, xunkong_zhi)
    entries.append({
        "name": "空亡",
        "positions": xunkong_positions or ["日柱旬空"],
        "zhi": "、".join(xunkong_zhi) if xunkong_zhi else day_xunkong,
        "meaning": SHEN_SHA.get("空亡", ""),
    })
    return entries


GEJU_SHISHEN = {
    "正官": "正官格", "七杀": "七杀格", "正财": "正财格", "偏财": "偏财格",
    "正印": "正印格", "偏印": "偏印格", "食神": "食神格", "伤官": "伤官格",
}


def compute_geju(day_gan, month_zhi, four_gans):
    """取月支藏干，透干成格；无透干则退回月令主气。"""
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
    return {
        "name": "月令主气",
        "meaning": f"月令主气为{main_shen}，但未透干，格局较普通，宜结合大运看。",
        "透干": False,
    }


GAN_HE = {"甲": ("己", "土"), "乙": ("庚", "金"), "丙": ("辛", "水"), "丁": ("壬", "木"), "戊": ("癸", "火"),
          "己": ("甲", "土"), "庚": ("乙", "金"), "辛": ("丙", "水"), "壬": ("丁", "木"), "癸": ("戊", "火")}
ZHI_HE = {"子": ("丑", "土"), "丑": ("子", "土"), "寅": ("亥", "木"), "亥": ("寅", "木"),
          "卯": ("戌", "火"), "戌": ("卯", "火"), "辰": ("酉", "金"), "酉": ("辰", "金"),
          "巳": ("申", "水"), "申": ("巳", "水"), "午": ("未", "土"), "未": ("午", "土")}
ZHI_HAI = {"子": "未", "未": "子", "丑": "午", "午": "丑", "寅": "巳", "巳": "寅",
           "卯": "辰", "辰": "卯", "申": "亥", "亥": "申", "酉": "戌", "戌": "酉"}
ZHI_PO = {"子": "酉", "酉": "子", "卯": "午", "午": "卯", "辰": "丑", "丑": "辰",
          "戌": "未", "未": "戌", "寅": "亥", "亥": "寅", "巳": "申", "申": "巳"}


def compute_pillar_relations(pairs):
    """找出四柱两两之间的合、冲、害、破与三合。"""
    labels = ["年柱", "月柱", "日柱", "时柱"]
    relations = []
    for i in range(len(pairs)):
        for j in range(i + 1, len(pairs)):
            gi, zi = pairs[i]
            gj, zj = pairs[j]
            if gi in GAN_HE and GAN_HE[gi][0] == gj:
                relations.append(f"{labels[i]}与{labels[j]}：天干 {gi}{gj} 合化{GAN_HE[gi][1]}")
            if zi in ZHI_HE and ZHI_HE[zi][0] == zj:
                relations.append(f"{labels[i]}与{labels[j]}：地支 {zi}{zj} 六合化{ZHI_HE[zi][1]}")
            if ZHI_CHONG.get(zi) == zj:
                relations.append(f"{labels[i]}与{labels[j]}：地支 {zi}{zj} 相冲")
            if ZHI_HAI.get(zi) == zj:
                relations.append(f"{labels[i]}与{labels[j]}：地支 {zi}{zj} 相害")
            if ZHI_PO.get(zi) == zj:
                relations.append(f"{labels[i]}与{labels[j]}：地支 {zi}{zj} 相破")
            if GROUP_OF_ZHI.get(zi) == GROUP_OF_ZHI.get(zj) and zi != zj:
                relations.append(f"{labels[i]}与{labels[j]}：地支 {zi}{zj} 三合局")
    return relations


def _year_event_line(day_gan, day_zhi, gz, xishen):
    """把单流年的十神事件、喜忌与岁支关系拼成一句大白话。"""
    gan, zhi = gz[0], gz[1]
    shen = shishen_of(day_gan, gan)
    event = SHISHEN_EVENT.get(shen, {})
    vote = gz_xishen_vote(gz, xishen, include_hidden=False)
    parts = [f"{shen}运：{event.get('事业', '')}；{event.get('财运', '')}；{event.get('感情', '')}；{vote['text']}"]
    if day_zhi and zhi:
        if ZHI_CHONG.get(zhi) == day_zhi:
            parts.append("岁支冲日支，变动多、防奔波与关系起伏。")
        elif ZHI_HAI.get(zhi) == day_zhi:
            parts.append("岁支害日支，宜防小人、误会与慢性问题。")
        elif ZHI_HE.get(zhi, ("", ""))[0] == day_zhi:
            parts.append("岁支与日支六合，利合作、婚恋与关系协调。")
    return "".join(parts)


def year_luck_details(day_gan, gz, xishen, day_zhi=None):
    """单个流年的排盘细节与大白话提示。"""
    gan, zhi = gz[0], gz[1]
    shen = shishen_of(day_gan, gan)
    vote = gz_xishen_vote(gz, xishen, include_hidden=False)
    event = SHISHEN_EVENT.get(shen, {})
    return {
        "干支": gz,
        "十神": shen,
        "五行": GAN_WUXING[gan],
        "喜忌": vote["status"],
        "提示": _year_event_line(day_gan, day_zhi, gz, xishen),
    }


def dishi_of(day_gan, branch):
    start = DISHI_START[day_gan]
    start_idx = ZHI_ORDER.index(start)
    idx = ZHI_ORDER.index(branch)
    step = (idx - start_idx) % 12
    if day_gan in DISHI_REVERSE:
        step = (-step) % 12
    return DISHI_STATES[step]


def dayun_summary(day_gan, gz, xishen=None):
    gan, zhi = gz[0], gz[1]
    shen = shishen_of(day_gan, gan)
    gan_wx = GAN_WUXING[gan]
    zhi_wx = ZHI_WUXING[zhi]
    day_wx = GAN_WUXING[day_gan]
    if gan_wx == day_wx:
        rel = "比和"
    elif WX_SHENG.get(day_wx) == gan_wx:
        rel = "我生·泄气"
    elif WX_SHENG.get(gan_wx) == day_wx:
        rel = "生我·得助"
    elif WX_KE.get(day_wx) == gan_wx:
        rel = "我克·任事"
    elif WX_KE.get(gan_wx) == day_wx:
        rel = "克我·压力"
    else:
        rel = "比和"
    dishi = dishi_of(day_gan, zhi)
    text = (
        f"这步大运走「{shen}」运：{SHISHEN.get(shen, '')} "
        f"天干{gan}{gan_wx}与日主{day_gan}{day_wx}属{rel}，{WX_REL_MEANING.get(rel, '')}。"
        f"日主落{zhi}为{dishi}，{DISHI_MEANING.get(dishi, '')}。"
    )
    info = {
        "十神": shen,
        "天干五行": gan_wx,
        "地支五行": zhi_wx,
        "生克": rel,
        "长生": dishi,
        "text": text,
    }
    if xishen:
        vote = gz_xishen_vote(gz, xishen, include_hidden=True)
        info["喜忌"] = vote["status"]
        info["喜忌text"] = vote["text"]
        info["text"] = text + " " + vote["text"]
    return info


def liunian_note(day_gan, gz, xishen=None):
    gan = gz[0]
    note = f"{shishen_of(day_gan, gan)}·{GAN_WUXING[gan]}"
    if xishen:
        note += " · " + gz_xishen_vote(gz, xishen, include_hidden=False)["mark"]
    return note


def render_dayun_timeline(day_gan, yun, xishen=None):
    nodes = []
    for dy in yun.getDaYun():
        gz = dy.getGanZhi()
        if not gz:
            continue
        info = dayun_summary(day_gan, gz, xishen)
        cite = citation_html_for_term(info["十神"], "八字", 1)
        xishen_chip = ""
        if xishen and "喜忌" in info:
            status = info["喜忌"]
            color = "color:#2f7d63;border-color:rgba(47,125,99,.5)" if status == "喜" else (
                "color:#b03a2e;border-color:rgba(176,58,46,.5)" if status == "忌" else "color:#8a7b63;border-color:rgba(138,123,99,.5)"
            )
            xishen_chip = (
                f'<span class="chip" style="{color}">喜用 · {status}</span>'
            )
        liunian_items = ""
        for ln in dy.getLiuNian():
            note = liunian_note(day_gan, ln.getGanZhi(), xishen)
            year_line = _year_event_line(day_gan, day_zhi, ln.getGanZhi(), xishen) if day_zhi else note
            liunian_items += (
                f'<div class="liunian-item"><b>{ln.getYear()} · {ln.getAge()}岁</b>'
                f'{ln.getGanZhi()} · {note}　<span style="color:#6b5d3f">{year_line}</span></div>'
            )
        nodes.append(
            f"""
            <div class="dayun-node">
              <div class="dayun-dot"></div>
              <div class="dayun-card">
                <div class="dayun-head">
                  <span class="dayun-gz">{gz}</span>
                  <span class="dayun-meta">{dy.getStartYear()}–{dy.getEndYear()} · {dy.getStartAge()}–{dy.getEndAge()}岁</span>
                </div>
                <div style="margin-top:6px;">
                  <span class="chip">{info['十神']}</span>
                  <span class="chip">天干{info['天干五行']} · {info['生克']}</span>
                  <span class="chip">长生 · {info['长生']}</span>
                  {xishen_chip}
                </div>
                <div class="dayun-text">{info['text']}</div>
                {cite}
                <details class="liunian-list"><summary>查看流年（{dy.getStartYear()}–{dy.getEndYear()}）</summary>{liunian_items}</details>
              </div>
            </div>"""
        )
    html = '<div class="dayun-timeline">' + "".join(nodes) + "</div>"
    st.markdown(html, unsafe_allow_html=True)


def bazi_context_text(gender, lunar_text, pairs, day_gan, strength, xishen, geju, shensha, dayun_preview):
    lines = [
        f"性别：{gender}；农历：{lunar_text}",
        "四柱（年/月/日/时）：" + "　".join(f"{g}{z}" for g, z in pairs),
        f"日主：{day_gan}（{GAN_WUXING[day_gan]}）；强弱：{strength['level']}（同党占比 {strength['ratio']*100:.0f}%）",
        f"喜用神：{'、'.join(xishen['favorite_list'])}；忌神：{'、'.join(xishen['avoid_list'])}",
        f"格局：{geju['name']}；含义：{geju['meaning']}",
    ]
    for item in shensha[:8]:
        lines.append(f"神煞：{item['name']}（{'、'.join(item['positions'])}）— {item['meaning']}")
    if dayun_preview:
        lines.append("大运走势摘要：")
        lines.extend(dayun_preview[:5])
    return "\n".join(lines)


def build_local_bazi_reading(gender, day_gan, strength, xishen, geju, shensha):
    day_wx = GAN_WUXING[day_gan]
    tian_gan = TIANGAN.get(day_gan, {})
    wuxing_desc = WUXING.get(day_wx, "")
    shensha_names = "、".join(item["name"] for item in shensha[:8]) or "无明显特殊神煞"
    favorite = "、".join(xishen["favorite_list"])
    avoid = "、".join(xishen["avoid_list"])

    parts = [
        f"**总评**：此命为{gender}命，日主{day_gan}（{day_wx}），整体{strength['level']}。"
        f"喜用「{favorite}」，忌「{avoid}」。命局以「{geju['name']}」为主，{geju['meaning']}",
        f"**性格**：{tian_gan.get('性情', '')}。{STRENGTH_LEVELS.get(strength['level'], '')}",
        f"**事业财运**：日主{day_wx}，{wuxing_desc}。喜用「{favorite}」时，宜在相关领域进取；忌「{avoid}」过旺，遇到相关大运流年宜守。",
        f"**感情婚姻**：{'命带' + shensha_names if shensha_names else '本命无明显桃花星'}，结合桃花、红鸾、天喜看婚恋时机，具体以大运流年为准。",
        f"**健康**：五行对应身体部位，日主{day_wx}尤需关注{wuxing_desc}所主脏腑；忌神偏旺时注意相应五行部位。",
        "**古籍依据**：本解读依据《淵海子平》《三命通會》《滴天髓》等本地典籍的旺衰、用神、格局与神煞逻辑整理，仅作传统文化参考。",
    ]
    return "\n\n".join(parts)


def name_context_text(name, gender, day_gan, strength, xishen, analysis):
    lines = [
        f"姓名：{name}；性别：{gender}",
        f"八字日主：{day_gan}（{GAN_WUXING[day_gan]}）；强弱：{strength['level']}",
        f"喜用神：{'、'.join(xishen['favorite_list'])}；忌神：{'、'.join(xishen['avoid_list'])}",
        f"笔画体系：{analysis.get('stroke_system', '简体')}；五行流派：{analysis.get('wuxing_school', '手工校订')}",
    ]
    for row in analysis["rows"]:
        lines.append(
            f"字：{row['字']}；部首：{row.get('部首', '—')}；五行：{row['五行']}；"
            f"笔画：{row['笔画']}；关系：{row['关系']}"
        )
    return "\n".join(lines)


def run_ziwei(solar_year, solar_month, solar_day, hour, gender_code, target_year=None):
    gender = "male" if gender_code == 1 else "female"
    script = os.path.join(BASE_DIR, "ziwei", "ziwei.mjs")
    try:
        cmd = ["node", script, str(solar_year), str(solar_month), str(solar_day), str(hour), gender]
        if target_year:
            cmd.append(f"{target_year}-06-15")
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        if proc.returncode != 0:
            return None, (proc.stderr or proc.stdout or "紫微排盘失败")
        return json.loads(proc.stdout), None
    except Exception as exc:  # noqa: BLE001
        return None, str(exc)


def palace_by_name(result, name):
    for p in result.get("palaces", []):
        if p.get("name") == name:
            return p
    return None


def palace_by_flag(result, flag):
    for p in result.get("palaces", []):
        if p.get(flag):
            return p
    return None


def palace_by_branch(result, branch):
    for p in result.get("palaces", []):
        if p.get("earthlyBranch") == branch:
            return p
    return None


def star_brightness_text(star, branch):
    rule = ZIWEI_BRIGHTNESS.get(star)
    if not rule:
        return ""
    if branch in rule.get("strong", []):
        return "庙旺"
    if branch in rule.get("weak", []):
        return "落陷"
    return "平"


def count_ji_sha(result):
    ji = 0
    sha = 0
    for p in result.get("palaces", []):
        for s in p.get("majorStars", []):
            name = s.get("name", "")
            if name in ZIWEI_JI:
                ji += 1
            elif name in ZIWEI_SHA:
                sha += 1
        for name in p.get("minorStars", []):
            if name in ZIWEI_JI:
                ji += 1
            elif name in ZIWEI_SHA:
                sha += 1
        for name in p.get("adjectiveStars", []):
            if name in ZIWEI_JI:
                ji += 1
            elif name in ZIWEI_SHA:
                sha += 1
    return ji, sha


def _palace_star_lines(p):
    majors = [s.get("name", "") for s in p.get("majorStars", [])]
    minor = list(p.get("minorStars", []))
    adjective = list(p.get("adjectiveStars", []))
    branch = p.get("earthlyBranch", "")
    lines = []
    if majors:
        lines.append("主星：" + "、".join(majors))
        for n in majors:
            if ZIWEI_STAR.get(n):
                bright = star_brightness_text(n, branch)
                bright_text = f"（{bright}）" if bright else ""
                lines.append(f"{n}{bright_text}：{ZIWEI_STAR[n]}")
    extra = minor + adjective
    if extra:
        lines.append("辅杂曜：" + "、".join(extra))
    return lines or ["本宫无明显主星，宜借对宫合参。"]


def collect_mutagen(result):
    hits = []
    for p in result.get("palaces", []):
        for s in p.get("majorStars", []):
            mut = s.get("mutagen")
            if mut:
                hits.append(f"{s.get('name', '')}（{p.get('name', '')}）化{mut}：{SIHUA.get(mut, '')}")
    return hits


def build_local_ziwei_reading(result):
    ming = palace_by_name(result, "命宫")
    shen = palace_by_flag(result, "isBodyPalace")
    wuxing_ju = result.get("fiveElementsClass", "")
    soul = result.get("soul", "")
    body = result.get("body", "")

    ming_branch = (ming or {}).get("earthlyBranch", "未知")
    shen_name = (shen or {}).get("name", "未知")
    ming_stars = _palace_star_lines(ming) if ming else ["命宫信息缺失"]

    def section(name):
        p = palace_by_name(result, name)
        return "\n".join(_palace_star_lines(p)) if p else f"{name}宫信息缺失。"

    opposite_branch, trine_branches = trine_opposite(ming_branch)
    opposite_palace = palace_by_branch(result, opposite_branch)
    trine_palaces = [palace_by_branch(result, b) for b in trine_branches]
    trine_names = [p.get("name") for p in trine_palaces if p]
    opposite_name = opposite_palace.get("name") if opposite_palace else "迁移"
    ji_count, sha_count = count_ji_sha(result)
    mutagen_lines = collect_mutagen(result)
    parts = [
        f"**总评**：五行局为{wuxing_ju or '未知'}，命主{soul or '—'}，身主{body or '—'}。"
        f"命宫坐{ming_branch}，身宫在{shen_name}，代表先天主轴与后天着力点。",
        f"**性格**：\n" + "\n".join(ming_stars),
        f"**三方四正**：命宫对宫为{opposite_name}，三合方为{'、'.join(trine_names) or '—'}。",
        f"**六吉六煞**：全盘六吉星约 {ji_count} 颗，六煞星约 {sha_count} 颗。"
        f"{'吉星较多，主贵人助力、顺遂。' if ji_count > sha_count else ('煞星较多，主波折与竞争，宜稳健。' if sha_count > ji_count else '吉煞接近，需看庙旺与四化调和。')}",
        f"**事业**：\n" + section("官禄"),
        f"**财运**：\n" + section("财帛"),
        f"**感情**：\n" + section("夫妻"),
        f"**健康**：\n" + section("疾厄"),
        f"**四化重点**：\n" + ("；".join(mutagen_lines) if mutagen_lines else "本盘无明显四化。"),
        "**古籍依据**：本解读依据《紫微斗數全書》的星曜、宫位与四化义理整理，仅作传统文化参考。",
    ]
    return "\n\n".join(parts)


def ziwei_context_text(result):
    lines = [
        f"五行局：{result.get('fiveElementsClass', '')}；命主：{result.get('soul', '')}；"
        f"身主：{result.get('body', '')}；农历四柱：{result.get('chineseDate', '')}",
    ]
    for p in result.get("palaces", []):
        majors = "、".join(
            (s.get("name", "") + (s.get("mutagen") or ""))
            for s in p.get("majorStars", [])
        )
        minor = "、".join(p.get("minorStars", []))
        adjective = "、".join(p.get("adjectiveStars", []))
        extras = "、".join(x for x in [minor, adjective] if x)
        lines.append(
            f"{p.get('name', '')}（{p.get('heavenlyStem', '')}{p.get('earthlyBranch', '')}）："
            f"主星 {majors or '无'}；辅杂曜 {extras or '无'}"
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 侧边栏输入
# ---------------------------------------------------------------------------


def _init_state(key, value):
    if key not in st.session_state:
        st.session_state[key] = value


def _apply_form(form):
    """把命例档案里的结构化输入回填到侧边栏控件（session_state）。"""
    if not form:
        return
    province = form.get("省") or list(PROVINCE_LON.keys())[0]
    if province not in PROVINCE_LON:
        province = list(PROVINCE_LON.keys())[0]
    city = form.get("市") or "（不指定，用省会）"
    district = form.get("区") or "（不指定，用市级）"
    st.session_state["in_cal_type"] = form.get("历法") or "公历"
    st.session_state["in_date"] = datetime.date(
        int(form.get("年") or 1990), int(form.get("月") or 6), int(form.get("日") or 15)
    )
    st.session_state["in_time"] = datetime.time(int(form.get("时") or 10), int(form.get("分") or 0))
    st.session_state["in_leap_month"] = bool(form.get("闰月"))
    st.session_state["in_province"] = province
    st.session_state["in_city"] = city
    st.session_state["in_district"] = district
    st.session_state["in_true_solar"] = bool(form.get("真太阳时"))
    st.session_state["in_longitude"] = float(form.get("经度") or 120.0)
    st.session_state["in_gender"] = form.get("性别") or "男"
    st.session_state["in_zi_mode"] = form.get("子时") or "晚子时"
    st.session_state["in_timezone"] = form.get("时区") or "UTC+8（北京 / 新加坡）"
    st.session_state["name_input"] = form.get("姓名") or ""
    st.session_state["in_lon_place"] = (province, city, district)
    st.session_state["form_loaded"] = True


with st.sidebar:
    pending_form = st.session_state.pop("_pending_form", None)
    if pending_form:
        _apply_form(pending_form)
    # 表单控件默认值（供命例档案一键载入与页面重渲染保持状态）
    _init_state("in_cal_type", "公历")
    _init_state("in_date", datetime.date(1990, 6, 15))
    _init_state("in_time", datetime.time(10, 0))
    _init_state("in_leap_month", False)
    _init_state("in_province", list(PROVINCE_LON.keys())[0])
    _init_state("in_city", "（不指定，用省会）")
    _init_state("in_district", "（不指定，用市级）")
    _init_state("in_true_solar", False)
    _init_state("in_longitude", 120.0)
    _init_state("in_gender", "男")
    _init_state("in_zi_mode", "晚子时")
    _init_state("in_timezone", "UTC+8（北京 / 新加坡）")
    _init_state("name_input", "")

    st.markdown("## ☯️ 命理工具箱")
    st.caption("八字 · 周易 · 紫微 · 生肖 · 古书合参")
    with st.expander("📖 三步上手", expanded=False):
        st.markdown(
            "1. **填出生信息**：在左侧选择历法、出生日期、时间、出生地与子时流派。\n"
            "2. **选页签**：到「八字排盘」看四柱与大运，到「紫微斗数」看命盘，也可看生肖、姓名、古书合参。\n"
            "3. **保存 / 导出**：各页签点「保存」写入命例档案，最后到「综合报告」导出 Markdown。"
        )
    st.radio(
        "界面模式",
        ["经典宣纸", "动态网页"],
        horizontal=True,
        key="ui_mode",
        help="经典宣纸为静态柔和风格；动态网页加入流动渐变、玻璃卡片与悬浮动画。",
    )
    if st.session_state.pop("form_loaded", False):
        st.success("已载入命例，请在「八字」或「紫微」页签查看。")
    with st.expander("🤖 AI 设置", expanded=False):
        if _ollama_status():
            models = _ollama_models()
            st.success(f"本地模型已连接（Ollama · {len(models)} 个模型）", icon="✅")
            latency = _ollama_latency_ms()
            if latency is not None:
                st.caption(f"接口延迟约 {latency} ms")
            if models:
                if st.session_state.get("ai_local_model") not in models:
                    st.session_state["ai_local_model"] = "qwen2.5:7b" if "qwen2.5:7b" in models else models[0]
                st.session_state["ai_local_model"] = st.selectbox(
                    "本地 AI 模型",
                    models,
                    index=models.index(st.session_state["ai_local_model"]),
                    help="选择用于八字/紫微/姓名/合参解读的本地 Ollama 模型。",
                )
        else:
            st.warning("本地模型未连接（Ollama 未运行）", icon="⚠️")
        allow_online = st.checkbox(
            "允许联网 AI 备用",
            key="allow_online",
            help="开启后，本地 Ollama 不可用时会调用远程接口，命盘数据将发送到远程服务器。",
        )
        if allow_online:
            st.caption("联网备用需配置环境变量 `MAGPIE_API_KEY`；未配置时仅使用本地模型。")
        st.selectbox(
            "AI 生成深度",
            list(AI_DEPTH_TOKENS),
            key="ai_depth",
            help="快速约 700 字、标准约 1600 字、详细约 2600 字；字数越多生成越慢，可按需选择。",
        )

    st.markdown("##### 🎂 出生信息")
    cal_type = st.radio("历法", ["公历", "农历"], horizontal=True, key="in_cal_type")
    bd = st.date_input("出生 / 起卦日期", key="in_date")
    bt = st.time_input("出生 / 起卦时间", key="in_time")

    is_leap_month = False
    leap_month = 0
    if cal_type == "农历":
        leap_month = LunarYear.fromYear(bd.year).getLeapMonth()
        if leap_month:
            is_leap_month = st.checkbox(
                f"农历闰月（本年闰{leap_month}月）",
                key="in_leap_month",
                help=f"{bd.year} 年有闰{leap_month}月，出生在该闰月请勾选。",
            )
        else:
            st.caption(f"{bd.year} 年农历无闰月。")

    st.markdown("##### 🏙 出生地")
    province_options = list(PROVINCE_LON.keys())
    if not st.session_state.get("_recent_places_loaded", False):
        st.session_state["recent_places"] = prefs.load_recent_places() or []
        st.session_state["_recent_places_loaded"] = True
    pending_place = st.session_state.pop("_pending_recent_place", None)
    if pending_place:
        pending_province, pending_city, pending_district = pending_place
        if pending_province in province_options:
            st.session_state["in_province"] = pending_province
            pending_city_options = ["（不指定，用省会）"] + list(
                REGION_TREE.get(pending_province, {}).keys()
            )
            if pending_city in pending_city_options:
                st.session_state["in_city"] = pending_city
            else:
                st.session_state["in_city"] = pending_city_options[0]
            pending_district_options = ["（不指定，用市级）"]
            if pending_city in pending_city_options and pending_city != "（不指定，用省会）":
                pending_district_options += list(
                    REGION_TREE.get(pending_province, {}).get(pending_city, {}).keys()
                )
            if pending_district in pending_district_options:
                st.session_state["in_district"] = pending_district
            else:
                st.session_state["in_district"] = pending_district_options[0]
    recent_places = st.session_state["recent_places"]
    if recent_places:
        recent_labels = ["—"] + [
            f"{p}{'' if c == '（不指定，用省会）' else c}{'' if d == '（不指定，用市级）' else d}"
            for p, c, d in recent_places
        ]
        recent_col, load_col = st.columns([3, 1])
        recent_choice = recent_col.selectbox("最近使用地址", recent_labels, key="profile_recent_place")
        if load_col.button("载入", key="profile_recent_load", width="stretch"):
            if recent_choice != "—":
                recent_idx = recent_labels.index(recent_choice) - 1
                if 0 <= recent_idx < len(recent_places):
                    st.session_state["_pending_recent_place"] = recent_places[recent_idx]
                    st.rerun()
    if st.session_state.get("in_province") not in province_options:
        st.session_state["in_province"] = province_options[0]
    sel_province = st.selectbox(
        "省份",
        province_options,
        key="in_province",
        help="选择出生所在省 / 直辖市 / 自治区。",
    )
    city_options = ["（不指定，用省会）"] + list(REGION_TREE.get(sel_province, {}).keys())
    if st.session_state.get("in_city") not in city_options:
        st.session_state["in_city"] = city_options[0]
    sel_city = st.selectbox(
        "城市 / 州",
        city_options,
        key="in_city",
        help="不指定则使用省会经度。",
    )
    district_options = ["（不指定，用市级）"]
    if sel_city != "（不指定，用省会）":
        district_options += list(REGION_TREE.get(sel_province, {}).get(sel_city, {}).keys())
    if st.session_state.get("in_district") not in district_options:
        st.session_state["in_district"] = district_options[0]
    sel_district = st.selectbox(
        "区 / 县（选填）",
        district_options,
        key="in_district",
        help="区县级经度最精确，大城市不同区经度差可达约 2 分钟，可能影响时柱。",
    )
    birth_place = sel_province
    if sel_city != "（不指定，用省会）":
        birth_place += sel_city
        if sel_district != "（不指定，用市级）":
            birth_place += sel_district
    if sel_district != "（不指定，用市级）":
        default_lon = REGION_TREE[sel_province][sel_city][sel_district]
    elif sel_city != "（不指定，用省会）":
        default_lon = CITY_LON.get(sel_city, PROVINCE_LON[sel_province])
    else:
        default_lon = PROVINCE_LON[sel_province]
    place_fallback = None
    if sel_district != "（不指定，用市级）":
        district_data = REGION_TREE.get(sel_province, {}).get(sel_city, {}).get(sel_district)
        if not district_data:
            place_fallback = f"该区县暂无经度数据，已改用「{sel_city}」市级经度。"
    elif sel_city != "（不指定，用省会）" and sel_city not in CITY_LON:
        place_fallback = f"该城市暂无经度数据，已改用「{sel_province}」省会经度。"
    if place_fallback:
        st.warning(place_fallback)
    if st.button("📌 记住当前地址", key="profile_save_place", width="stretch"):
        place_entry = (sel_province, sel_city, sel_district)
        recent_places = st.session_state.get("recent_places", [])
        if place_entry not in recent_places:
            st.session_state["recent_places"] = (recent_places + [place_entry])[-10:]
            prefs.save_recent_places(st.session_state["recent_places"])
            st.success("已记住当前地址，可在此后从“最近使用地址”快速载入。")
        else:
            st.info("该地址已在最近使用列表中。")
    if st.session_state["recent_places"]:
        if st.button("🧹 清空最近地址", key="profile_clear_places", width="stretch"):
            st.session_state["recent_places"] = []
            prefs.save_recent_places([])
            st.success("已清空最近使用地址。")
    st.caption(
        f"出生地「{birth_place}」对应经度 **{default_lon}°**；"
        "该经度仅在勾选下方「真太阳时修正」时参与排盘，否则只用于记录与方位参考。"
    )
    _place_key = (sel_province, sel_city, sel_district)
    if st.session_state.get("in_lon_place") != _place_key:
        st.session_state["in_longitude"] = float(default_lon)
        st.session_state["in_lon_place"] = _place_key
    use_true_solar = st.checkbox(
        "真太阳时修正（经度 + 均时差）",
        key="in_true_solar",
        help="勾选后按出生地经度和当天太阳偏差，把钟表时间换算成当地真实太阳时间再排八字；不勾选则直接用钟表时间。",
    )
    longitude = 120.0
    if use_true_solar:
        longitude = st.number_input(
            "出生地经度（东经为正）",
            min_value=-180.0,
            max_value=180.0,
            step=0.1,
            key="in_longitude",
        )
        st.caption(f"已按出生地「{birth_place}」自动匹配经度 {longitude}°，可手动微调。")
    tz_label = st.selectbox(
        "出生时区",
        list(TIMEZONE_OFFSETS.keys()),
        key="in_timezone",
        help="按出生当时的当地钟表时间选择时区，排盘前会先换算为东八区标准时间；夏令时请自行将钟表时间拨回 1 小时。",
    )
    tz_offset_minutes = int(TIMEZONE_OFFSETS[tz_label] * 60)
    if tz_label != "UTC+8（北京 / 新加坡）":
        st.caption(
            f"出生时区 {tz_label}（UTC{TIMEZONE_OFFSETS[tz_label]:+.1f}），"
            f"排盘时将按东八区标准时间折算；历史夏令时请自行减 1 小时。"
        )
    gender = st.radio("性别", ["男", "女"], horizontal=True, key="in_gender")
    zi_time_mode = st.radio(
        "子时流派（八字日柱）",
        ["晚子时", "早子时"],
        horizontal=True,
        key="in_zi_mode",
        help="晚子时：23:00–00:59 归当日；早子时：23:00–23:59 归次日。",
    )
    st.caption(f"已选择出生时区「{tz_label}」；排盘前会统一换算为东八区标准时间，再按需做真太阳时修正。")
    with st.form("profile_form", clear_on_submit=False):
        name = st.text_input("姓名（用于姓名命理与保存）", value=st.session_state["name_input"])
        name_confirmed = st.form_submit_button("✅ 确认", width="stretch", type="primary")
    if name_confirmed:
        st.session_state["name_input"] = name
        st.success("姓名已确认。")

    st.divider()
    st.markdown("#### 📖 使用说明")
    st.caption("八字与紫微使用出生信息；周易使用当前所选日期时间起卦；生肖由出生年支自动判断。")
    st.caption("排盘与本地规则均在本机完成；AI 默认走本地 Ollama，联网备用需在上方手动开启。")

    st.divider()
    st.markdown("#### 🗂 本地数据库")
    st.caption(
        f"`mingli.db` 已就绪：纳音 {DB_STATS.get('纳音', 0)} 条、"
        f"六十四卦 {DB_STATS.get('六十四卦', 0)} 条、"
        f"紫微星曜 {DB_STATS.get('紫微星曜', 0)} 条、"
        f"生肖详解 {DB_STATS.get('生肖', 0)} 条、历史 {DB_STATS.get('历史记录', 0)} 条。"
    )
    try:
        with open(db.DB_PATH, "rb") as _db_fh:
            _db_bytes = _db_fh.read()
        _backup_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        st.download_button(
            "⬇ 备份数据库",
            data=_db_bytes,
            file_name=f"mingli_backup_{_backup_stamp}.db",
            mime="application/octet-stream",
            width="stretch",
        )
    except OSError:
        st.caption("数据库文件暂不可读，无法生成备份。")
    with st.expander("最近保存记录"):
        history_rows = db.list_history(10)
        if history_rows:
            for row in history_rows:
                st.caption(f"[{row['created_at']}] {row['module']}")
        else:
            st.caption("暂无记录，点击各页签中的「保存」即可写入本地库。")

if st.session_state.get("ui_mode") == "动态网页":
    st.markdown(DYNAMIC_CSS, unsafe_allow_html=True)


y = bd.year
mo = bd.month
d = bd.day
h = bt.hour
mi = bt.minute

# 统一解析 + 经度/均时差/子时流派处理
try:
    resolved = resolve_birth_datetime(
        cal_type, y, mo, d, h, mi,
        is_leap_month=is_leap_month,
        longitude=longitude,
        use_true_solar=use_true_solar,
        zi_time_mode=zi_time_mode,
        tz_offset_minutes=tz_offset_minutes,
    )
except Exception as exc:  # noqa: BLE001
    st.error(f"日期解析失败：{exc}")
    st.stop()

solar = resolved["solar"]
lunar = resolved["lunar"]
eight = resolved["eight"]
y_used = resolved["y_used"]
mo_used = resolved["mo_used"]
d_used = resolved["d_used"]
h_used = resolved["h_used"]
mi_used = resolved["mi_used"]

time_display = f"{h:02d}:{mi:02d}"
if use_true_solar:
    time_display += (
        f"（真太阳时 {y_used:04d}-{mo_used:02d}-{d_used:02d} {h_used:02d}:{mi_used:02d}）"
    )
if cal_type == "农历" and is_leap_month:
    time_display = f"闰{mo}月 " + time_display
gender_code = 1 if gender == "男" else 0


def _ai_chart_fp():
    """按当前排盘输入生成指纹，用于隔离不同命盘下的 AI 对话。"""
    parts = {
        "cal_type": cal_type,
        "y": y, "mo": mo, "d": d, "h": h, "mi": mi,
        "leap": is_leap_month,
        "true_solar": use_true_solar,
        "longitude": longitude,
        "timezone": tz_label,
        "zi_mode": zi_time_mode,
        "gender": gender,
        "name": (name or "").strip(),
    }
    raw = json.dumps(parts, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

# 输入快照：在排盘后立即固化，供「综合报告」页签读取，
# 避免后续各页签的 for 循环变量覆盖同名单字母变量。
st.session_state["report_inputs"] = {
    "cal_type": cal_type,
    "y": y, "mo": mo, "d": d, "h": h, "mi": mi,
    "is_leap_month": is_leap_month,
    "birth_place": birth_place,
    "province": sel_province, "city": sel_city, "district": sel_district,
    "longitude": longitude,
    "use_true_solar": use_true_solar,
    "offset_minutes": resolved["offset_minutes"],
    "zi_time_mode": zi_time_mode,
    "timezone": tz_label,
    "gender": gender,
    "name": name,
}

year_gan = eight.getYear()[0]
year_zhi = eight.getYear()[1]
month_gan = eight.getMonth()[0]
month_zhi = eight.getMonth()[1]
day_gan = eight.getDay()[0]
day_zhi = eight.getDay()[1]
time_gan = eight.getTime()[0]
time_zhi = eight.getTime()[1]


def _current_bazi_core():
    """按当前已排盘四柱推导各分支共用的八字核心结果，供未先打开八字页的模块复用。"""
    pairs = [
        (year_gan, year_zhi),
        (month_gan, month_zhi),
        (day_gan, day_zhi),
        (time_gan, time_zhi),
    ]
    strength = analyze_strength(pairs, day_gan)
    xishen = derive_xishen(day_gan, strength["ratio"])
    geju = compute_geju(day_gan, month_zhi, [year_gan, month_gan, day_gan, time_gan])
    shensha = compute_shensha(pairs, day_gan, eight.getDayXunKong())
    yun = None
    try:
        yun = eight.getYun(gender_code)
    except Exception:
        yun = None
    return {
        "pairs": pairs,
        "strength": strength,
        "xishen": xishen,
        "geju": geju,
        "shensha": shensha,
        "yun": yun,
    }


# ---------------------------------------------------------------------------
# 标题
# ---------------------------------------------------------------------------

_ollama_ready = _ollama_status()
_status_model = selected_model_status().get("local_model") or "未连接"
_ai_badge = f"✅ 本地 AI：{_status_model}" if _ollama_ready else "⚠️ 本地 AI 未连接"
_culture_line = culture_ui.cultural_greeting(datetime.date.today())
_hero_input = f"出生：{y:04d}-{mo:02d}-{d:02d} {h:02d}:{mi:02d}（{cal_type}）· {gender}命"
if use_true_solar:
    _hero_input += f" → 真太阳时 {y_used:04d}-{mo_used:02d}-{d_used:02d} {h_used:02d}:{mi_used:02d}"
elif cal_type == "农历" and is_leap_month:
    _hero_input += f" · 闰{mo}月"
_hero_pillars = "".join(
    f'<span class="hero-pillar" title="{title}柱"><em>{title}</em><b style="color:{WX_COLOR[GAN_WUXING[gan]]}">{gan}</b>'
    f'<b style="color:{WX_COLOR[ZHI_WUXING[zhi]]}">{zhi}</b></span>'
    for title, gan, zhi in (
        ("年", year_gan, year_zhi),
        ("月", month_gan, month_zhi),
        ("日", day_gan, day_zhi),
        ("时", time_gan, time_zhi),
    )
)
st.markdown(
    f"""
    <div class="hero-card">
        <div class="hero-seal">命理</div>
        <div class="hero-copy">
            <div class="hero-title">☯ 命理工具箱</div>
            <div class="hero-sub">八字排盘 · 紫微斗数 · 周易占卜 · 生肖命理 · 姓名命理 · 古书合参</div>
            <div class="hero-input">{_hero_input}</div>
            <div class="hero-pillars">{_hero_pillars}</div>
            <div class="hero-greeting">{_culture_line}</div>
        </div>
        <div class="status-strip">
            <span class="status-pill status-ai">{_ai_badge}</span>
            <span class="status-pill">古籍原文 {DB_STATS.get('古书条目', 0)} 条</span>
            <span class="status-pill">引擎 v{ENGINE_VERSION}</span>
            <span class="status-pill">数据 Schema v{SCHEMA_VERSION}</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

MODULES = [
    {"label": "🏠 首页总览", "desc": "统览各模块、古籍库与最近命例。"},
    {"label": "🀄 八字排盘", "desc": "四柱、五行能量、喜用神、格局、神煞、大运与流年详批。"},
    {"label": "🌀 紫微斗数", "desc": "十二宫、主星、四化、身宫、大限与流年盘。"},
    {"label": "☯ 周易占卜", "desc": "时间起卦、大衍筮法、手动六爻与卦辞。"},
    {"label": "🐉 生肖命理", "desc": "十二生肖、合冲刑害破与五行速查。"},
    {"label": "📛 姓名命理", "desc": "拆字、三才五格、康熙笔画与改名候选。"},
    {"label": "📜 古书合参", "desc": "多部古籍原文检索与出处引用。"},
    {"label": "⚖️ 流派合参", "desc": "八字五派同盘合参与重合投票。"},
    {"label": "🌅 每日运势", "desc": "今日黄历宜忌与十二生肖逐日运势。"},
    {"label": "📁 命例档案", "desc": "命例保存、搜索、编辑、归档与一键载入。"},
    {"label": "📋 综合报告", "desc": "各模块结果合成可导出的 Markdown 报告。"},
]
MODULE_LABELS = [m["label"] for m in MODULES]

if "active_module" not in st.session_state:
    st.session_state["active_module"] = "🏠 首页总览"
if st.session_state["active_module"] not in MODULE_LABELS:
    st.session_state["active_module"] = "🏠 首页总览"

if st.session_state.get("_pending_nav"):
    st.session_state["active_module"] = st.session_state["_pending_nav"]
    st.session_state["_nav_seg"] = st.session_state.pop("_pending_nav")


def _nav_commit():
    st.session_state["active_module"] = st.session_state["_nav_seg"]


st.segmented_control(
    "功能导航",
    MODULE_LABELS,
    default=st.session_state["active_module"],
    key="_nav_seg",
    on_change=_nav_commit,
    label_visibility="collapsed",
    width="stretch",
    wrap=True,
)
active_module = st.session_state["active_module"]


def _citation_block_lines(blocks):
    """把引用定位块整理成报告可直接展示的行。"""
    lines = []
    for module, keyword, ranked in blocks:
        lines.append(f"【{module}】检索词「{keyword}」")
        for entry in ranked[:2]:
            lines.append(f"- 《{entry['book']}》 · 权重 {entry['score']}")
            for item in entry["items"][:2]:
                lines.append(f"  - {item['title']}：{item['snippet']}")
    return lines


def _ensure_full_report_data():
    """综合报告进入时自动重算全量结果并缓存；不依赖先访问哪个页签。"""
    target_year = datetime.date.today().year
    name_stroke = st.session_state.get("name_stroke_system", "简体笔画")
    name_school = st.session_state.get("name_wuxing_school", "手工校订")
    gua_code = st.session_state.get("gua_code", "")
    _last_classics = st.session_state.get("classics_last_result") or {}
    _classics_fp = (
        _last_classics.get("query", ""),
        tuple(_last_classics.get("books", [])),
    )
    _fp = (
        solar.getYear(), solar.getMonth(), solar.getDay(), h_used, gender_code,
        (name or "").strip(), zi_time_mode, tz_label, use_true_solar, longitude,
        cal_type, is_leap_month, gua_code, name_stroke, name_school, target_year,
        datetime.date.today().isoformat(),
        _classics_fp,
    )
    if st.session_state.get("_full_report_fp") == _fp and st.session_state.get("full_report"):
        return st.session_state["full_report"]

    pairs = [(year_gan, year_zhi), (month_gan, month_zhi), (day_gan, day_zhi), (time_gan, time_zhi)]
    strength = analyze_strength(pairs, day_gan)
    xishen = derive_xishen(day_gan, strength["ratio"])
    geju = compute_geju(day_gan, month_zhi, [year_gan, month_gan, day_gan, time_gan])
    shensha = compute_shensha(pairs, day_gan, eight.getDayXunKong())
    counts = {w: 0 for w in WX_ORDER}
    for gan, zhi in pairs:
        counts[GAN_WUXING[gan]] += 1
        counts[ZHI_WUXING[zhi]] += 1
    pillar_relations = compute_pillar_relations(pairs)

    shishen_map = {
        "year": eight.getYearShiShenGan(),
        "month": eight.getMonthShiShenGan(),
        "day": "日主",
        "time": eight.getTimeShiShenGan(),
    }
    nayin = {
        "year": eight.getYearNaYin(),
        "month": eight.getMonthNaYin(),
        "day": eight.getDayNaYin(),
        "time": eight.getTimeNaYin(),
    }
    hide = {
        "year": eight.getYearHideGan(),
        "month": eight.getMonthHideGan(),
        "day": eight.getDayHideGan(),
        "time": eight.getTimeHideGan(),
    }
    dishi = {
        "year": eight.getYearDiShi(),
        "month": eight.getMonthDiShi(),
        "day": eight.getDayDiShi(),
        "time": eight.getTimeDiShi(),
    }
    xunkong = {
        "year": eight.getYearXunKong(),
        "month": eight.getMonthXunKong(),
        "day": eight.getDayXunKong(),
        "time": eight.getTimeXunKong(),
    }
    pillar_titles = ["年柱", "月柱", "日柱", "时柱"]
    pillar_keys = ["year", "month", "day", "time"]
    pillar_parts = []
    for title, key, (g, z) in zip(pillar_titles, pillar_keys, pairs):
        pillar_parts.append(
            f"{title}{g}{z}（{shishen_map[key]}）藏干{'、'.join(hide[key]) or '无'} "
            f"纳音{nayin[key]} 长生{dishi[key]} 旬空{xunkong[key]}"
        )
    bazi_lines = [
        f"- 四柱：{'　'.join(g + z for g, z in pairs)}",
        "  - " + "；".join(pillar_parts),
        f"- 命宫 / 胎元 / 身宫：{eight.getMingGong()} / {eight.getTaiYuan()} / {eight.getShenGong()}",
        "- 五行能量：" + "、".join(f"{w} {counts[w]}" for w in WX_ORDER),
        f"- 日主强弱：{strength['level']}（同党占比 {strength['ratio'] * 100:.0f}%）",
        "  - " + STRENGTH_LEVELS.get(strength["level"], ""),
        "  - " + WUXING.get(GAN_WUXING[day_gan], ""),
        f"- 喜用神：{'、'.join(xishen['favorite_list'])}；忌神：{'、'.join(xishen['avoid_list'])}",
        "  - " + xishen["explain"],
        "  - " + XISHEN_RULES.get(GAN_WUXING[day_gan], {}).get("解释", ""),
        f"- 格局：{geju['name']}（{geju['meaning']}）",
    ]
    if shensha:
        shensha_parts = [
            f"{it['name']}（{'、'.join(it['positions'])}）{it['meaning']}"
            for it in shensha
        ]
        bazi_lines.append("- 神煞：" + "；".join(shensha_parts))
    else:
        bazi_lines.append("- 神煞：无")
    if pillar_relations:
        bazi_lines.append("- 四柱合冲刑害：")
        bazi_lines.extend(f"  - {rel}" for rel in pillar_relations)
    else:
        bazi_lines.append("- 四柱合冲刑害：四柱之间无明显合冲刑害。")

    yun = None
    try:
        yun = eight.getYun(gender_code)
    except Exception:
        yun = None
    if yun:
        bazi_lines.append(
            f"- 大运走势：起运 {yun.getStartYear()}年{yun.getStartMonth()}月{yun.getStartDay()}日"
        )
        for dy in yun.getDaYun():
            gz = dy.getGanZhi()
            if not gz:
                continue
            info = dayun_summary(day_gan, gz, xishen)
            bazi_lines.append(f"  - {dy.getStartYear()}–{dy.getEndYear()} {gz}：{info['text']}")
        bazi_lines.append("- 流年逐年详批：")
        for dy in yun.getDaYun():
            gz = dy.getGanZhi()
            if not gz:
                continue
            for ln in dy.getLiuNian():
                detail = year_luck_details(day_gan, ln.getGanZhi(), xishen, day_zhi=day_zhi)
                bazi_lines.append(
                    f"  - {ln.getYear()}（{ln.getAge()}岁）{ln.getGanZhi()} "
                    f"{detail['十神']}/{detail['五行']}/{detail['喜忌']}：{detail['提示']}"
                )
    else:
        bazi_lines.append("- 大运走势：未计算")
    fav_guide = []
    for wx in xishen["favorite_list"]:
        g = WUXING_GUIDE.get(wx)
        if g:
            fav_guide.append(
                f"{wx}（颜色{g['颜色']}｜方位{g['方位']}｜数字{g['数字']}｜"
                f"行业{g['行业']}｜季节{g['季节']}）：宜{g['趋']}；忌{g['避']}"
            )
    bazi_lines.append("- 趋吉避凶 · 实用建议：")
    bazi_lines.extend(f"  - {line}" for line in fav_guide)
    local_reading = build_local_bazi_reading(gender, day_gan, strength, xishen, geju, shensha)
    bazi_lines.append("- 本地白话解读：")
    bazi_lines.extend(f"  - {para.strip()}" for para in local_reading.split("\n\n") if para.strip())

    ziwei_result, ziwei_err = run_ziwei(
        solar.getYear(), solar.getMonth(), solar.getDay(), h_used, gender_code,
        target_year=target_year,
    )
    ziwei_lines = None
    if ziwei_err:
        ziwei_lines = [f"- 紫微排盘失败：{ziwei_err}"]
    elif ziwei_result:
        shen_palace = palace_by_flag(ziwei_result, "isBodyPalace")
        ji_count, sha_count = count_ji_sha(ziwei_result)
        ziwei_lines = [
            f"- 五行局：{ziwei_result.get('fiveElementsClass') or '—'}；"
            f"命主：{ziwei_result.get('soul') or '—'}；身主：{ziwei_result.get('body') or '—'}",
            f"- 农历四柱：{ziwei_result.get('chineseDate') or '—'}；"
            f"生肖 / 星座：{ziwei_result.get('zodiac','')} / {ziwei_result.get('sign','')}",
            f"- 身宫：{(shen_palace or {}).get('name', '—')}",
            f"- 六吉六煞：六吉约 {ji_count} 颗，六煞约 {sha_count} 颗",
        ]
        for p in ziwei_result.get("palaces", []):
            stem = p.get("heavenlyStem", "")
            branch = p.get("earthlyBranch", "")
            detail = "；".join(_palace_star_lines(p))
            ziwei_lines.append(f"  - {p.get('name', '')}（{stem}{branch}）：{detail}")
        muts = collect_mutagen(ziwei_result)
        ziwei_lines.append("- 四化：" + ("；".join(muts) if muts else "无"))
        for d in ziwei_result.get("decadalList") or []:
            rows = decadal_list_rows(ziwei_result)
            row = next((r for r in rows if r["palaceName"] == d.get("palaceName") and r["gz"] == f"{d.get('heavenlyStem','')}{d.get('earthlyBranch','')}"), None)
            year_text = f"{row['age']}岁（{row['year']}）" if row else "—"
            ziwei_lines.append(
                f"  - 大限 {d.get('palaceName','')} {d.get('heavenlyStem','')}{d.get('earthlyBranch','')} "
                f"{year_text}：{ziwei_analysis.decadal_plain(ziwei_result, d)}"
            )
        yearly = ziwei_result.get("yearly") or {}
        liunian_age = int(target_year) - solar.getYear() + 1
        ziwei_lines.append(
            f"- 流年盘：{ziwei_analysis.yearly_plain(ziwei_result, target_year, liunian_age)}"
        )
        ziwei_lines.extend(ziwei_analysis.yearly_trine_summary_lines(ziwei_result))

    animal = ZHI_ANIMAL[year_zhi]
    sx_zhi = SHENGXIAO[animal][0]
    att = zhi_atts[sx_zhi]
    shengxiao_lines = [
        f"- 生肖：{animal}（年支 {sx_zhi} · 五行 {SHENGXIAO[animal][1]}）",
        f"- 详解：{SHENGXIAO[animal][2]}",
    ]
    for aspect, content in SHENGXIAO_FULL.get(animal, {}).items():
        shengxiao_lines.append(f"  - {aspect}：{content}")
    shengxiao_lines.append(
        f"- 相合：三合 {_sx_report_names(att.get('合'))}；六合 {_sx_report_names(att.get('六'))}；"
        f"三会 {_sx_report_names(att.get('会'))}"
    )
    shengxiao_lines.append(
        f"- 冲刑害破：冲 {_sx_report_names(att.get('冲'))}；刑 {_sx_report_names(att.get('刑'))}；"
        f"被刑 {_sx_report_names(att.get('被刑'))}；害 {_sx_report_names(att.get('害'))}；"
        f"破 {_sx_report_names(att.get('破'))}"
    )

    name_lines = None
    if (name or "").strip():
        name_analysis = analyze_name(name, xishen, stroke_system=name_stroke, wuxing_school=name_school)
        name_lines = [
            f"- 姓名：{name}（{name_stroke} · 五行流派 {name_school}）",
            f"- 结构：姓氏「{name_analysis['surname']}」"
            f"（{'复姓' if name_analysis['surname_len'] == 2 else '单姓'}）名字「{name_analysis['given'] or '—'}」",
            "- 拆字五行：",
        ]
        for r in name_analysis["rows"]:
            name_lines.append(
                f"  - {r['字']}（部首 {r.get('部首', '—')} · 五行 {r['五行']} · "
                f"笔画 {r['笔画']}）{r['关系']}：{r['说明']}"
            )
        if name_analysis.get("wuge"):
            wuge_parts = []
            for key, val in name_analysis["wuge"].items():
                luck = wuge_luck(val)
                wuge_parts.append(
                    f"{key}{val}（{luck['label'] if luck else '未收录'}）"
                )
            name_lines.append("- 三才五格：" + "　".join(wuge_parts))
        else:
            name_lines.append("- 三才五格：未收录（部分用字笔画未收录或字数不符合常见结构，不强行推算）")
        name_lines.append(f"- 结论：{name_analysis['overall']}")
        if name_analysis.get("warnings"):
            name_lines.append("- 提示：" + "；".join(name_analysis["warnings"]))
        suggestions = name_suggestions(
            name_analysis["chars"], xishen["favorite_list"], xishen["avoid_list"],
            name_stroke, name_school, limit=16,
        )
        if suggestions:
            name_lines.append(
                "- 用字参考（补喜用）：" + "　".join(
                    f"{s['字']}（{s['五行']}·{s['笔画']}画）" for s in suggestions
                )
            )
        combos = name_combination_suggestions(
            name_analysis["chars"], xishen["favorite_list"], xishen["avoid_list"],
            name_stroke, name_school,
        )
        if combos:
            name_lines.append("- 改名 / 取名候选：")
            for combo in combos:
                wuge_text = "　".join(f"{key}{value}" for key, value in combo["五格"].items())
                name_lines.append(
                    f"  - {name_analysis['surname']}{combo['名']}（五行 {combo['五行']} · "
                    f"{combo['吉数']}吉 / {combo['半吉数']}半吉 / {combo['凶数']}凶 · 音律 {combo['音律']}）"
                    f"　{wuge_text}"
                )

    zhouyi_lines = ["- 未起卦（在周易占卜页点击「起卦 / 解卦」后会自动纳入本报告）。"]
    if st.session_state.get("gua_code") and st.session_state.get("gua_details"):
        details = st.session_state["gua_details"]
        code, ben, zhi, yao_results, explain = details[0], details[1], details[2], details[3], details[4]
        dong = [YAO_POS[i] for i, v in enumerate(code) if v in ("6", "9")]
        zhouyi_lines = [
            f"- 本卦 / 之卦：{ben} 之 {zhi}（卦码 {code}）",
            f"- 动爻：{'、'.join(dong) if dong else '无（静卦）'}",
            f"- 卦辞：{yao_results.get(7, '')}",
        ]
        if explain:
            zhouyi_lines.append("- 断卦提示：")
            for item in explain:
                if isinstance(item, str) and item.strip():
                    zhouyi_lines.append(f"  - {item}")
        zhouyi_lines.append("- 六爻爻辞：")
        for i in range(1, 7):
            mark = "（动）" if code[i - 1] in ("6", "9") else ""
            zhouyi_lines.append(f"  - {YAO_POS[i-1]}{mark}　{yao_results.get(i, '')}")
        ben_row = db.fetch_one("kb_gua64", "name", ben)
        zhi_row = db.fetch_one("kb_gua64", "name", zhi)
        zhouyi_lines.append(
            f"- 本卦白话：{ben_row['meaning'] if ben_row else GUA64.get(ben, '')}"
        )
        zhouyi_lines.append(
            f"- 之卦白话：{zhi_row['meaning'] if zhi_row else GUA64.get(zhi, '')}"
        )

    schools_lines = _school_report_lines(pairs, yun)

    fortune = daily_fortune.daily_fortune()
    _df_ov = fortune["overview"]
    daily_fortune_lines = [
        f"- 日期：{_df_ov['date']}（{_df_ov['week']}）{_df_ov['lunar']}",
        f"- 干支：年柱 {_df_ov['year_gz']}　月柱 {_df_ov['month_gz']}　"
        f"日柱 {_df_ov['day_gz']}（日生肖 {_df_ov['day_animal']}）",
        f"- 宜：{'、'.join(_df_ov['yi']) or '无'}",
        f"- 忌：{'、'.join(_df_ov['ji']) or '无'}",
        f"- 吉神：{'、'.join(_df_ov['jishen']) or '无'}；凶煞：{'、'.join(_df_ov['xiongsha']) or '无'}",
        f"- 神煞方位：{'、'.join(f'{_k} {_v}' for _k, _v in _df_ov['positions'].items() if _v)}",
        f"- 二十八宿值日：{_df_ov['xiu']['name']}宿（{_df_ov['xiu']['luck']}）{_df_ov['xiu']['song']}",
        f"- 建除值神：{_df_ov['zhi_xing']['value']}（{_df_ov['zhi_xing']['info'].get('吉凶', '—')}）"
        f"{_df_ov['zhi_xing']['info'].get('说', '')}",
        f"- 值日天神：{_df_ov['tian_shen']['name']}（{_df_ov['tian_shen']['type']}·"
        f"{_df_ov['tian_shen']['luck']}）{_df_ov['tian_shen']['info'].get('说', '')}",
        f"- 彭祖百忌：{_df_ov['pengzu']['gan']['text']}；{_df_ov['pengzu']['zhi']['text']}",
        f"- 日禄：{_df_ov['day_lu']['text']}；日纳音：{_df_ov['day_na_yin']['text']}；"
        f"冲生肖：{_df_ov['day_chong_shengxiao']}；日煞方：{_df_ov['day_sha']}",
        "- 十二生肖逐日运势：",
    ]
    for _a in fortune["animals"]:
        _plan = _a.get("plan") or {}
        _plan_yi = "、".join(_plan.get("yi") or []) or "无"
        _plan_ji = "、".join(_plan.get("ji") or []) or "无"
        daily_fortune_lines.append(
            f"  - {_a['animal']}（{_a['rating']}）{_a['advice']}；"
            f"宜：{_plan_yi}；忌：{_plan_ji}"
        )

    if _last_classics.get("query"):
        _classics_books = _last_classics.get("books") or []
        classics_lines = [
            f"- 检索词：{_last_classics['query']}",
            "- 命中典籍：" + ("、".join(f"《{b}》" for b in _classics_books) if _classics_books else "无"),
        ]
        _classics_schools = _last_classics.get("school_summary") or []
        if len(_classics_schools) > 1:
            classics_lines.append("- 按流派聚合：")
            for _g in _classics_schools:
                classics_lines.append(
                    f"  - {_g['school']}：《{'》《'.join(_g['books'])}》"
                    f" 命中 {_g['hit_count']} 条 / {_g['title_count']} 章"
                )
            classics_lines.append("  - 提示：多流派均有收录仅说明覆盖范围，不构成观点互证。")
    else:
        classics_lines = [
            "- 未检索（在古书合参页输入关键词并搜索后自动纳入本报告）。",
        ]

    citation_blocks = _build_report_citation_blocks(
        {"pairs": pairs, "xishen": xishen, "geju": geju, "shensha": shensha},
        ziwei_result,
        {"animal": animal, "zhi": sx_zhi, "element": SHENGXIAO[animal][1]},
        {"analysis": name_analysis} if name_lines else None,
    )
    citations = _citation_block_lines(citation_blocks)

    report = {
        "bazi": bazi_lines,
        "ziwei": ziwei_lines,
        "shengxiao": shengxiao_lines,
        "name": name_lines,
        "zhouyi": zhouyi_lines,
        "schools": schools_lines,
        "daily_fortune": daily_fortune_lines,
        "classics": classics_lines,
        "citations": citations,
        "citation_blocks": citation_blocks,
        "modules": {
            "八字": True,
            "紫微": bool(ziwei_lines and not ziwei_err),
            "生肖": True,
            "姓名": bool(name_lines),
            "周易": bool(st.session_state.get("gua_code") and st.session_state.get("gua_details")),
            "流派合参": True,
            "每日运势": True,
            "古书合参": bool(_last_classics.get("query")),
        },
    }
    st.session_state["full_report"] = report
    st.session_state["_full_report_fp"] = _fp
    return report


def _sx_report_names(value):
    """把生肖关系值转成动物名列表；与报告页 _sx_names 等价，供全量构建复用。"""
    if isinstance(value, tuple):
        return "、".join(shengxiaos[v] for v in value)
    if value:
        return shengxiaos[value]
    return "—"


def _school_report_lines(pairs, yun):
    """八字五派合参的报告行；保持与流派合参页一致的口径。"""
    school_outputs, school_chart = schools.run_all_schools(pairs)
    weights = {w["school"]: w["weight"] for w in db.list_school_weights()}
    lines = []
    for out in school_outputs:
        meta = schools.SCHOOL_META[out["school"]]
        lines.append(f"- {meta['名称']}（{meta['引用']}）")
        for dim_name in ("身强弱", "用神", "格局", "神煞"):
            dim = out.get(dim_name)
            if not dim:
                continue
            value = "、".join(dim["value"]) if isinstance(dim["value"], list) else dim["value"]
            lines.append(f"  - {dim_name}：{value}（{dim['basis']}；{dim['cites']}）")
    strength_outputs = []
    for out in school_outputs:
        dim = out.get("身强弱")
        if dim:
            strength_outputs.append({"school": out["school"], "身强弱": {"value": schools.norm_strength(dim["value"]), "basis": dim["basis"]}})
    strength_vote = schools.categorical_vote(strength_outputs, "身强弱", weights)
    strength_level = schools.level_from_confidence(strength_vote["confidence"], strength_vote["voter_count"])
    lines.append(
        f"- 身强弱（投票）：{strength_vote['winner']}（{strength_vote['voter_count']} 派参与，"
        f"置信{strength_level}，重合度 {strength_vote['confidence']*100:.0f}%）"
    )
    ys = schools.yongshen_consensus(school_outputs, weights)
    if ys["ranked"]:
        parts = []
        for wx, sup in ys["ranked"]:
            tag = "高置信" if sup >= 2 else "单派主张"
            parts.append(f"{wx}（支持 {sup:.1f}，{tag}）")
        lines.append(f"- 用神（五行聚合）：{'、'.join(parts)}")
    geju_vote = schools.categorical_vote(school_outputs, "格局", weights)
    if geju_vote["winner"]:
        lines.append(f"- 格局（投票）：{geju_vote['winner']}（置信{schools.level_from_confidence(geju_vote['confidence'], geju_vote['voter_count'])}）")
    shensha_vote = schools.categorical_vote(school_outputs, "神煞", weights)
    if shensha_vote["winner"]:
        lines.append(f"- 神煞吉凶（投票）：{shensha_vote['winner']}（神煞派）")
    if yun:
        lines.append("- 大运吉凶 · 五派对照：")
        try:
            for dy in yun.getDaYun()[:8]:
                gz = dy.getGanZhi()
                if not gz:
                    continue
                vs = schools.verdicts(school_chart, gz)
                score = 0.0
                for school_key, verdict in vs.items():
                    w = weights.get(school_key, 1.0)
                    score += w if verdict == "吉" else (-w if verdict == "凶" else 0.0)
                consensus = "吉" if score > 0 else ("凶" if score < 0 else "平")
                detail = "；".join(
                    f"{schools.SCHOOL_META[k]['名称']}{v}" for k, v in vs.items()
                )
                lines.append(
                    f"  - {dy.getStartYear()}–{dy.getEndYear()} {gz}：{consensus}（{detail}）"
                )
        except Exception:
            pass
    return lines


# ---------------------------------------------------------------------------
# 首页总览
# ---------------------------------------------------------------------------

if active_module == "🏠 首页总览":
    st.subheader("🏠 首页总览")
    st.caption("一个入口，统览八字、紫微、周易、生肖、姓名与古书合参；点击上方页签进入对应模块。")

    _home_books = len(db.list_classic_books())
    _home_classics = db.count("classics")
    _home_profiles = db.count("history")
    _home_ai_ready = _ollama_status()
    _home_m1, _home_m2, _home_m3, _home_m4 = st.columns(4)
    _home_m1.metric("收录典籍", f"{_home_books} 部")
    _home_m2.metric("原文条目", f"{_home_classics} 条")
    _home_m3.metric("命例档案", f"{_home_profiles} 条")
    _home_m4.metric("本地 AI", "已连接" if _home_ai_ready else "未连接")

    _home_fortune = daily_fortune.daily_fortune()
    _home_fov = _home_fortune["overview"]
    _home_best = max(_home_fortune["animals"], key=lambda a: a["score"])
    _home_worst = min(_home_fortune["animals"], key=lambda a: a["score"])
    st.markdown("#### 🌅 今日运势")
    _home_fortune_col, _home_fortune_btn_col = st.columns([3, 1])
    with _home_fortune_col:
        st.markdown(
            f"""
            <div class="mystic-card" style="margin:4px 0;">
              <div style="color:#3a2f22;font-weight:700;">{_home_fov['date']}　{_home_fov['lunar']}</div>
              <div style="margin-top:6px;color:#6b5d3f;line-height:1.9;">
                <span class="chip">日柱 {_home_fov['day_gz']}</span>
                <span class="chip">日生肖 {_home_fov['day_animal']}</span>
                <span class="chip">宜 {'、'.join(_home_fov['yi'][:3]) or '无'}</span>
                <span class="chip" style="border-color:rgba(176,58,46,.35);color:#a04a1f;">忌 {'、'.join(_home_fov['ji'][:3]) or '无'}</span>
              </div>
              <div style="margin-top:8px;color:#5c5240;font-size:13px;line-height:1.8;">
                今日较旺：<b>{_home_best['animal']}（{_home_best['rating']}）</b> ·
                今日需谨慎：<b>{_home_worst['animal']}（{_home_worst['rating']}）</b>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with _home_fortune_btn_col:
        st.write("")
        if st.button("🌅 查看全部", key="home_daily_fortune", width="stretch"):
            st.session_state["active_module"] = "🌅 每日运势"
            st.session_state["_nav_seg"] = "🌅 每日运势"
            st.rerun()

    _home_modules = [m for m in MODULES if m["label"] != "🏠 首页总览"]
    _home_cols = st.columns(3)
    for _idx, _m in enumerate(_home_modules):
        with _home_cols[_idx % 3]:
            with st.container(border=True):
                if st.button(_m["label"], key=f"home_module_{_idx}", width="stretch"):
                    st.session_state["active_module"] = _m["label"]
                    st.session_state["_nav_seg"] = _m["label"]
                    st.rerun()
                st.caption(_m["desc"])

    _home_conn = db.get_conn()
    _home_school_rows = _home_conn.execute(
        "SELECT school, COUNT(*) AS n FROM classics "
        "WHERE school IS NOT NULL AND school != '' "
        "GROUP BY school ORDER BY n DESC"
    ).fetchall()
    _home_conn.close()
    _home_school_chips = "".join(
        f'<span class="chip">《{r["school"]}》 {r["n"]} 条</span>'
        for r in _home_school_rows
    ) or '<span class="chip">暂无流派标注</span>'
    st.markdown("#### 古籍库概览")
    st.markdown(
        f'<div class="mystic-card" style="margin-top:4px;">'
        f'<p><b>{_home_books}</b> 部典籍 · <b>{_home_classics}</b> 条原文</p>'
        f'<div>{_home_school_chips}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    st.markdown("#### 最近命例")
    _home_recent = db.list_history(limit=5)
    if not _home_recent:
        st.caption("暂无命例。完成排盘后在各页签点击「保存」，这里会显示最近记录。")
    else:
        for _recent in _home_recent:
            _recent = dict(_recent)
            try:
                _payload = json.loads(_recent["payload"]) if isinstance(_recent["payload"], str) else _recent["payload"]
            except Exception:
                _payload = {}
            _has_form = bool((_payload or {}).get("form"))
            try:
                _recent_tags = [str(t) for t in (json.loads(_recent.get("tags") or "[]") or []) if str(t).strip()]
            except Exception:
                _recent_tags = []
            _recent_tag_text = "　" + " ".join(f"`{t}`" for t in _recent_tags) if _recent_tags else ""
            _recent_col, _recent_btn = st.columns([5, 1])
            _recent_col.markdown(
                f"**[{_recent['module']}] {_recent['name'] or '未命名'}** · "
                f"{_recent['created_at']}{_recent_tag_text}"
            )
            if _has_form and _recent_btn.button("载入", key=f"home_load_{_recent['id']}", width="stretch"):
                st.session_state["_pending_form"] = _payload.get("form")
                st.rerun()

    st.markdown("#### 快速开始")
    st.markdown(
        "1. 左侧填写出生日期、时间、出生地与子时流派。\n"
        "2. 到「八字排盘」看四柱与大运，到「紫微斗数」看命盘。\n"
        "3. 需要古籍依据时，进入「古书合参」输入关键词检索原文。\n"
        "4. 完成后到「综合报告」导出 Markdown。"
    )

    st.markdown("#### 常见问题")
    with st.expander("❓ 命理结果是绝对的吗？"):
        st.write("不是。八字、紫微等均基于传统历法与流派规则推算，属于传统文化参考，不能替代现实决策。")
    with st.expander("❓ 为什么同一个生辰在不同工具里结果会不同？"):
        st.write("常见原因包括公历/农历换算、早子时/晚子时流派、真太阳时与出生地经度差异。建议先统一这些选项再对比。")
    with st.expander("❓ 真太阳时修正会改变四柱吗？"):
        st.write("会。经度与均时差会前后平移出生时刻，当跨日或跨时辰时，日柱或时柱可能随之改变，属正常现象。")
    with st.expander("❓ 古籍引用是怎么来的？"):
        st.write("由本地古籍库按关键词或流派检索原文，仅供佐证研读；「命中最多」只表示本库收录量，不等于该流派结论更强。")
    with st.expander("❓ 我的数据会上传吗？"):
        st.write("默认全部在本机完成。只有手动开启「允许联网 AI 备用」且本地模型不可用时，才会调用远程接口并发送命盘数据。")


# ---------------------------------------------------------------------------
# 每日运势
# ---------------------------------------------------------------------------

if active_module == "🌅 每日运势":
    st.subheader("🌅 每日运势")
    st.caption("今日黄历宜忌与十二生肖逐日运势，全部由本地规则生成，仅供传统文化参考。")

    pick_col, _ = st.columns([1, 2])
    with pick_col:
        df_date = st.date_input("选择日期", value=datetime.date.today(), key="daily_fortune_date")
    fortune = daily_fortune.daily_fortune(df_date)
    ov = fortune["overview"]

    rating_colors = {
        "大吉": "#2f7d63", "吉": "#4c9a72", "平": "#8a7b63",
        "平偏阻": "#c98a2b", "小凶": "#c0523d", "凶": "#b03a2e",
    }

    def _fortune_chip(label):
        color = rating_colors.get(label, "#8a7b63")
        return (
            f'<span style="display:inline-block;color:{color};border:1px solid {color};'
            f'border-radius:999px;padding:2px 12px;font-size:12px;font-weight:700;">{label}</span>'
        )

    st.markdown(
        f"""
        <div class="mystic-card" style="margin-top:6px;">
          <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:baseline;">
            <span style="font-size:22px;font-weight:700;color:#3a2f22;">{ov['date']}</span>
            <span style="color:#8a7b63;">{ov['week']}</span>
            <span style="color:#b03a2e;font-weight:700;">{ov['lunar']}</span>
          </div>
          <div style="margin-top:8px;color:#6b5d3f;line-height:1.9;">
            <span class="chip">年柱 {ov['year_gz']}</span>
            <span class="chip">月柱 {ov['month_gz']}</span>
            <span class="chip">日柱 {ov['day_gz']}</span>
            <span class="chip">日生肖 {ov['day_animal']}</span>
            <span class="chip">节气 {ov['jieqi']}</span>
          </div>
          <div style="margin-top:6px;color:#5c5240;font-size:13px;line-height:1.9;">
            日干五行 <b>{ov['day_gan_wx']}</b> · 日支五行 <b>{ov['day_zhi_wx']}</b> ·
            今日幸运：颜色 {ov['lucky'].get('颜色','—')} · 数字 {ov['lucky'].get('数字','—')} · 方位 {ov['lucky'].get('方位','—')}
          </div>
          <div style="margin-top:6px;color:#5c5240;font-size:13px;line-height:1.9;">
            神煞方位：{' · '.join(f"{_k} <b>{_v}</b>" for _k, _v in ov['positions'].items() if _v)}
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    yi_chips = "".join(f'<span class="chip">{x}</span>' for x in ov["yi"]) or '<span class="chip">无</span>'
    ji_chips = "".join(f'<span class="chip" style="border-color:rgba(176,58,46,.35);color:#a04a1f;">{x}</span>' for x in ov["ji"]) or '<span class="chip">无</span>'
    st.markdown("#### 📜 今日黄历宜忌")
    st.markdown(
        f"""
        <div class="mystic-card">
          <p style="margin:0 0 4px;color:#2f7d63;font-weight:700;">宜</p>
          <div>{yi_chips}</div>
          <p style="margin:12px 0 4px;color:#b03a2e;font-weight:700;">忌</p>
          <div>{ji_chips}</div>
          <p style="margin:12px 0 4px;color:#8a6d1f;font-weight:700;">吉神 · 凶煞</p>
          <div style="color:#6b5d3f;line-height:1.9;">
            <span>吉神：{'、'.join(ov['jishen']) or '无'}</span><br/>
            <span>凶煞：{'、'.join(ov['xiongsha']) or '无'}</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("#### 🏮 二十八宿值日")
    st.caption("传统黄历二十八宿值日吉凶歌诀，仅供民俗参考。")
    st.markdown(
        f"""
        <div class="mystic-card" style="margin-top:6px;">
          <div style="font-size:16px;font-weight:700;color:#3a2f22;">{ov['xiu']['name']}宿 · {ov['xiu']['luck']}</div>
          <div style="margin-top:6px;color:#6b5d3f;line-height:1.9;">{ov['xiu']['song']}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("#### 📿 择日神煞 · 古书规划")
    st.caption("按建除十二神、黄黑道十二神、彭祖百忌等传统择日原则今译整理；「引」为参考典籍，不冒充古籍原文。")

    def _jp_chip(label):
        color = {
            "吉": "#2f7d63", "平": "#8a6d1f", "凶": "#b03a2e", "—": "#8a7b63",
        }.get(label, "#8a7b63")
        return (
            f'<span style="display:inline-block;color:{color};border:1px solid {color};'
            f'border-radius:999px;padding:2px 12px;font-size:12px;font-weight:700;">{label}</span>'
        )

    zx = ov.get("zhi_xing", {})
    zx_info = zx.get("info", {}) or {}
    ts = ov.get("tian_shen", {})
    ts_info = ts.get("info", {}) or {}
    pz = ov.get("pengzu", {})
    pz_gan = pz.get("gan", {}) or {}
    pz_zhi = pz.get("zhi", {}) or {}
    day_lu = ov.get("day_lu", {}) or {}
    day_na_yin = ov.get("day_na_yin", {}) or {}
    st.markdown(
        f"""
        <div class="mystic-card" style="margin-top:6px;line-height:1.9;">
          <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:baseline;">
            <span style="font-size:18px;font-weight:700;color:#3a2f22;">建除值神 · {zx.get('value', '—')}</span>
            {_jp_chip(zx_info.get('吉凶', '—'))}
            <span style="color:#8a7b63;font-size:12px;">{zx.get('cite', '')}</span>
          </div>
          <div style="color:#6b5d3f;margin-top:4px;">{zx_info.get('说', '')}</div>
          <div style="color:#5c5240;font-size:13px;margin-top:4px;">
            宜：{('、'.join(zx_info.get('宜', [])) if zx_info.get('宜') else '无')} ·
            忌：{('、'.join(zx_info.get('忌', [])) if zx_info.get('忌') else '无')}
          </div>
          <div style="margin-top:12px;display:flex;flex-wrap:wrap;gap:8px;align-items:baseline;">
            <span style="font-size:18px;font-weight:700;color:#3a2f22;">值日天神 · {ts.get('name', '—')}</span>
            <span style="color:#8a6d1f;font-weight:700;">{ts.get('type', '—')}</span>
            {_jp_chip(ts.get('luck', '—'))}
            <span style="color:#8a7b63;font-size:12px;">{ts.get('cite', '')}</span>
          </div>
          <div style="color:#6b5d3f;margin-top:4px;">{ts_info.get('说', '')}</div>
          <div style="margin-top:12px;color:#5c5240;">
            <div><b>彭祖百忌 · 日干</b>：{pz_gan.get('text') or '—'}</div>
            <div><b>彭祖百忌 · 日支</b>：{pz_zhi.get('text') or '—'}</div>
            <div style="color:#8a7b63;font-size:12px;">{pz.get('cite', '')}</div>
          </div>
          <div style="margin-top:10px;color:#5c5240;font-size:13px;">
            日禄：<b>{day_lu.get('text') or '—'}</b> ·
            日纳音：<b>{day_na_yin.get('text') or '—'}</b> ·
            冲生肖：<b>{ov.get('day_chong_shengxiao') or '—'}</b> ·
            日煞方：<b>{ov.get('day_sha') or '—'}</b>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("#### 🐾 十二生肖 · 今日运势")
    st.caption("按「日支 vs 生肖支」的六合、三合、相冲、相刑、相害、相破关系推算；大吉 / 凶为逐日参考，不构成决策建议。")
    _benming = ZHI_ANIMAL.get(year_zhi, "")
    _df_scope = st.radio(
        "生肖范围",
        ["全部生肖", f"只看本命生肖（{_benming or '未填'}）"],
        horizontal=True,
        key="daily_fortune_scope",
    )
    if _df_scope.startswith("只看本命") and _benming:
        visible_animals = [a for a in fortune["animals"] if a["animal"] == _benming]
    elif _df_scope.startswith("只看本命"):
        visible_animals = []
        st.info("请先在左侧填写出生信息，即可只看本命生肖。")
    else:
        visible_animals = fortune["animals"]
    animal_cols = st.columns(1 if len(visible_animals) == 1 else 3)
    for idx, item in enumerate(visible_animals):
        color = rating_colors.get(item["rating"], "#8a7b63")
        _plan = item.get("plan") or {}
        _plan_yi = "、".join(_plan.get("yi") or []) or "—"
        _plan_ji = "、".join(_plan.get("ji") or []) or "—"
        _plan_cite = _plan.get("cite") or ""
        with animal_cols[idx % 3]:
            st.markdown(
                f"""
                <div class="mystic-card" style="margin:4px 0;text-align:center;border-top:3px solid {color};">
                  <div style="font-size:16px;font-weight:700;color:#3a2f22;">{item['animal']} <span style="color:#8a7b63;font-weight:400;font-size:12px;">{item['element']}</span></div>
                  <div style="margin:6px 0;">{_fortune_chip(item['rating'])}</div>
                  <div style="color:#5c5240;font-size:12px;line-height:1.7;min-height:34px;">{item['advice']}</div>
                  <div style="margin-top:4px;color:#6b5d3f;font-size:11px;line-height:1.7;">{item['relation_text']}</div>
                  <div style="margin-top:6px;color:#2f7d63;font-size:11px;line-height:1.6;text-align:left;">宜：{_plan_yi}</div>
                  <div style="margin-top:2px;color:#b03a2e;font-size:11px;line-height:1.6;text-align:left;">忌：{_plan_ji}</div>
                  <div style="margin-top:6px;color:#8a6d1f;font-size:11px;">{item['lucky']}</div>
                  <div style="margin-top:4px;color:#a89a7a;font-size:11px;">依据：{item['cite']}{('；' + _plan_cite) if _plan_cite else ''}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("#### 📚 古籍佐证")
    st.caption("每日吉凶由「日支 vs 生肖支」的合冲刑害破关系推算；下方按关系词检索本地古籍原文，供核对依据。")
    with st.expander("六合 / 三合 / 冲 / 刑 / 害 / 破 · 原文出处", expanded=False):
        for _rel_name in ("六合", "三合", "相冲", "相刑", "相害", "相破"):
            _rel_hits = db.rank_classic_hits(db.search_classics(_rel_name, context_chars=40))
            if not _rel_hits:
                continue
            _rel_book = _rel_hits[0]["book"]
            _rel_item = _rel_hits[0]["items"][0]
            st.markdown(f"**{_rel_name}** · 《{_rel_book}》·{_rel_item['title']}")
            st.markdown(f"> {_rel_item['snippet']}")

    with st.expander("建除 / 黄黑道 / 彭祖百忌 / 二十八宿 · 本地库原文与义疏", expanded=False):
        _zeji_terms = ["建除", "黄道", "黑道", "彭祖百忌", "二十八宿"]
        if zx.get("value"):
            _zeji_terms.append(zx["value"])
        if ts.get("name"):
            _zeji_terms.append(ts["name"])
        if ov.get("xiu", {}).get("name"):
            _zeji_terms.append(ov["xiu"]["name"])
        _zeji_blocks = []
        _zeji_seen = set()
        for _term in _zeji_terms:
            for _entry in db.rank_classic_hits(db.search_classics(_term, context_chars=60))[:2]:
                _item = _entry["items"][0]
                _key = (_term, _entry["book"], _item["title"], _item["snippet"])
                if _key in _zeji_seen:
                    continue
                _zeji_seen.add(_key)
                _zeji_blocks.append(
                    (_term, _entry["book"], _item["title"], _item["snippet"], _entry.get("source_label") or "")
                )
        if not _zeji_blocks:
            st.info("本地古书库暂无择日类条目命中，以上择日依据为知识表义疏引用。")
        else:
            st.caption("「彭祖百忌」为通行本公版文本；「建除十二神」「黄黑道十二神」为今译整理，来源标注已注明。")
            for _term, _book, _title, _snippet, _src in _zeji_blocks:
                st.markdown(f"**{_term}** · 《{_book}》·{_title}（{_src}）")
                st.markdown(f"> {_snippet}")

    save_df_col, _ = st.columns([1, 2])
    if save_df_col.button("💾 保存此日运势为命例", width="stretch", key="daily_fortune_save"):
        try:
            df_payload = {
                "schema_version": SCHEMA_VERSION,
                "engine_version": ENGINE_VERSION,
                "module": "每日运势",
                "date": ov["date"],
                "overview": ov,
                "animals": fortune["animals"],
            }
            df_hid = db.save_history(
                "每日运势",
                df_payload,
                name=f"每日运势 {ov['date']}",
                category="每日运势",
                note=f"{ov['lunar']} · 日柱 {ov['day_gz']} · 日生肖 {ov['day_animal']}",
                tags=["每日运势", ov["day_gz"]],
            )
            st.success(f"已保存为命例 #{df_hid}，可在「📁 命例档案」页检索、归档或导出。")
        except Exception as exc:  # noqa: BLE001
            st.error(f"保存失败：{exc}")


# ---------------------------------------------------------------------------
# 命例档案
# ---------------------------------------------------------------------------

if active_module == "📁 命例档案":
    st.subheader("📁 命例档案")
    st.caption("搜索、查看、编辑、删除本地保存的命例记录。")

    profile_quick = st.radio(
        "快捷时间",
        ["全部", "今天", "近7天", "近30天", "近90天"],
        index=0,
        horizontal=True,
        key="profile_quick_date",
    )
    quick_today = datetime.date.today()
    if profile_quick == "今天":
        quick_from = quick_today
        quick_to = quick_today
    elif profile_quick == "近7天":
        quick_from = quick_today - datetime.timedelta(days=6)
        quick_to = quick_today
    elif profile_quick == "近30天":
        quick_from = quick_today - datetime.timedelta(days=29)
        quick_to = quick_today
    elif profile_quick == "近90天":
        quick_from = quick_today - datetime.timedelta(days=89)
        quick_to = quick_today
    else:
        quick_from = None
        quick_to = None

    profile_query = st.text_input("搜索（姓名 / 分类 / 备注 / 内容）", key="profile_search")
    profile_term = profile_query.strip()
    module_options = ["全部"] + db.list_history_modules()
    profile_module = st.selectbox("按模块筛选", module_options, key="profile_module")
    profile_category = st.text_input("按分类筛选", value="", key="profile_category")
    profile_tags_filter = st.multiselect(
        "按标签筛选（任一命中）",
        options=db.list_history_tags(),
        key="profile_tags_filter",
        help="选择后仅显示带任一所选标签的命例。",
    )
    date_col1, date_col2, order_col, status_col = st.columns(4)
    manual_dates_disabled = profile_quick != "全部"
    profile_date_from = date_col1.date_input(
        "保存起始日期", value=None, key="profile_date_from", disabled=manual_dates_disabled
    )
    profile_date_to = date_col2.date_input(
        "保存截止日期", value=None, key="profile_date_to", disabled=manual_dates_disabled
    )
    profile_order = order_col.selectbox("排序", ["最新优先", "最早优先"], key="profile_order")
    profile_archived = status_col.selectbox(
        "归档状态", ["未归档", "已归档", "全部"], key="profile_archived"
    )
    filter_date_from = (
        quick_from if quick_from else (profile_date_from.isoformat() if profile_date_from else None)
    )
    filter_date_to = (
        quick_to if quick_to else (profile_date_to.isoformat() if profile_date_to else None)
    )
    profile_rows = db.filter_history(
        term=profile_term or None,
        module=None if profile_module == "全部" else profile_module,
        category=profile_category.strip() or None,
        tags=profile_tags_filter or None,
        date_from=filter_date_from,
        date_to=filter_date_to,
        order="oldest" if profile_order == "最早优先" else "newest",
        archived=None if profile_archived == "全部" else (profile_archived == "已归档"),
        limit=200,
    )

    with st.expander("📥 导入命例 JSON"):
        st.caption("支持本工具导出的 JSON，或单条命例 JSON；导入为新增记录，不覆盖已有记录。")
        uploaded_profile = st.file_uploader(
            "选择 JSON 文件",
            type=["json"],
            key="profile_import_upload",
        )
        if uploaded_profile is not None:
            try:
                raw_profile_json = uploaded_profile.getvalue().decode("utf-8")
            except UnicodeDecodeError:
                raw_profile_json = uploaded_profile.getvalue().decode("utf-8-sig", errors="replace")
            import_profiles, import_error = profile_export.parse_profiles_json(raw_profile_json)
            if import_error:
                st.error(f"解析失败：{import_error}")
            else:
                st.success(f"解析到 {len(import_profiles)} 条命例，确认后导入。")
                if st.button("确认导入", key="profile_import_btn", width="stretch"):
                    imported_count = 0
                    for prof in import_profiles:
                        db.save_history(
                            prof["module"],
                            prof["payload"],
                            name=prof["name"],
                            category=prof["category"],
                            note=prof["note"],
                            tags=prof.get("tags") or [],
                        )
                        imported_count += 1
                    st.session_state.pop("profile_import_upload", None)
                    st.success(f"已导入 {imported_count} 条命例。")
                    st.rerun()

    if not profile_rows:
        st.info("暂无命例记录。可在八字 / 周易 / 紫微 / 姓名各页签点击「保存」后，在这里统一管理。")
    else:
        st.caption(f"共 {len(profile_rows)} 条记录")
        profile_dicts = [dict(row) for row in profile_rows]
        export_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        export_col_csv, export_col_md, export_col_json = st.columns(3)
        export_col_csv.download_button(
            "⬇ 导出 CSV",
            data=profile_export.history_rows_to_csv(profile_dicts),
            file_name=f"命例档案_{export_stamp}.csv",
            mime="text/csv",
            width="stretch",
        )
        export_col_md.download_button(
            "⬇ 导出 Markdown",
            data=profile_export.history_rows_to_markdown(profile_dicts),
            file_name=f"命例档案_{export_stamp}.md",
            mime="text/markdown",
            width="stretch",
        )
        export_col_json.download_button(
            "⬇ 导出 JSON（可再导入）",
            data=profile_export.history_rows_to_json(profile_dicts),
            file_name=f"命例档案_{export_stamp}.json",
            mime="application/json",
            width="stretch",
        )
        delete_candidates = {
            row["id"]: f"#{row['id']} [{row['module']}] {row['name'] or '未命名'}"
            for row in profile_rows
        }
        restore_candidates = {
            row["id"]: f"#{row['id']} [{row['module']}] {row['name'] or '未命名'}"
            for row in profile_rows
            if row["archived"]
        }
        archive_candidates = {
            row["id"]: f"#{row['id']} [{row['module']}] {row['name'] or '未命名'}"
            for row in profile_rows
            if not row["archived"]
        }
        with st.expander("🗂 批量管理"):
            if st.session_state.pop("_pending_profile_select_all_delete", None):
                st.session_state["profile_bulk_delete"] = list(delete_candidates.keys())
            if st.session_state.pop("_pending_profile_select_all_archive", None):
                st.session_state["profile_bulk_archive"] = list(archive_candidates.keys())
            if st.session_state.pop("_pending_profile_select_all_restore", None):
                st.session_state["profile_bulk_restore"] = list(restore_candidates.keys())
            st.caption("勾选后点击删除；操作不可撤销，请先确认。")
            delete_all_btn, _ = st.columns([1, 3])
            if delete_all_btn.button("全选待删", key="profile_delete_select_all", width="stretch"):
                st.session_state["_pending_profile_select_all_delete"] = True
                st.rerun()
            selected_ids = st.multiselect(
                "选择要删除的记录",
                options=list(delete_candidates.keys()),
                format_func=lambda rid: delete_candidates.get(rid, str(rid)),
                key="profile_bulk_delete",
            )
            if selected_ids and st.button("删除所选记录", key="profile_bulk_delete_btn", width="stretch"):
                for pid in selected_ids:
                    db.delete_history(pid)
                st.session_state.pop("profile_bulk_delete", None)
                st.rerun()
            if archive_candidates:
                st.markdown("---")
                st.caption("归档后默认不再出现在「未归档」列表，可随时恢复。")
                archive_all_btn, _ = st.columns([1, 3])
                if archive_all_btn.button("全选待归档", key="profile_archive_select_all", width="stretch"):
                    st.session_state["_pending_profile_select_all_archive"] = True
                    st.rerun()
                selected_archive_ids = st.multiselect(
                    "选择要归档的记录",
                    options=list(archive_candidates.keys()),
                    format_func=lambda rid: archive_candidates.get(rid, str(rid)),
                    key="profile_bulk_archive",
                )
                if selected_archive_ids and st.button(
                    "归档所选记录", key="profile_bulk_archive_btn", width="stretch"
                ):
                    for pid in selected_archive_ids:
                        db.set_history_archived(pid, True)
                    st.session_state.pop("profile_bulk_archive", None)
                    st.rerun()
                if st.button("全部归档当前筛选", key="profile_archive_all_btn", width="stretch"):
                    for pid in archive_candidates:
                        db.set_history_archived(pid, True)
                    st.session_state.pop("profile_bulk_archive", None)
                    st.rerun()
            if restore_candidates:
                st.markdown("---")
                st.caption("已归档记录可批量恢复。")
                restore_all_btn, _ = st.columns([1, 3])
                if restore_all_btn.button("全选待恢复", key="profile_restore_select_all", width="stretch"):
                    st.session_state["_pending_profile_select_all_restore"] = True
                    st.rerun()
                selected_restore_ids = st.multiselect(
                    "选择要恢复的记录",
                    options=list(restore_candidates.keys()),
                    format_func=lambda rid: restore_candidates.get(rid, str(rid)),
                    key="profile_bulk_restore",
                )
                if selected_restore_ids and st.button(
                    "恢复所选记录", key="profile_bulk_restore_btn", width="stretch"
                ):
                    for pid in selected_restore_ids:
                        db.set_history_archived(pid, False)
                    st.session_state.pop("profile_bulk_restore", None)
                    st.rerun()
                if st.button("全部恢复当前筛选", key="profile_restore_all_btn", width="stretch"):
                    for pid in restore_candidates:
                        db.set_history_archived(pid, False)
                    st.rerun()
        for row in profile_rows:
            row = dict(row)
            try:
                payload = json.loads(row["payload"]) if isinstance(row["payload"], str) else row["payload"]
            except Exception:
                payload = {"raw": row["payload"]}
            has_form = bool((payload or {}).get("form"))
            record_schema = (payload or {}).get("schema_version", 0)
            legacy_record = has_form and int(record_schema or 0) < SCHEMA_VERSION
            with st.container(border=True):
                h1, h2, h3, h4, h5 = st.columns([3, 3, 2, 1.4, 1.2])
                archived_badge = "　📦 已归档" if row.get("archived") else ""
                h1.markdown(f"**[{row['module']}] {row['name'] or '未命名'}**{archived_badge}")
                try:
                    row_tags = json.loads(row.get("tags") or "[]")
                except Exception:
                    row_tags = []
                row_tags = [str(t) for t in row_tags if str(t).strip()]
                tag_text = "　🏷 " + " ".join(f"`{t}`" for t in row_tags) if row_tags else ""
                h2.caption(f"分类：{row['category'] or '—'}　|　备注：{row['note'] or '—'}{tag_text}")
                h3.caption(row["created_at"])
                if has_form and h4.button("📥 载入排盘", key=f"prof_load_{row['id']}", width="stretch"):
                    st.session_state["_pending_form"] = payload.get("form")
                    st.rerun()
                elif row["module"] == "每日运势":
                    if h4.button("📅 查看此日", key=f"prof_open_daily_{row['id']}", width="stretch"):
                        _saved_date = (payload.get("overview") or {}).get("date")
                        try:
                            _parsed_date = datetime.date.fromisoformat(str(_saved_date))
                        except (TypeError, ValueError):
                            _parsed_date = datetime.date.today()
                        st.session_state["daily_fortune_date"] = _parsed_date
                        st.session_state["_pending_nav"] = "🌅 每日运势"
                        st.rerun()
                if h5.button(
                    "📤 恢复" if row.get("archived") else "📦 归档",
                    key=f"prof_arch_{row['id']}",
                    width="stretch",
                ):
                    db.set_history_archived(row["id"], not row.get("archived"))
                    st.rerun()
                if legacy_record:
                    st.caption("旧版本记录，部分字段不可用")
                with st.expander("详情 / 编辑"):
                    if row["module"] == "每日运势":
                        _df_ov = payload.get("overview") or {}
                        _df_animals = payload.get("animals") or []
                        if _df_ov or _df_animals:
                            st.markdown("**📅 运势快照**")
                            if _df_ov:
                                _df_yi = "、".join(_df_ov.get("yi") or []) or "无"
                                _df_ji = "、".join(_df_ov.get("ji") or []) or "无"
                                st.markdown(
                                    f"{_df_ov.get('date', '')}　{_df_ov.get('lunar', '')}　"
                                    f"日柱 {_df_ov.get('day_gz', '')} · 日生肖 {_df_ov.get('day_animal', '')}"
                                )
                                st.markdown(f"宜：{_df_yi}　·　忌：{_df_ji}")
                                _df_positions = _df_ov.get("positions") or {}
                                if _df_positions:
                                    _df_pos_text = "、".join(
                                        f"{_k} {_v}" for _k, _v in _df_positions.items() if _v
                                    )
                                    st.markdown(f"神煞方位：{_df_pos_text or '—'}")
                                _df_xiu = _df_ov.get("xiu") or {}
                                if _df_xiu.get("name"):
                                    st.markdown(
                                        f"二十八宿值日：{_df_xiu.get('name', '')}宿"
                                        f"（{_df_xiu.get('luck', '')}）{_df_xiu.get('song', '')}"
                                    )
                                _df_zx = _df_ov.get("zhi_xing") or {}
                                _df_ts = _df_ov.get("tian_shen") or {}
                                _df_pz = _df_ov.get("pengzu") or {}
                                if _df_zx.get("value") or _df_ts.get("name") or _df_pz.get("cite"):
                                    _df_zx_info = _df_zx.get("info") or {}
                                    _df_pz_gan = _df_pz.get("gan") or {}
                                    _df_pz_zhi = _df_pz.get("zhi") or {}
                                    st.markdown(
                                        f"择日：建除 {_df_zx.get('value', '—')}"
                                        f"（{_df_zx_info.get('吉凶', '—')}） · "
                                        f"值日天神 {_df_ts.get('name', '—')}"
                                        f"（{_df_ts.get('type', '—')}·{_df_ts.get('luck', '—')}） · "
                                        f"彭祖百忌 {_df_pz_gan.get('text') or '—'}；{_df_pz_zhi.get('text') or '—'}"
                                    )
                                    _df_lu = _df_ov.get("day_lu") or {}
                                    _df_nayin = _df_ov.get("day_na_yin") or {}
                                    st.markdown(
                                        f"日禄 {_df_lu.get('text') or '—'} · "
                                        f"日纳音 {_df_nayin.get('text') or '—'} · "
                                        f"冲生肖 {_df_ov.get('day_chong_shengxiao') or '—'} · "
                                        f"日煞方 {_df_ov.get('day_sha') or '—'}"
                                    )
                            if _df_animals:
                                _df_plan_cols = st.columns(3)
                                for _i, _a in enumerate(_df_animals):
                                    _p = _a.get("plan") or {}
                                    _p_yi = "、".join(_p.get("yi") or []) or "—"
                                    _p_ji = "、".join(_p.get("ji") or []) or "—"
                                    with _df_plan_cols[_i % 3]:
                                        st.markdown(
                                            f"**{_a.get('animal', '')}**（{_a.get('rating', '')}）  \n"
                                            f"宜：{_p_yi}  \n忌：{_p_ji}"
                                        )
                    st.code(json.dumps(payload, ensure_ascii=False, indent=2), language="json")
                    e1, e2, e3 = st.columns(3)
                    new_name = e1.text_input("姓名", value=row["name"] or "", key=f"prof_name_{row['id']}")
                    new_category = e2.text_input("分类", value=row["category"] or "", key=f"prof_cat_{row['id']}")
                    new_note = e3.text_input("备注", value=row["note"] or "", key=f"prof_note_{row['id']}")
                    try:
                        existing_tags = json.loads(row.get("tags") or "[]")
                    except Exception:
                        existing_tags = []
                    existing_tags = [str(t) for t in existing_tags if str(t).strip()]
                    new_tags_text = st.text_input(
                        "标签（逗号分隔，可选）",
                        value="，".join(existing_tags),
                        key=f"prof_tags_{row['id']}",
                        help="多个标签用中文或英文逗号分隔。",
                    )
                    new_tags = [t.strip() for t in new_tags_text.replace("，", ",").split(",") if t.strip()]
                    b1, b2 = st.columns(2)
                    if b1.button("保存修改", key=f"prof_save_{row['id']}", width="stretch"):
                        db.update_history(
                            row["id"],
                            name=new_name,
                            category=new_category,
                            note=new_note,
                            tags=new_tags,
                        )
                        st.rerun()
                    if b2.button("删除此命例", key=f"prof_del_{row['id']}", width="stretch"):
                        db.delete_history(row["id"])
                        st.rerun()
                    x1, x2 = st.columns(2)
                    x1.download_button(
                        "⬇ 导出此条 Markdown",
                        data=profile_export.history_row_to_markdown(row),
                        file_name=f"命例_{row['id']}.md",
                        mime="text/markdown",
                        width="stretch",
                    )
                    x2.download_button(
                        "⬇ 导出此条 JSON",
                        data=profile_export.history_row_to_json(row),
                        file_name=f"命例_{row['id']}.json",
                        mime="application/json",
                        width="stretch",
                    )


# ---------------------------------------------------------------------------
# 八字
# ---------------------------------------------------------------------------

if active_module == "🀄 八字排盘":
    st.subheader("🀄 四柱八字")
    st.caption("先看四柱与大运，再结合下方白话解读；古籍原文只作佐证，不作唯一结论。")
    st.caption(
        f"农历：{lunar.toString()}　|　"
        f"{gender}命　|　日主：{day_gan}（{GAN_WUXING[day_gan]}）"
    )
    if use_true_solar or (cal_type == "农历" and is_leap_month) or (zi_time_mode == "早子时" and h_used == 23):
        raw_text = f"{y:04d}-{mo:02d}-{d:02d} {h:02d}:{mi:02d}"
        corrected_text = f"{y_used:04d}-{mo_used:02d}-{d_used:02d} {h_used:02d}:{mi_used:02d}"
        note = f"输入 {raw_text}（{cal_type}）"
        if use_true_solar:
            note += f" → 真太阳时 {corrected_text}（经度 {longitude}°）"
        if cal_type == "农历" and is_leap_month:
            note += f"；闰{mo}月"
        if zi_time_mode == "早子时" and h_used == 23:
            note += "；早子时按次日计日柱"
        st.caption(note)

    pairs = [(year_gan, year_zhi), (month_gan, month_zhi), (day_gan, day_zhi), (time_gan, time_zhi)]
    strength = analyze_strength(pairs, day_gan)
    xishen = derive_xishen(day_gan, strength["ratio"])
    geju = compute_geju(day_gan, month_zhi, [year_gan, month_gan, day_gan, time_gan])

    st.markdown('<div class="mystic-card"><h4>命盘摘要</h4>', unsafe_allow_html=True)
    h1, h2, h3, h4 = st.columns(4)
    h1.metric("命宫", eight.getMingGong())
    h2.metric("性别 / 生肖", f"{gender} / {ZHI_ANIMAL[year_zhi]}")
    h3.metric("日主强弱", strength["level"])
    h4.metric("格局", geju["name"])
    st.markdown(
        f"四柱：{'　'.join(g + z for g, z in pairs)}　|　"
        f"喜用：{'、'.join(xishen['favorite_list'])}　|　"
        f"忌神：{'、'.join(xishen['avoid_list'])}"
    )
    st.markdown("</div>", unsafe_allow_html=True)

    shishen_map = {
        "year": eight.getYearShiShenGan(),
        "month": eight.getMonthShiShenGan(),
        "day": "日主",
        "time": eight.getTimeShiShenGan(),
    }
    nayin = {
        "year": eight.getYearNaYin(),
        "month": eight.getMonthNaYin(),
        "day": eight.getDayNaYin(),
        "time": eight.getTimeNaYin(),
    }
    hide = {
        "year": eight.getYearHideGan(),
        "month": eight.getMonthHideGan(),
        "day": eight.getDayHideGan(),
        "time": eight.getTimeHideGan(),
    }
    dishi = {
        "year": eight.getYearDiShi(),
        "month": eight.getMonthDiShi(),
        "day": eight.getDayDiShi(),
        "time": eight.getTimeDiShi(),
    }
    xunkong = {
        "year": eight.getYearXunKong(),
        "month": eight.getMonthXunKong(),
        "day": eight.getDayXunKong(),
        "time": eight.getTimeXunKong(),
    }
    shensha = compute_shensha(pairs, day_gan, xunkong["day"])

    pillars = [
        ("年柱", year_gan, year_zhi, shishen_map["year"], nayin["year"], hide["year"], dishi["year"], xunkong["year"]),
        ("月柱", month_gan, month_zhi, shishen_map["month"], nayin["month"], hide["month"], dishi["month"], xunkong["month"]),
        ("日柱", day_gan, day_zhi, shishen_map["day"], nayin["day"], hide["day"], dishi["day"], xunkong["day"]),
        ("时柱", time_gan, time_zhi, shishen_map["time"], nayin["time"], hide["time"], dishi["time"], xunkong["time"]),
    ]

    st.markdown(pillar_luopan(pillars, day_gan, eight.getMingGong()), unsafe_allow_html=True)

    col_wx, col_extra = st.columns([1, 1])
    with col_wx:
        st.markdown('<div class="mystic-card"><h4>五行能量分布</h4>', unsafe_allow_html=True)
        counts = {w: 0 for w in WX_ORDER}
        for gan, zhi in [(year_gan, year_zhi), (month_gan, month_zhi), (day_gan, day_zhi), (time_gan, time_zhi)]:
            counts[GAN_WUXING[gan]] += 1
            counts[ZHI_WUXING[zhi]] += 1
        st.markdown(wuxing_radar(counts), unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)

    with col_extra:
        st.markdown('<div class="mystic-card"><h4>命宫 · 胎元 · 身宫</h4>', unsafe_allow_html=True)
        c1, c2, c3 = st.columns(3)
        c1.metric("命宫", eight.getMingGong())
        c2.metric("胎元", eight.getTaiYuan())
        c3.metric("身宫", eight.getShenGong())
        st.markdown("</div>", unsafe_allow_html=True)

        st.markdown('<div class="mystic-card" style="margin-top:10px;"><h4>日主五行</h4>', unsafe_allow_html=True)
        st.info(WUXING.get(GAN_WUXING[day_gan], ""))
        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="mystic-card" style="margin-top:6px;"><h4>日主强弱 · 喜用神</h4>', unsafe_allow_html=True)
    s1, s2, s3 = st.columns(3)
    s1.metric("日主强弱", strength["level"])
    s2.metric("同党占比", f"{strength['ratio'] * 100:.0f}%")
    s3.metric("喜用五行", "、".join(xishen["favorite_list"]))
    st.markdown(
        f"**{strength['level']}**：{STRENGTH_LEVELS.get(strength['level'], '')}\n\n"
        f"{xishen['explain']}\n\n"
        f"{XISHEN_RULES.get(GAN_WUXING[day_gan], {}).get('解释', '')}"
    )
    st.caption(
        f"忌神五行：{'、'.join(xishen['avoid_list'])}　|　"
        f"月令{strength['month_zhi']}（{strength['month_wx']}）为{'生扶' if strength['month_help'] else '克泄耗'}　|　"
        f"参考：{SOURCES.get('旺衰', '')}；{SOURCES.get('用神', '')}"
    )
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="mystic-card" style="margin-top:6px;"><h4>趋吉避凶 · 实用建议</h4>', unsafe_allow_html=True)
    st.caption("由喜用神 / 忌神五行推导的方位、颜色、数字、行业与生活提示，仅作民俗参考。")
    fav_list = xishen["favorite_list"]
    avoid_list = xishen["avoid_list"]
    if fav_list:
        st.markdown("**宜趋（喜用）**")
        for wx in fav_list:
            g = WUXING_GUIDE.get(wx)
            if g:
                st.markdown(
                    f"- **{wx}**：颜色 `{g['颜色']}`｜方位 `{g['方位']}`｜数字 `{g['数字']}`｜"
                    f"行业 `{g['行业']}`｜季节 `{g['季节']}`。{g['趋']}"
                )
    if avoid_list:
        st.markdown("**宜避（忌神）**")
        for wx in avoid_list:
            g = WUXING_GUIDE.get(wx)
            if g:
                st.markdown(
                    f"- **{wx}**：颜色 `{g['颜色']}`｜方位 `{g['方位']}`｜数字 `{g['数字']}`｜"
                    f"行业 `{g['行业']}`｜季节 `{g['季节']}`。{g['避']}"
                )
    if birth_place.strip():
        st.caption(f"出生地「{birth_place}」已用于方位参考（区县级经度最精确）。")
    st.caption(f"参考典籍：{SOURCES.get('用神', '')}")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="mystic-card" style="margin-top:6px;"><h4>神煞一览</h4>', unsafe_allow_html=True)
    st.caption(f"参考典籍：{SOURCES.get('神煞', '')}")
    if shensha:
        sha_cols = st.columns(2)
        for i, item in enumerate(shensha):
            with sha_cols[i % 2]:
                st.markdown(f"**{item['name']}**（{'、'.join(item['positions'])}）　{item['meaning']}")
    else:
        st.info("本命无明显特殊神煞。")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="mystic-card" style="margin-top:6px;"><h4>格局</h4>', unsafe_allow_html=True)
    st.caption(f"参考典籍：{SOURCES.get('格局', '')}")
    st.markdown(f"**{geju['name']}**：{geju['meaning']}")
    st.markdown("</div>", unsafe_allow_html=True)

    pillar_relations = compute_pillar_relations(pairs)
    st.markdown('<div class="mystic-card" style="margin-top:6px;"><h4>四柱合冲刑害</h4>', unsafe_allow_html=True)
    st.caption("用于补充判断命局内部作用，尤其关注日柱与其他三柱的关系。")
    if pillar_relations:
        for rel in pillar_relations:
            st.markdown(f"- {rel}")
    else:
        st.info("四柱之间无明显合冲刑害。")
    st.markdown("</div>", unsafe_allow_html=True)

    render_citations(["用神", "旺衰", "身强", "身弱"], "八字")

    st.markdown('<div class="mystic-card" style="margin-top:6px;"><h4>大运走势 · 时间节点运程</h4>', unsafe_allow_html=True)
    yun = None
    dayun_preview = []
    try:
        yun = eight.getYun(gender_code)
        st.caption(f"起运：{yun.getStartYear()}年{yun.getStartMonth()}月{yun.getStartDay()}日")
        render_dayun_timeline(day_gan, yun, xishen)
        for dy in yun.getDaYun():
            gz = dy.getGanZhi()
            if not gz:
                continue
            info = dayun_summary(day_gan, gz, xishen)
            dayun_preview.append(f"{dy.getStartYear()}–{dy.getEndYear()} {gz} {info['text']}")
    except Exception as exc:  # noqa: BLE001
        st.warning(f"大运计算失败：{exc}")
    st.markdown("</div>", unsafe_allow_html=True)

    if yun:
        liunian_rows = []
        for dy in yun.getDaYun():
            gz = dy.getGanZhi()
            if not gz:
                continue
            for ln in dy.getLiuNian():
                detail = year_luck_details(day_gan, ln.getGanZhi(), xishen, day_zhi=day_zhi)
                liunian_rows.append({
                    "年份": ln.getYear(),
                    "年龄": ln.getAge(),
                    "干支": ln.getGanZhi(),
                    "十神": detail["十神"],
                    "五行": detail["五行"],
                    "喜忌": detail["喜忌"],
                    "白话提示": detail["提示"],
                })
        st.markdown('<div class="mystic-card" style="margin-top:6px;"><h4>流年逐年详批</h4>', unsafe_allow_html=True)
        st.caption("每一年都按干支、十神、五行与喜用神给出大白话提示。")
        liunian_df = pd.DataFrame(liunian_rows).sort_values("年份")
        score_map = {"喜": 1, "平": 0, "忌": -1}
        liunian_df["喜忌分"] = liunian_df["喜忌"].map(score_map).fillna(0).astype(int)
        st.markdown("**喜忌趋势**（喜=+1 / 平=0 / 忌=-1）")
        st.line_chart(liunian_df.set_index("年份")["喜忌分"], height=220)
        st.dataframe(pd.DataFrame(liunian_rows), hide_index=True, height=420)
        liunian_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        liunian_csv_col, liunian_md_col = st.columns(2)
        liunian_csv_col.download_button(
            "⬇ 导出流年 CSV",
            data=bazi_export.liunian_rows_to_csv(liunian_rows),
            file_name=f"八字流年详批_{liunian_stamp}.csv",
            mime="text/csv",
            width="stretch",
        )
        liunian_md_col.download_button(
            "⬇ 导出流年 Markdown",
            data=bazi_export.liunian_rows_to_markdown(liunian_rows),
            file_name=f"八字流年详批_{liunian_stamp}.md",
            mime="text/markdown",
            width="stretch",
        )
        st.markdown("</div>", unsafe_allow_html=True)

    local_reading = build_local_bazi_reading(gender, day_gan, strength, xishen, geju, shensha)
    st.session_state["rp_bazi"] = {
        "pairs": pairs,
        "strength": strength,
        "xishen": xishen,
        "geju": geju,
        "shensha": shensha,
        "counts": counts,
        "dayun_preview": dayun_preview,
        "pillar_relations": pillar_relations,
    }
    st.markdown('<div class="mystic-card" style="margin-top:6px;"><h4>本地白话解读</h4>', unsafe_allow_html=True)
    st.markdown(local_reading)
    st.caption("来源：本地规则推断 + 古籍引用；仅作传统文化参考。")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="mystic-card" style="margin-top:6px;"><h4>AI 白话解读（手动触发）</h4>', unsafe_allow_html=True)
    st.caption("仅在你点击按钮时调用 AI；不点击则不会发起请求，AI 失败也不会影响排盘。")
    st.caption(_ai_status_caption())
    _bazi_ai_fp = _ai_chart_fp()
    if (
        st.session_state.get("bazi_ai_fp") != _bazi_ai_fp
        or "bazi_ai_messages" not in st.session_state
    ):
        st.session_state.bazi_ai_messages = db.load_ai_messages("bazi", _bazi_ai_fp)
        st.session_state.bazi_ai_fp = _bazi_ai_fp

    job = st.session_state.get("ai_job")
    if job and job.get("kind") == "bazi":
        _ai_job_fragment()

    btn_col, regen_col, clr_col = st.columns([3, 1, 1])
    if btn_col.button("🤖 手动 AI 分析", key="bazi_ai_button", width="stretch", type="primary"):
        if st.session_state.get("ai_job"):
            st.warning("已有 AI 生成任务进行中，请先等待或停止。")
        else:
            context = bazi_context_text(
                gender, lunar.toString(), pairs, day_gan, strength, xishen, geju, shensha, dayun_preview
            )
            st.session_state.bazi_ai_context = context
            _start_ai_job(
                "bazi",
                lambda evt: stream_bazi_reading(
                    context, allow_online=allow_online,
                    max_tokens=_ai_depth_tokens(), cancel_event=evt,
                ),
                "bazi_ai_messages",
                local_reading,
            )
    if regen_col.button("🔄 重新生成", key="bazi_ai_regen", width="stretch"):
        if st.session_state.get("ai_job"):
            st.warning("已有 AI 生成任务进行中，请先等待或停止。")
        else:
            st.session_state.ai_regen_nonce = st.session_state.get("ai_regen_nonce", 0) + 1
            context = st.session_state.get("bazi_ai_context")
            if context:
                _start_ai_job(
                    "bazi",
                    lambda evt: stream_bazi_reading(
                        context, allow_online=allow_online,
                        max_tokens=_ai_depth_tokens(), cancel_event=evt,
                    ),
                    "bazi_ai_messages",
                    local_reading,
                )
            else:
                st.info("暂无可重新生成的内容，请先点「手动 AI 分析」。")
    if clr_col.button("🧹 清空对话", key="bazi_ai_clear", width="stretch"):
        st.session_state.bazi_ai_messages = []
        st.session_state.bazi_ai_context = None
        st.rerun()

    _render_ai_messages(st.session_state.bazi_ai_messages, "bazi", _bazi_ai_fp)
    st.markdown("</div>", unsafe_allow_html=True)

    question = st.chat_input("继续追问命理问题……")
    if question:
        if st.session_state.get("ai_job"):
            st.warning("已有 AI 生成任务进行中，请先等待或停止。")
        else:
            st.session_state.bazi_ai_messages.append(
                {"role": "user", "content": question, "time": _ai_now()}
            )
            context = bazi_context_text(
                gender, lunar.toString(), pairs, day_gan, strength, xishen, geju, shensha, dayun_preview
            )
            _start_ai_job(
                "bazi",
                lambda evt: stream_bazi_reading(
                    context, question, allow_online=allow_online,
                    max_tokens=_ai_depth_tokens(), cancel_event=evt,
                ),
                "bazi_ai_messages",
                local_reading,
                append=True,
            )

    with st.expander("🔍 十神速查 · 每个十神代表什么"):
        st.caption(f"参考典籍：{SOURCES['十神']}")
        cols = st.columns(2)
        for i, (shishen_name, desc) in enumerate(SHISHEN.items()):
            cols[i % 2].markdown(f"**{shishen_name}**：{desc}")

    with st.expander("📚 天干地支详查"):
        st.caption(f"参考典籍：{SOURCES['天干']}；{SOURCES['地支']}")
        lookup_pairs = [
            ("年柱", year_gan, year_zhi),
            ("月柱", month_gan, month_zhi),
            ("日柱", day_gan, day_zhi),
            ("时柱", time_gan, time_zhi),
        ]
        cols = st.columns(4)
        for i, (label, g, z) in enumerate(lookup_pairs):
            gd = TIANGAN[g]
            zd = DIZHI[z]
            with cols[i]:
                st.markdown(f"**{label}**")
                st.markdown(
                    f"**天干 {g}**（{gd['阴阳']}{gd['五行']} · {gd['意象']} · {gd['方位']}）\n\n"
                    f"{gd['性情']}　对应身体：{gd['身体']}"
                )
                st.markdown(
                    f"**地支 {z}**（{zd['五行']} · 生肖{zd['生肖']} · {zd['时辰']} · {zd['月令']}）\n\n"
                    f"藏干：{'、'.join(zd['藏干'])}\n\n{zd['性情']}"
                )

    with st.expander("🔤 六十甲子纳音"):
        st.caption(f"参考典籍：{SOURCES['纳音']}")
        nayin_rows = [{"干支": r["ganzhi"], "纳音": r["nayin"]} for r in db.fetch_all("kb_nayin")]
        st.dataframe(pd.DataFrame(nayin_rows), hide_index=True, height=360)

    if st.button("💾 保存此八字命盘", width="stretch"):
        db.save_history(
            "八字",
            {
                "schema_version": SCHEMA_VERSION,
                "姓名": name or "未填",
                "历法": cal_type,
                "输入": f"{y}-{mo:02d}-{d:02d} {time_display}",
                "出生地": birth_place or "未填",
                "性别": gender,
                "四柱": [p[1] + p[2] for p in pillars],
                "命宫": eight.getMingGong(),
                "胎元": eight.getTaiYuan(),
                "身宫": eight.getShenGong(),
                "日主强弱": strength["level"],
                "喜用神": "、".join(xishen["favorite_list"]),
                "忌神": "、".join(xishen["avoid_list"]),
                "格局": geju["name"],
                "神煞": "、".join(item["name"] for item in shensha),
                "form": {
                    "历法": cal_type,
                    "年": y, "月": mo, "日": d, "时": h, "分": mi,
                    "闰月": is_leap_month,
                    "省": sel_province, "市": sel_city, "区": sel_district,
                    "真太阳时": use_true_solar,
                    "经度": longitude,
                    "性别": gender,
                    "子时": zi_time_mode,
                    "时区": tz_label,
                    "姓名": name or "",
                },
            },
        )
        st.success("已保存到本地库 `mingli.db`。")

    report_lines = [
        "# 八字命理报告",
        f"- 历法：{cal_type}；输入：{y}-{mo:02d}-{d:02d} {time_display}",
        f"- 出生地：{birth_place or '未填'}",
        f"- 性别：{gender}；农历：{lunar.toString()}",
        f"- 四柱：{'　'.join(g + z for g, z in pairs)}",
        f"- 命宫：{eight.getMingGong()}；胎元：{eight.getTaiYuan()}；身宫：{eight.getShenGong()}",
        f"- 日主：{day_gan}（{GAN_WUXING[day_gan]}）；强弱：{strength['level']}",
        f"- 喜用神：{'、'.join(xishen['favorite_list'])}；忌神：{'、'.join(xishen['avoid_list'])}",
        f"- 格局：{geju['name']}（{geju['meaning']}）",
        "- 神煞：" + ("；".join(f"{item['name']}（{'、'.join(item['positions'])}）" for item in shensha) or "无"),
        "",
        "## 白话解读",
        local_reading,
        "",
        "## 大运摘要",
        *dayun_preview,
        "",
        "## 参考典籍",
        f"- {SOURCES.get('旺衰', '')}",
        f"- {SOURCES.get('用神', '')}",
        f"- {SOURCES.get('神煞', '')}",
        f"- {SOURCES.get('格局', '')}",
    ]
    st.download_button(
        "⬇️ 导出八字报告",
        data="\n".join(report_lines),
        file_name=f"八字报告_{y}-{mo:02d}-{d:02d}.md",
        mime="text/markdown",
        width="stretch",
    )

    bazi_terms = [
        shishen_map["year"],
        shishen_map["month"],
        "日主",
        shishen_map["time"],
        year_gan + year_zhi,
        month_gan + month_zhi,
        day_gan + day_zhi,
        time_gan + time_zhi,
        nayin["year"],
        nayin["month"],
        nayin["day"],
        nayin["time"],
        eight.getMingGong(),
        eight.getTaiYuan(),
        eight.getShenGong(),
        geju["name"],
    ]
    bazi_terms.extend(item["name"] for item in shensha)
    render_citations(list(dict.fromkeys(bazi_terms)), "八字")


# ---------------------------------------------------------------------------
# 周易
# ---------------------------------------------------------------------------

if active_module == "☯ 周易占卜":
    st.subheader("☯ 周易占卜")
    st.caption("心静再起卦，一事一占；卦象只作参考，动爻提示当下变化。")
    st.caption("本卦 · 之卦 · 动爻 · 卦辞爻辞，全部由本地大衍筮法 / 时间起卦生成。")

    ic = ichingshifa.Iching()

    c1, c2 = st.columns([2, 1])
    with c1:
        mode = st.radio("起卦方式", ["时间起卦", "随机大衍筮法", "手动输入起爻"], horizontal=True)
    with c2:
        st.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)
        do_cast = st.button("🔮 起卦 / 解卦", type="primary", width="stretch")

    manual_code = ""
    if mode == "手动输入起爻":
        cols = st.columns(3)
        opts = {}
        with st.form("manual_yao_form"):
            for i in range(6):
                opts[i] = cols[i % 3].selectbox(YAO_POS[i], YAO_OPTIONS, key=f"yao_{i}")
            manual_submit = st.form_submit_button("确认手动爻", width="stretch", type="primary")
        manual_code = "".join(YAO_CODE[opts[i]] for i in range(6))

    if "gua_code" not in st.session_state:
        st.session_state.gua_code = ""
    if "gua_details" not in st.session_state:
        st.session_state.gua_details = None

    if do_cast or (mode == "手动输入起爻" and manual_submit):
        if mode == "随机大衍筮法":
            code = ic.bookgua()
        elif mode == "手动输入起爻":
            code = manual_code
        else:
            code = ic.qigua_time(y_used, mo_used, d_used, h_used, mi_used).get("大衍筮法", [""])[0]
        st.session_state.gua_code = code
        st.session_state.gua_details = ic.mget_bookgua_details(code)

    if st.session_state.gua_code and st.session_state.gua_details:
        details = st.session_state.gua_details
        code, ben, zhi, yao_results, explain = details[0], details[1], details[2], details[3], details[4]

        col_hex, col_text = st.columns([1, 1.2])
        with col_hex:
            st.markdown(
                f'<div class="hex-wrap">{hex_html(code)}<div class="hex-name">{ben} 之 {zhi}</div></div>',
                unsafe_allow_html=True,
            )
            dong = [YAO_POS[i] for i, v in enumerate(code) if v in ("6", "9")]
            st.caption("动爻：" + ("、".join(dong) if dong else "无（静卦）"))

        with col_text:
            st.markdown('<div class="mystic-card"><h4>卦辞</h4>', unsafe_allow_html=True)
            st.markdown(yao_results.get(7, ""))
            st.markdown("</div>", unsafe_allow_html=True)

            if explain:
                st.markdown('<div class="mystic-card" style="margin-top:10px;"><h4>断卦提示</h4>', unsafe_allow_html=True)
                for item in explain:
                    if isinstance(item, str) and item.strip():
                        st.markdown(f"· {item}")
                st.markdown("</div>", unsafe_allow_html=True)

        st.markdown('<div class="mystic-card" style="margin-top:10px;"><h4>六爻爻辞</h4>', unsafe_allow_html=True)
        for i in range(1, 7):
            text = yao_results.get(i, "")
            mark = "　◀ 动" if code[i - 1] in ("6", "9") else ""
            st.markdown(f"**{YAO_POS[i-1]}**{mark}　{text}")
        st.markdown("</div>", unsafe_allow_html=True)

        ben_row = db.fetch_one("kb_gua64", "name", ben)
        zhi_row = db.fetch_one("kb_gua64", "name", zhi)
        st.markdown('<div class="mystic-card" style="margin-top:10px;"><h4>本卦 / 之卦 · 白话解读</h4>', unsafe_allow_html=True)
        st.caption(f"参考典籍：{SOURCES['六十四卦']}")
        st.markdown(f"**{ben}**：{ben_row['meaning'] if ben_row else GUA64.get(ben, '')}")
        st.markdown(f"**{zhi}**：{zhi_row['meaning'] if zhi_row else GUA64.get(zhi, '')}")
        st.markdown("</div>", unsafe_allow_html=True)

        if st.button("💾 保存此卦例", width="stretch"):
            db.save_history("周易", {"卦码": code, "本卦": ben, "之卦": zhi, "起卦方式": mode})
            st.success("已保存到本地库 `mingli.db`。")

        render_citations([ben, zhi], "周易")
    else:
        st.info("点击「起卦 / 解卦」开始占卜。")


# ---------------------------------------------------------------------------
# 紫微
# ---------------------------------------------------------------------------

if active_module == "🌀 紫微斗数":
    st.subheader("🌀 紫微斗数命盘")
    st.caption("先看命宫与身宫，再点宫位看三方四正；大限流年供时间节点参考。")
    st.caption("使用本地 iztro 引擎排盘，宫位星曜、四化、身宫、大限一应俱全。")

    liunian_year = st.number_input(
        "流年年份",
        min_value=1900,
        max_value=2100,
        value=datetime.date.today().year,
        step=1,
        key="ziwei_liunian_year",
    )
    ziwei_result, ziwei_err = run_ziwei(
        solar.getYear(), solar.getMonth(), solar.getDay(), h_used, gender_code,
        target_year=int(liunian_year),
    )
    st.session_state["rp_ziwei"] = ziwei_result if not ziwei_err else None
    if ziwei_err:
        st.error(f"紫微排盘失败：{ziwei_err}")
    else:
        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("五行局", ziwei_result.get("fiveElementsClass", ""))
        k2.metric("命主", ziwei_result.get("soul", ""))
        k3.metric("身主", ziwei_result.get("body", ""))
        k4.metric("生肖 / 星座", f"{ziwei_result.get('zodiac','')} / {ziwei_result.get('sign','')}")
        k5.metric("农历四柱", ziwei_result.get("chineseDate", ""))

        yearly = ziwei_result.get("yearly")
        if yearly:
            liunian_age = int(liunian_year) - solar.getYear() + 1
            liunian_mutagens = yearly.get("mutagen") or []
            sihua_order = ("禄", "权", "科", "忌")
            liunian_mut_text = "、".join(
                f"{star}化{sihua_order[i]}" for i, star in enumerate(liunian_mutagens[:4])
            ) or "无"
            st.markdown(
                '<div class="mystic-card" style="margin-top:10px;"><h4>流年盘</h4>'
                f'<p><b>{int(liunian_year)}（{yearly.get("heavenlyStem", "")}{yearly.get("earthlyBranch", "")}年）</b>'
                f'　虚岁约 {liunian_age} 岁　|　流年四化：{liunian_mut_text}</p></div>',
                unsafe_allow_html=True,
            )
            st.caption(ziwei_analysis.yearly_plain(ziwei_result, int(liunian_year), liunian_age))

        palace_list = [p["name"] for p in ziwei_result.get("palaces", [])]
        pending_palace = st.session_state.pop("_pending_ziwei_palace", None)
        if pending_palace in palace_list:
            st.session_state["ziwei_palace_sel"] = pending_palace
        sel_name = st.selectbox(
            "🔎 宫位交互（选择宫位查看三方四正）",
            palace_list,
            key="ziwei_palace_sel",
        )
        sel_p = palace_by_name(ziwei_result, sel_name)

        decadal_list = ziwei_result.get("decadalList") or []
        decadal_auto_label = "按年龄自动"
        decadal_options = [decadal_auto_label] + [
            " · ".join(
                filter(
                    None,
                    [
                        d.get("palaceName", ""),
                        f"{d.get('ageRange', ['', ''])[0]}–{d.get('ageRange', ['', ''])[-1]} 岁",
                        f"{d.get('heavenlyStem', '')}{d.get('earthlyBranch', '')}",
                    ],
                )
            )
            for d in decadal_list
        ]
        focus_choice = st.selectbox("🔭 大限高亮", decadal_options, key="ziwei_decadal_focus")

        ctl1, ctl2, ctl3 = st.columns(3)
        show_decadal = ctl1.checkbox("显示大限年龄", value=True, key="ziwei_show_decadal")
        mutagen_highlight = ctl1.checkbox("高亮四化星", value=False, key="ziwei_mutagen_highlight")
        current_age = ctl2.number_input(
            "当前年龄（定位大限）", min_value=0, max_value=120, value=30, step=1, key="ziwei_age"
        )
        decadal_branch = decadal_branch_for_age(ziwei_result, current_age)
        focus_decadal = None
        if decadal_list and focus_choice != decadal_auto_label and focus_choice in decadal_options:
            focus_idx = decadal_options.index(focus_choice) - 1
            focus_decadal = decadal_list[focus_idx]
            focus_palace = palace_by_name(ziwei_result, focus_decadal.get("palaceName"))
            if focus_palace:
                decadal_branch = focus_palace.get("earthlyBranch")
        ctl3.download_button(
            "⬇ 导出命盘 HTML",
            data=ziwei_export_html(
                ziwei_result,
                selected_branch=(sel_p or {}).get("earthlyBranch"),
                decadal_branch=decadal_branch,
                mutagen_highlight=mutagen_highlight,
                yearly_selected_name=st.session_state.get("ziwei_liunian_palace_sel"),
            ),
            file_name="紫微命盘.html",
            mime="text/html",
            width="stretch",
        )
        st.markdown('<div style="height:8px"></div>', unsafe_allow_html=True)
        st.markdown(
            ziwei_html(
                ziwei_result,
                selected_branch=(sel_p or {}).get("earthlyBranch"),
                show_decadal=show_decadal,
                decadal_branch=decadal_branch,
                mutagen_highlight=mutagen_highlight,
            ),
            unsafe_allow_html=True,
        )
        st.caption("金色=所选宫位；蓝色=其三方四正（对宫 + 三合）；紫色=当前年龄所在大限宫位；红色虚线=四化星所在宫位。命宫金边、身宫绿边始终标出。")

        st.markdown('<div class="mystic-card" style="margin-top:10px;"><h4>快速选宫（点击查看三方四正）</h4>', unsafe_allow_html=True)
        quick_cols = st.columns(4)
        for i, palace_name in enumerate(palace_list):
            if quick_cols[i % 4].button(palace_name, key=f"ziwei_palace_btn_{i}", width="stretch"):
                st.session_state["_pending_ziwei_palace"] = palace_name
                st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

        if sel_p:
            opposite_branch, trine_branches = trine_opposite(sel_p["earthlyBranch"])
            opp_p = palace_by_branch(ziwei_result, opposite_branch)
            tri_ps = [palace_by_branch(ziwei_result, b) for b in trine_branches]
            dec = sel_p.get("decadal") or {}
            dec_range = dec.get("range") or []
            st.markdown('<div class="mystic-card" style="margin-top:10px;"><h4>宫位详情 · 三方四正</h4>', unsafe_allow_html=True)
            d1, d2 = st.columns(2)
            d1.markdown(f"**本宫 {sel_p['name']}（{sel_p['heavenlyStem']}{sel_p['earthlyBranch']}）**")
            for line in _palace_star_lines(sel_p):
                d1.markdown("- " + line)
            muts = [f"{s.get('name')}化{s.get('mutagen')}" for s in sel_p.get("majorStars", []) if s.get("mutagen")]
            d1.markdown("**本宫四化**：" + ("、".join(muts) if muts else "无"))
            d1.markdown(f"**大限**：{dec_range[0]}–{dec_range[-1]} 岁" if dec_range else "**大限**：—")
            if opp_p:
                d2.markdown(f"**对宫 {opp_p['name']}（{opp_p['heavenlyStem']}{opp_p['earthlyBranch']}）**")
                for line in _palace_star_lines(opp_p):
                    d2.markdown("- " + line)
            else:
                d2.markdown("**对宫**：—")
            st.markdown(
                "**三合方**："
                + "、".join(f"{p['name']}（{p['heavenlyStem']}{p['earthlyBranch']}）" for p in tri_ps if p)
            )
            for p in tri_ps:
                if p:
                    st.markdown(f"- **{p['name']}**：" + "；".join(_palace_star_lines(p)))
            st.markdown("</div>", unsafe_allow_html=True)

            decadal_palace = palace_by_branch(ziwei_result, decadal_branch) if decadal_branch else None
            if decadal_palace:
                if focus_decadal:
                    focus_age = focus_decadal.get("ageRange") or ["", ""]
                    focus_year = focus_decadal.get("yearRange") or ["", ""]
                    st.info(
                        f"已高亮大限 **{focus_decadal.get('palaceName', '')}** 宫"
                        f"（{focus_decadal.get('heavenlyStem', '')}{focus_decadal.get('earthlyBranch', '')}，"
                        f"{focus_age[0]}–{focus_age[-1]} 岁，{focus_year[0]}–{focus_year[-1]} 年）。"
                    )
                else:
                    st.info(
                        f"按当前年龄 **{current_age} 岁**，大限落在 **{decadal_palace['name']}** 宫"
                        f"（{decadal_palace['heavenlyStem']}{decadal_palace['earthlyBranch']}）。"
                    )

        if yearly:
            with st.expander("流年十二宫流耀与三方四正", expanded=False):
                st.caption("流年盘宫位与流耀，流年命宫已加粗标注；下方可按流年地支查看三方四正。")
                yearly_names = yearly.get("palaceNames") or []
                yearly_stars = yearly.get("stars") or []
                yearly_branches = ziwei_analysis.yearly_palace_branches(ziwei_result)
                liunian_rows = ["| 宫位 | 流年地支 | 流耀 |", "| --- | --- | --- |"]
                for i, palace_name in enumerate(yearly_names):
                    branch = yearly_branches.get(i, "")
                    star_text = "、".join(yearly_stars[i]) if i < len(yearly_stars) and yearly_stars[i] else "—"
                    label = f"**{palace_name}（流年命宫）**" if i == yearly.get("index") else palace_name
                    liunian_rows.append(f"| {label} | {branch} | {star_text} |")
                st.markdown("\n".join(liunian_rows))
                if yearly_names:
                    liunian_sel = st.selectbox(
                        "流年宫位交互（选择宫位看三方四正）",
                        yearly_names,
                        key="ziwei_liunian_palace_sel",
                    )
                    sel_idx = yearly_names.index(liunian_sel)
                    sel_branch = yearly_branches.get(sel_idx)
                    if sel_branch:
                        opp_branch, tri_branches = trine_opposite(sel_branch)

                        def _liunian_name_for_branch(branch):
                            for idx, br in yearly_branches.items():
                                if br == branch:
                                    return yearly_names[idx]
                            return ""

                        related = [(sel_branch, liunian_sel)]
                        related += [
                            (b, _liunian_name_for_branch(b))
                            for b in ([opp_branch] + tri_branches)
                            if b
                        ]
                        st.markdown("**流年三方四正**（流年地支定位，附本命主星供对照）")
                        for _branch, _name in related:
                            _star_text = "—"
                            if _name in yearly_names:
                                _name_idx = yearly_names.index(_name)
                                if _name_idx < len(yearly_stars) and yearly_stars[_name_idx]:
                                    _star_text = "、".join(yearly_stars[_name_idx])
                            _natal_p = palace_by_branch(ziwei_result, _branch)
                            _natal_text = "；".join(_palace_star_lines(_natal_p)) if _natal_p else "—"
                            st.markdown(
                                f"- **{_name or _branch}（{_branch}）**：流耀 {_star_text}；本命 {_natal_text}"
                            )
                        st.markdown(
                            ziwei_yearly_grid_html(ziwei_result, liunian_sel),
                            unsafe_allow_html=True,
                        )

        if decadal_list:
            st.markdown('<div class="mystic-card" style="margin-top:12px;"><h4>大限流转（点击卡片聚焦宫位）</h4>', unsafe_allow_html=True)
            decadal_cols = st.columns(3)
            for i, row in enumerate(decadal_list_rows(ziwei_result)):
                decadal_entry = decadal_list[i]
                with decadal_cols[i % 3]:
                    st.markdown(
                        f"**{row['palaceName']} · {row['age']} 岁**  \n"
                        f"{row['gz']} · {row['year']} 年  \n"
                        f"四化：{row['mutagen']}"
                    )
                    st.caption(ziwei_analysis.decadal_plain(ziwei_result, decadal_entry))
                    if st.button("🎯 聚焦此大限", key=f"ziwei_decadal_focus_btn_{i}", width="stretch"):
                        st.session_state["ziwei_decadal_focus"] = decadal_options[i + 1]
                        st.rerun()
            st.markdown("</div>", unsafe_allow_html=True)

        st.markdown('<div class="mystic-card" style="margin-top:12px;"><h4>十二宫意象</h4>', unsafe_allow_html=True)
        st.caption(f"参考典籍：{SOURCES['紫微宫位']}")
        cols = st.columns(3)
        for i, (palace_name, meaning) in enumerate(PALACE_MEANING.items()):
            cols[i % 3].markdown(f"**{palace_name}**：{meaning}")
        st.markdown("</div>", unsafe_allow_html=True)

        star_names = []
        for p in ziwei_result.get("palaces", []):
            for s in p.get("majorStars", []):
                star_names.append(s["name"])
            star_names.extend(p.get("minorStars", []))
            star_names.extend(p.get("adjectiveStars", []))
        unique_stars = list(dict.fromkeys(star_names))
        with st.expander("🌟 本命盘星曜详解"):
            st.caption(f"参考典籍：{SOURCES['紫微星曜']}")
            cols = st.columns(3)
            idx = 0
            for n in unique_stars:
                meaning = ZIWEI_STAR.get(n)
                if meaning:
                    cols[idx % 3].markdown(f"**{n}**：{meaning}")
                    idx += 1

        local_ziwei = build_local_ziwei_reading(ziwei_result)
        st.markdown('<div class="mystic-card" style="margin-top:10px;"><h4>紫微大白话命盘分析</h4>', unsafe_allow_html=True)
        st.markdown(local_ziwei)
        st.caption("来源：本地规则推断 + 古籍引用；仅作传统文化参考。")
        st.markdown("</div>", unsafe_allow_html=True)

        st.markdown('<div class="mystic-card" style="margin-top:10px;"><h4>AI 紫微分析（手动触发）</h4>', unsafe_allow_html=True)
        st.caption("仅在你点击按钮时调用 AI；不点击则不会发起请求。")
        st.caption(_ai_status_caption())
        _ziwei_ai_fp = _ai_chart_fp()
        if (
            st.session_state.get("ziwei_ai_fp") != _ziwei_ai_fp
            or "ziwei_ai_messages" not in st.session_state
        ):
            st.session_state.ziwei_ai_messages = db.load_ai_messages("ziwei", _ziwei_ai_fp)
            st.session_state.ziwei_ai_fp = _ziwei_ai_fp

        job = st.session_state.get("ai_job")
        if job and job.get("kind") == "ziwei":
            _ai_job_fragment()

        ziwei_btn, ziwei_regen, ziwei_clr = st.columns([3, 1, 1])
        if ziwei_btn.button("🤖 手动 AI 紫微分析", key="ziwei_ai_button", width="stretch", type="primary"):
            if st.session_state.get("ai_job"):
                st.warning("已有 AI 生成任务进行中，请先等待或停止。")
            else:
                context = ziwei_context_text(ziwei_result)
                st.session_state.ziwei_ai_context = context
                _start_ai_job(
                    "ziwei",
                    lambda evt: stream_ziwei_reading(
                        context, allow_online=allow_online,
                        max_tokens=_ai_depth_tokens(), cancel_event=evt,
                    ),
                    "ziwei_ai_messages",
                    local_ziwei,
                )
        if ziwei_regen.button("🔄 重新生成", key="ziwei_ai_regen", width="stretch"):
            if st.session_state.get("ai_job"):
                st.warning("已有 AI 生成任务进行中，请先等待或停止。")
            else:
                st.session_state.ai_regen_nonce = st.session_state.get("ai_regen_nonce", 0) + 1
                context = st.session_state.get("ziwei_ai_context")
                if context:
                    _start_ai_job(
                        "ziwei",
                        lambda evt: stream_ziwei_reading(
                            context, allow_online=allow_online,
                            max_tokens=_ai_depth_tokens(), cancel_event=evt,
                        ),
                        "ziwei_ai_messages",
                        local_ziwei,
                    )
                else:
                    st.info("暂无可重新生成的内容，请先点「手动 AI 紫微分析」。")
        if ziwei_clr.button("🧹 清空对话", key="ziwei_ai_clear", width="stretch"):
            st.session_state.ziwei_ai_messages = []
            st.session_state.ziwei_ai_context = None
            st.rerun()

        _render_ai_messages(st.session_state.ziwei_ai_messages, "ziwei", _ziwei_ai_fp)
        st.markdown("</div>", unsafe_allow_html=True)

        ziwei_question = st.chat_input("继续追问紫微问题……", key="ziwei_chat_input")
        if ziwei_question:
            if st.session_state.get("ai_job"):
                st.warning("已有 AI 生成任务进行中，请先等待或停止。")
            else:
                st.session_state.ziwei_ai_messages.append(
                    {"role": "user", "content": ziwei_question, "time": _ai_now()}
                )
                context = ziwei_context_text(ziwei_result)
                _start_ai_job(
                    "ziwei",
                    lambda evt: stream_ziwei_reading(
                        context, ziwei_question, allow_online=allow_online,
                        max_tokens=_ai_depth_tokens(), cancel_event=evt,
                    ),
                    "ziwei_ai_messages",
                    local_ziwei,
                    append=True,
                )

        if st.button("💾 保存此紫微命盘", width="stretch"):
            db.save_history(
                "紫微",
                {
                    "schema_version": SCHEMA_VERSION,
                    "姓名": name or "未填",
                    "五行局": ziwei_result.get("fiveElementsClass"),
                    "命主": ziwei_result.get("soul"),
                    "身主": ziwei_result.get("body"),
                    "农历四柱": ziwei_result.get("chineseDate"),
                    "宫位": [p["name"] for p in ziwei_result.get("palaces", [])],
                    "form": {
                        "历法": cal_type,
                        "年": y, "月": mo, "日": d, "时": h, "分": mi,
                        "闰月": is_leap_month,
                        "省": sel_province, "市": sel_city, "区": sel_district,
                        "真太阳时": use_true_solar,
                        "经度": longitude,
                        "性别": gender,
                        "子时": zi_time_mode,
                        "姓名": name or "",
                    },
                },
            )
            st.success("已保存到本地库 `mingli.db`。")

        ziwei_terms = []
        for p in ziwei_result.get("palaces", []):
            ziwei_terms.append(p["name"])
            for s in p.get("majorStars", []):
                ziwei_terms.append(s["name"])
            ziwei_terms.extend(p.get("minorStars", []))
            ziwei_terms.extend(p.get("adjectiveStars", []))
        ziwei_terms.append(ziwei_result.get("fiveElementsClass", ""))
        ziwei_terms.append(ziwei_result.get("soul", ""))
        ziwei_terms.append(ziwei_result.get("body", ""))
        render_citations(list(dict.fromkeys(ziwei_terms)), "紫微")


# ---------------------------------------------------------------------------
# 生肖
# ---------------------------------------------------------------------------

if active_module == "🐉 生肖命理":
    st.subheader("🐉 生肖命理")
    st.caption("生肖以出生年支为纲，合冲刑害是关系参考，具体仍要回到八字全盘。")
    st.caption("生肖由出生年支推得；合冲刑害破关系仅供传统民俗参考。")

    animal = ZHI_ANIMAL[year_zhi]
    zhi = SHENGXIAO[animal][0]
    element = SHENGXIAO[animal][1]
    desc = SHENGXIAO[animal][2]

    k1, k2, k3 = st.columns(3)
    k1.metric("生肖", animal)
    k2.metric("年支", year_zhi)
    k3.metric("五行", element)

    st.markdown('<div class="mystic-card" style="margin-top:6px;"><h4>生肖详解</h4>', unsafe_allow_html=True)
    st.caption(f"参考典籍：{SOURCES['生肖']}")
    st.markdown(f"**{animal}**（{WUXING[element]}）：{desc}")
    full = SHENGXIAO_FULL.get(animal, {})
    for aspect, content in full.items():
        st.markdown(f"**{aspect}**：{content}")
    st.markdown("</div>", unsafe_allow_html=True)

    att = zhi_atts[zhi]
    st.session_state["rp_shengxiao"] = {"animal": animal, "zhi": zhi, "element": element, "desc": desc, "att": att}

    def to_animals(value):
        if isinstance(value, tuple):
            return "、".join(shengxiaos[v] for v in value)
        if value:
            return shengxiaos[value]
        return "—"

    col_good, col_bad = st.columns(2)
    with col_good:
        st.markdown('<div class="mystic-card"><h4 class="rel-good">✔ 相合</h4>', unsafe_allow_html=True)
        st.markdown(f'<span class="chip">三合：{to_animals(att.get("合"))}</span>', unsafe_allow_html=True)
        st.markdown(f'<span class="chip">六合：{to_animals(att.get("六"))}</span>', unsafe_allow_html=True)
        st.markdown(f'<span class="chip">三会：{to_animals(att.get("会"))}</span>', unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)

    with col_bad:
        st.markdown('<div class="mystic-card"><h4 class="rel-bad">✘ 相冲刑害破</h4>', unsafe_allow_html=True)
        st.markdown(f'<span class="chip">相冲：{to_animals(att.get("冲"))}</span>', unsafe_allow_html=True)
        st.markdown(f'<span class="chip">相刑：{to_animals(att.get("刑"))} / 被刑：{to_animals(att.get("被刑"))}</span>', unsafe_allow_html=True)
        st.markdown(f'<span class="chip">相害：{to_animals(att.get("害"))}</span>', unsafe_allow_html=True)
        st.markdown(f'<span class="chip">相破：{to_animals(att.get("破"))}</span>', unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="mystic-card" style="margin-top:10px;"><h4>十二生肖关系矩阵</h4>', unsafe_allow_html=True)
    st.markdown(
        zodiac_relation_matrix_html(zhi_atts, shengxiaos, current_zhi=zhi),
        unsafe_allow_html=True,
    )
    st.caption("行＝自己，列＝对方；冲/刑/害/破以暖色显示，六合/三合/三会以冷色显示。")
    st.download_button(
        "⬇ 导出关系矩阵 HTML",
        data=zodiac_export_html(zhi_atts, shengxiaos, current_zhi=zhi, current_animal=animal),
        file_name=f"{animal}生肖关系矩阵.html",
        mime="text/html",
        width="stretch",
    )
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="mystic-card" style="margin-top:10px;"><h4>十二生肖五行速查</h4>', unsafe_allow_html=True)
    cols = st.columns(4)
    for i, (sx_name, val) in enumerate(SHENGXIAO.items()):
        cols[i % 4].markdown(f'<span class="chip">{sx_name} · {val[0]} · {val[1]}</span>', unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)

    if st.button("💾 保存此生肖命理", width="stretch"):
        db.save_history(
            "生肖",
            {
                "姓名": name or "未填",
                "生肖": animal,
                "年支": year_zhi,
                "五行": element,
                "性格": desc,
            },
        )
        st.success("已保存到本地库 `mingli.db`。")

    render_citations([animal, year_zhi, element], "综合")


# ---------------------------------------------------------------------------
# 姓名命理
# ---------------------------------------------------------------------------

if active_module == "📛 姓名命理":
    st.subheader("📛 姓名命理 · 姓名与八字合参")
    st.caption("姓名重在使用与音义，五行笔画只是民俗参考；可先试算，再决定是否沿用。")
    st.caption("用八字喜用神、汉字五行与古籍字义，分析姓名是否补益命局。")
    _name_bazi = _current_bazi_core()
    strength = _name_bazi["strength"]
    xishen = _name_bazi["xishen"]

    if not (name or "").strip():
        st.session_state["rp_name"] = None
        st.info("请先在左侧填写并确认姓名。")
    else:
        stroke_system = st.radio(
            "笔画体系",
            ["简体笔画", "康熙笔画"],
            horizontal=True,
            key="name_stroke_system",
            help="简体笔画按现行简化字计；康熙笔画按繁体本字（《康熙字典》体例）计，是传统姓名五格常用口径。",
        )
        wuxing_school = st.radio(
            "五行流派",
            ["手工校订", "顺时字典"],
            horizontal=True,
            key="name_wuxing_school",
            help="手工校订：常用字沿用项目人工校订五行，其余由顺时字典补齐；顺时字典：全部采用顺时字典的五行口径。",
        )
        name_analysis = analyze_name(name, xishen, stroke_system=stroke_system, wuxing_school=wuxing_school)
        st.session_state["rp_name"] = {
            "name": name,
            "stroke_system": stroke_system,
            "wuxing_school": wuxing_school,
            "analysis": name_analysis,
        }

        st.markdown('<div class="mystic-card"><h4>姓名用字与喜用对照</h4>', unsafe_allow_html=True)
        n1, n2, n3 = st.columns(3)
        n1.metric("喜用五行", "、".join(xishen["favorite_list"]))
        n2.metric("忌神五行", "、".join(xishen["avoid_list"]))
        n3.metric("整体倾向", "补益" if name_analysis["score"] > 0 else ("冲忌" if name_analysis["score"] < 0 else "中性"))
        st.markdown(
            f"**姓名结构**：姓氏「{name_analysis['surname']}」"
            f"（{'复姓' if name_analysis['surname_len'] == 2 else '单姓'}）"
            f"　名字「{name_analysis['given'] or '—'}」"
        )
        for w in name_analysis["warnings"]:
            st.warning(w)
        st.dataframe(pd.DataFrame(name_analysis["rows"]), hide_index=True)
        relation_counts, wx_counts = name_distribution(name_analysis["rows"])
        chart_c1, chart_c2 = st.columns(2)
        with chart_c1:
            st.markdown("**补益 / 中和 / 冲忌分布**")
            st.bar_chart(
                pd.DataFrame({"次数": list(relation_counts.values())}, index=list(relation_counts.keys())),
                height=200,
            )
        with chart_c2:
            st.markdown("**姓名五行分布**")
            st.bar_chart(
                pd.DataFrame({"次数": list(wx_counts.values())}, index=list(wx_counts.keys())),
                height=200,
            )
        st.markdown(f"**结论**：{name_analysis['overall']}")
        st.markdown("</div>", unsafe_allow_html=True)

        st.markdown('<div class="mystic-card" style="margin-top:6px;"><h4>三才五格（民俗参考）</h4>', unsafe_allow_html=True)
        if name_analysis["wuge"]:
            wg_cols = st.columns(5)
            for i, (key, val) in enumerate(name_analysis["wuge"].items()):
                luck = wuge_luck(val)
                color = luck["color"] if luck else "#8a7b63"
                label = luck["label"] if luck else "未收录"
                luck_desc = luck["desc"] if luck else "数理未收录，暂不判断吉凶。"
                wg_cols[i].markdown(
                    f'<div title="{key}：{luck_desc}" style="border:1px solid {color};border-radius:12px;padding:8px 6px;text-align:center;">'
                    f'<div style="color:#7a7060;font-size:12px;">{key}</div>'
                    f'<div style="font-size:22px;font-weight:700;color:#3a2f22;">{val}</div>'
                    f'<div style="color:{color};font-size:12px;">{label}</div></div>',
                    unsafe_allow_html=True,
                )
            st.caption(
                "吉：" + WUGE_LUCK_MEANING["吉"] + "　"
                "半吉：" + WUGE_LUCK_MEANING["半吉"] + "　"
                "凶：" + WUGE_LUCK_MEANING["凶"]
            )
            st.caption("五格数理为后世民俗法，仅作参考，不替代八字喜用神判断。")
        else:
            st.caption("部分用字笔画暂未收录，或字数不符合常见姓名结构，本工具不强行推算五格；以八字喜用神与古籍字义为主。")
        if stroke_system == "康熙笔画":
            missing = [ch for ch in name_analysis["chars"] if ch not in KANGXI_STROKES]
            if missing:
                st.caption("康熙笔画库未收录字「" + "、".join(missing) + "」，按简体笔画计。")
        st.markdown("</div>", unsafe_allow_html=True)

        st.markdown('<div class="mystic-card" style="margin-top:6px;"><h4>白话结论</h4>', unsafe_allow_html=True)
        st.markdown(name_analysis["overall"])
        for row in name_analysis["rows"]:
            st.markdown(
                f"**{row['字']}**（部首 {row.get('部首', '—')} · 五行 {row['五行']} · 笔画 {row['笔画']}）：{row['说明']}"
            )
        st.markdown("</div>", unsafe_allow_html=True)
        name_summary_lines = [
            f"姓名：{name}",
            f"结构：姓氏「{name_analysis['surname']}」（{'复姓' if name_analysis['surname_len'] == 2 else '单姓'}）名字「{name_analysis['given'] or '—'}」",
            f"口径：{stroke_system} · 五行流派 {wuxing_school}",
        ]
        name_summary_lines.extend(
            f"{row['字']}（部首 {row.get('部首', '—')} · 五行 {row['五行']} · 笔画 {row['笔画']}）：{row['说明']}"
            for row in name_analysis["rows"]
        )
        name_summary_lines.append(name_analysis["overall"])
        if name_analysis["wuge"]:
            name_summary_lines.append(
                "五格：" + "　".join(f"{key}{value}" for key, value in name_analysis["wuge"].items())
            )
        name_summary_text = "\n".join(name_summary_lines)
        name_copy_id = "copy-name-" + hashlib.md5(
            (name + stroke_system).encode("utf-8")
        ).hexdigest()[:10]
        st.html(
            report_utils.copy_button_html(name_summary_text, "📋 复制姓名分析", name_copy_id),
            unsafe_allow_javascript=True,
        )

        suggestions = name_suggestions(
            name_analysis["chars"],
            xishen["favorite_list"],
            xishen["avoid_list"],
            stroke_system,
            wuxing_school,
        )
        if suggestions:
            st.markdown('<div class="mystic-card" style="margin-top:6px;"><h4>用字参考（补喜用）</h4>', unsafe_allow_html=True)
            st.caption("以下常见字五行匹配喜用神，可作取名/改名参考；实际取名还需结合音、形、义与姓氏声调。")
            chips = []
            for s in suggestions:
                stroke_text = s["笔画"] if s["笔画"] is not None else "未定"
                chips.append(f"**{s['字']}**（{s['五行']}·{stroke_text}画）")
            st.markdown("　".join(chips))
            st.markdown("</div>", unsafe_allow_html=True)

        combos = name_combination_suggestions(
            name_analysis["chars"],
            xishen["favorite_list"],
            xishen["avoid_list"],
            stroke_system,
            wuxing_school,
        )
        if combos:
            st.markdown('<div class="mystic-card" style="margin-top:6px;"><h4>改名 / 取名搭配候选</h4>', unsafe_allow_html=True)
            st.caption("把喜用用字与姓氏组合，并按三才五格吉凶数排序；仅作民俗参考。")
            for combo in combos:
                wuge_text = "　".join(f"{key}{value}" for key, value in combo["五格"].items())
                st.markdown(
                    f"**{name_analysis['surname']}{combo['名']}**"
                    f"（五行 {combo['五行']} · 五格 {combo['吉数']}吉 / "
                    f"{combo['半吉数']}半吉 / {combo['凶数']}凶 · 音律 {combo['音律']}）"
                )
                st.caption(wuge_text)
            st.markdown("</div>", unsafe_allow_html=True)

        with st.form("name_probe_form"):
            probe_input = st.text_input(
                "试算其他姓名（可选）",
                key="name_probe_input",
                help="输入任意姓名，按当前喜用神与笔画体系即时试算，不改变已确认姓名。",
            )
            probe_submit = st.form_submit_button("🔍 试算此姓名")
        if probe_submit and probe_input.strip():
            probe = analyze_name(probe_input, xishen, stroke_system=stroke_system, wuxing_school=wuxing_school)
            st.markdown('<div class="mystic-card" style="margin-top:6px;"><h4>试算结果</h4>', unsafe_allow_html=True)
            st.markdown(
                f"**{probe_input.strip()}**：姓氏「{probe['surname']}」"
                f"　名字「{probe['given'] or '—'}」"
            )
            for w in probe["warnings"]:
                st.warning(w)
            for r in probe["rows"]:
                st.markdown(
                    f"- **{r['字']}**（部首 {r.get('部首', '—')} · 五行 {r['五行']} · 笔画 {r['笔画']}）：{r['说明']}"
                )
            st.markdown(f"**结论**：{probe['overall']}")
            if probe["wuge"]:
                wuge_text = "　".join(f"{key}{value}" for key, value in probe["wuge"].items())
                st.caption(wuge_text)
            st.markdown("</div>", unsafe_allow_html=True)

        render_citations(name_analysis["chars"], "姓名")

        st.markdown('<div class="mystic-card" style="margin-top:6px;"><h4>AI 姓名分析（手动触发）</h4>', unsafe_allow_html=True)
        st.caption("仅在你点击按钮时调用 AI；不点击则不会发起请求。")
        st.caption(_ai_status_caption())
        _name_ai_fp = _ai_chart_fp()
        if (
            st.session_state.get("name_ai_fp") != _name_ai_fp
            or "name_ai_messages" not in st.session_state
        ):
            st.session_state.name_ai_messages = db.load_ai_messages("name", _name_ai_fp)
            st.session_state.name_ai_fp = _name_ai_fp

        job = st.session_state.get("ai_job")
        if job and job.get("kind") == "name":
            _ai_job_fragment()

        name_btn, name_regen, name_clr = st.columns([3, 1, 1])
        if name_btn.button("🤖 手动 AI 姓名分析", key="name_ai_button", width="stretch", type="primary"):
            if st.session_state.get("ai_job"):
                st.warning("已有 AI 生成任务进行中，请先等待或停止。")
            else:
                context = name_context_text(name, gender, day_gan, strength, xishen, name_analysis)
                prompt = (
                    "你是姓名学与八字合参助手。请基于以下姓名与八字喜用信息，用通俗中文给出白话结论，"
                    "分点说明：姓名五行是否补益命局、音形义建议、古籍字义依据、注意事项。"
                    "不要夸大、不要恐吓、不要下绝对断言，并明确标注这是传统文化参考。\n\n" + context
                )
                st.session_state.name_ai_prompt = prompt
                _start_ai_job(
                    "name",
                    lambda evt: stream_chat(
                        prompt, allow_online=allow_online,
                        max_tokens=_ai_depth_tokens(), cancel_event=evt,
                    ),
                    "name_ai_messages",
                    name_analysis["overall"],
                )
        if name_regen.button("🔄 重新生成", key="name_ai_regen", width="stretch"):
            if st.session_state.get("ai_job"):
                st.warning("已有 AI 生成任务进行中，请先等待或停止。")
            else:
                st.session_state.ai_regen_nonce = st.session_state.get("ai_regen_nonce", 0) + 1
                prompt = st.session_state.get("name_ai_prompt")
                if prompt:
                    _start_ai_job(
                        "name",
                        lambda evt: stream_chat(
                            prompt, allow_online=allow_online,
                            max_tokens=_ai_depth_tokens(), cancel_event=evt,
                        ),
                        "name_ai_messages",
                        name_analysis["overall"],
                    )
                else:
                    st.info("暂无可重新生成的内容，请先点「手动 AI 姓名分析」。")
        if name_clr.button("🧹 清空对话", key="name_ai_clear", width="stretch"):
            st.session_state.name_ai_messages = []
            st.session_state.name_ai_prompt = None
            st.rerun()

        _render_ai_messages(st.session_state.name_ai_messages, "name", _name_ai_fp)
        st.markdown("</div>", unsafe_allow_html=True)

        name_question = st.chat_input("继续追问姓名问题……", key="name_chat_input")
        if name_question:
            if st.session_state.get("ai_job"):
                st.warning("已有 AI 生成任务进行中，请先等待或停止。")
            else:
                st.session_state.name_ai_messages.append(
                    {"role": "user", "content": name_question, "time": _ai_now()}
                )
                context = name_context_text(name, gender, day_gan, strength, xishen, name_analysis)
                prompt = "用户追问姓名问题，请结合之前的姓名与八字信息回答：" + name_question + "\n\n" + context
                _start_ai_job(
                    "name",
                    lambda evt: stream_chat(
                        prompt, allow_online=allow_online,
                        max_tokens=_ai_depth_tokens(), cancel_event=evt,
                    ),
                    "name_ai_messages",
                    name_analysis["overall"],
                    append=True,
                )


# ---------------------------------------------------------------------------
# 古书合参
# ---------------------------------------------------------------------------

if active_module == "📜 古书合参":
    st.subheader("📜 古书合参 · 多典互证")
    st.caption("输入一个关键词，系统会在本地古籍中检索原文；多书互证比单书命中更可信。")
    st.caption("在本地古籍库中检索关键词，按典籍并列原文，并给出合参提示。仅供研读参考。")

    if "classics_ai_messages" not in st.session_state:
        st.session_state.classics_ai_messages = []
    if st.session_state.get("_classics_query_prefill"):
        st.session_state["classics_query"] = st.session_state.pop("_classics_query_prefill")

    classic_books = db.list_classic_books()
    if not classic_books:
        st.info("古籍库为空，可运行 `python build_classics.py` 抓取入库。")
    else:
        classic_schools = db.list_classic_schools()
        classic_total = db.count("classics")
        classic_c1, classic_c2 = st.columns(2)
        classic_c1.metric("收录典籍", f"{len(classic_books)} 部")
        classic_c2.metric("原文条目", f"{classic_total} 条")
        st.markdown(
            "已入库："
            + "、".join(f"《{b}》" for b in classic_books)
            + "。",
        )
        st.caption("择日快捷检索（点击填入关键词后，再点搜索确认）：")
        _zeji_quick_cols = st.columns(4)
        for _i, _kw in enumerate(("建除", "黄道", "黑道", "彭祖百忌", "二十八宿", "玉堂", "青龙", "角宿")):
            if _zeji_quick_cols[_i % 4].button(_kw, key=f"classics_zeji_quick_{_i}", width="stretch"):
                st.session_state["_classics_query_prefill"] = _kw
                st.rerun()

        with st.form("classics_search_form"):
            query = st.text_input(
                "输入合参关键词（如：伤官、火、乾、紫微、鼠、财）",
                key="classics_query",
            )
            classic_book_filter = st.selectbox(
                "按典籍筛选（可选）",
                ["全部"] + classic_books,
                key="classic_book_filter",
            )
            classic_school_filter = st.selectbox(
                "按流派筛选（可选）",
                ["全部"] + classic_schools,
                key="classic_school_filter",
            )
            submitted = st.form_submit_button("🔍 搜索 / 确认", width="stretch", type="primary")
        if submitted and query:
            hits = db.search_classics(query, context_chars=80)
            if classic_book_filter != "全部":
                hits = [h for h in hits if h.get("book") == classic_book_filter]
            if classic_school_filter != "全部":
                hits = [h for h in hits if (h.get("school") or "") == classic_school_filter]
            if not hits:
                st.warning("未在所选典籍中检索到该关键词，可换用更短、更通用的词或选择全部典籍。")
                st.session_state["classics_last_result"] = {
                    "query": query,
                    "books": [],
                    "school_summary": [],
                }
            else:
                ranked = db.rank_classic_hits(hits)
                st.session_state["classics_last_result"] = {
                    "query": query,
                    "books": [r.get("book", "") for r in ranked],
                    "school_summary": classics_export.ranked_school_summary(ranked),
                    "ranked": [
                        {
                            "book": r.get("book", ""),
                            "hit_count": r.get("hit_count", 0),
                            "title_count": r.get("title_count", 0),
                            "school": r.get("school", "") or "未标注流派",
                        }
                        for r in ranked
                    ],
                }
                expanded_terms = db.expand_classic_terms(query)
                if len(expanded_terms) > 1:
                    st.caption("同义扩展检索：" + "、".join(expanded_terms) + "（简繁已归一；命中处按原文高亮）")
                classic_status = classics_export.classify_classic_hits(ranked)
                syn_status = classic_status["status"]
                syn_icon = classic_status["icon"]
                confidence = classic_status["confidence"]
                ranked_books = classic_status["books"]

                c1, c2, c3, c4 = st.columns(4)
                c1.metric("命中典籍", f"{len(ranked)} 部")
                c2.metric("命中条目", f"{len(hits)} 条")
                c3.metric("命中条目最多", f"《{ranked[0]['book']}》" if ranked else "—")
                c4.metric("合参状态", f"{syn_icon} {syn_status}")
                classic_export_col_md, classic_export_col_cite, classic_export_col_csv = st.columns(3)
                classic_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                classic_export_col_md.download_button(
                    "⬇ 导出合参 Markdown（含目录/锚点）",
                    data=classics_export.ranked_hits_to_detailed_markdown(ranked, query),
                    file_name=f"古书合参_{classic_stamp}.md",
                    mime="text/markdown",
                    width="stretch",
                )
                classic_export_col_cite.download_button(
                    "⬇ 导出引用版（角标/出处）",
                    data=classics_export.ranked_hits_to_cited_markdown(ranked, query),
                    file_name=f"古书合参引用_{classic_stamp}.md",
                    mime="text/markdown",
                    width="stretch",
                )
                classic_export_col_csv.download_button(
                    "⬇ 导出合参 CSV",
                    data=classics_export.ranked_hits_to_csv(ranked),
                    file_name=f"古书合参_{classic_stamp}.csv",
                    mime="text/csv",
                    width="stretch",
                )
                all_citations = classics_export.ranked_citations_text(ranked)
                if all_citations:
                    st.html(
                        report_utils.copy_button_html(
                            all_citations,
                            label="📋 复制全部命中引用",
                            button_id="classics_copy_all_citations",
                        ),
                        unsafe_allow_javascript=True,
                    )

                st.markdown('<div class="mystic-card"><h4>合参结论</h4>', unsafe_allow_html=True)
                book_line = "、".join(f"《{b}》" for b in ranked_books)
                if syn_status == "多书互证":
                    st.markdown(
                        f"**{syn_icon} 多书互证**：「{query}」见于 **{len(ranked)} 部典籍**"
                        f"（{book_line}），重合论述可互相印证。"
                        f"本库命中条目最多为 **《{ranked[0]['book']}》**（命中 {ranked[0]['hit_count']} 条、"
                        f"涉及 {ranked[0]['title_count']} 个章节/条目），"
                        "其余典籍并列参照；分歧处以原文为准，不强行唯一。"
                    )
                elif syn_status == "单书命中":
                    st.markdown(
                        f"**{syn_icon} 单书命中**：「{query}」目前仅见于 **《{ranked[0]['book']}》**"
                        f"（命中 {ranked[0]['hit_count']} 条）。"
                        "本库暂无其他典籍互证，结论置信度偏低，建议补充资料或改用更通用的关键词。"
                    )
                else:
                    st.markdown(
                        f"**{syn_icon} 并列呈现（分歧待判）**：「{query}」在 {len(ranked)} 部典籍中"
                        f"（{book_line}）命中量相同，暂不强行分高下。"
                        "请逐条对照下方原文，或用 AI 合参总结标注各书异同。"
                    )
                st.markdown(
                    "> 合参原则：命中条数多仅表示该典收录篇幅较多，不等同于唯一正确；"
                    "多部典籍同一主题互证处更可信，互相矛盾处并列呈现、标注出处。",
                )
                st.caption(f"合参置信度：{confidence}")
                school_summary = classics_export.ranked_school_summary(ranked)
                if len(school_summary) > 1:
                    st.markdown("**按流派聚合**：")
                    for _g in school_summary:
                        st.markdown(
                            f"- {_g['school']}：《{'》《'.join(_g['books'])}》"
                            f" 命中 {_g['hit_count']} 条 / {_g['title_count']} 章"
                        )
                    st.caption("多流派均有收录仅说明覆盖范围，不构成观点互证；需逐条对照原文或使用 AI 合参总结标注异同。")
                st.markdown("</div>", unsafe_allow_html=True)

                st.markdown('<div style="height:8px"></div>', unsafe_allow_html=True)
                _cite_copy_seq = 0
                for entry in ranked:
                    book = entry["book"]
                    items = entry["items"]
                    st.markdown(f'<div class="mystic-card" style="margin-top:10px;"><h4>《{book}》</h4>', unsafe_allow_html=True)
                    st.caption(f"命中 {entry['hit_count']} 条 · 覆盖 {entry['title_count']} 个章节/条目 · 权重 {entry['score']}")
                    _school = entry.get("school") or "未标注流派"
                    _source_label = entry.get("source_label") or "未记录来源"
                    _source_url = entry.get("source_url") or ""
                    _source_version = entry.get("source_version") or ""
                    _fetched_at = entry.get("fetched_at") or "未记录入库时间"
                    _source_text = f"流派：{_school} · 来源：{_source_label}"
                    if _source_version:
                        _source_text += f" · 版本 {_source_version}"
                    if _source_url:
                        _source_text += f" · {_source_url}"
                    _source_text += f" · 入库 {_fetched_at}"
                    st.caption(_source_text)
                    title_groups = {}
                    for item in items:
                        title_groups.setdefault(item["title"], []).append(item)
                    for title, group_items in list(title_groups.items())[:5]:
                        with st.expander(
                            f"《{book}》·{title}（{len(group_items)} 条）",
                            expanded=False,
                        ):
                            for item in group_items:
                                st.markdown(
                                    f"- {classics_export.mark_highlight(item['snippet'])}",
                                    unsafe_allow_html=True,
                                )
                            _cite_copy_seq += 1
                            st.html(
                                report_utils.copy_button_html(
                                    classics_export.citation_block(book, title, group_items),
                                    label="📋 复制本章引用",
                                    button_id=f"cite_copy_{_cite_copy_seq}",
                                ),
                                unsafe_allow_javascript=True,
                            )
                    if len(title_groups) > 5:
                        with st.expander(f"展开全部 {len(title_groups)} 个章节/条目"):
                            for title, group_items in title_groups.items():
                                st.markdown(f"**《{book}》·{title}（{len(group_items)} 条）**")
                                for item in group_items:
                                    st.markdown(
                                        f"- {classics_export.mark_highlight(item['snippet'])}",
                                        unsafe_allow_html=True,
                                    )
                                _cite_copy_seq += 1
                                st.html(
                                    report_utils.copy_button_html(
                                        classics_export.citation_block(book, title, group_items),
                                        label="📋 复制本章引用",
                                        button_id=f"cite_copy_{_cite_copy_seq}",
                                    ),
                                    unsafe_allow_javascript=True,
                                )
                    st.markdown("</div>", unsafe_allow_html=True)

                job = st.session_state.get("ai_job")
                if job and job.get("kind") == "classics":
                    _ai_job_fragment()

                if st.button("🤖 用 AI 生成合参总结", width="stretch", type="primary"):
                    if st.session_state.get("ai_job"):
                        st.warning("已有 AI 生成任务进行中，请先等待或停止。")
                    else:
                        passages = [
                            (r["book"], r["title"], r["snippet"])
                            for r in hits[:20]
                        ]
                        context = "\n\n".join(f"《{b}》·{t}\n{s}" for b, t, s in passages[:8])
                        prompt = (
                            "你是一位严谨的命理典籍研究助手。请基于以下古籍原文，对主题「" + query + "」进行合参，"
                            "用中文给出最稳妥、最可溯源的结论：先给结论，再分点说明各书异同，并标注主要出处。"
                            "若各书有分歧，请并列说明，不要强行唯一。\n\n古籍原文：\n" + context
                        )
                        _start_ai_job(
                            "classics",
                            lambda evt: stream_chat(
                                prompt, allow_online=allow_online,
                                max_tokens=_ai_depth_tokens(), cancel_event=evt,
                            ),
                            "classics_ai_messages",
                            "",
                        )

                if st.session_state.classics_ai_messages:
                    _render_ai_messages(st.session_state.classics_ai_messages)
        elif submitted and not query:
            st.warning("请输入要合参的关键词。")


# ---------------------------------------------------------------------------
# 流派合参
# ---------------------------------------------------------------------------

if active_module == "⚖️ 流派合参":
    st.subheader("⚖️ 八字五派合参")
    st.caption("同一生辰跑子平用神 / 神煞 / 纳音 / 调候 / 旺衰五套规则，重合为高置信、分歧为变量；权重由已发生案例反向校准。")
    _school_bazi = _current_bazi_core()
    pairs = _school_bazi["pairs"]
    yun = _school_bazi["yun"]

    school_outputs, school_chart = schools.run_all_schools(pairs)
    weights = {w["school"]: w["weight"] for w in db.list_school_weights()}

    _school_count_rows = {}
    _school_conn = db.get_conn()
    _school_rows = _school_conn.execute(
        "SELECT school, COUNT(*) AS n FROM classics "
        "WHERE school IS NOT NULL AND school != '' GROUP BY school"
    ).fetchall()
    _school_conn.close()
    for _row in _school_rows:
        _school_count_rows[_row["school"]] = _row["n"]
    _school_chips = "".join(
        f'<span class="chip">《{meta["名称"]}》 {_school_count_rows.get(key, 0)} 条古籍</span>'
        for key, meta in schools.SCHOOL_META.items()
    )
    st.markdown('<div class="mystic-card" style="margin-top:6px;"><h4>各流派古籍覆盖</h4>', unsafe_allow_html=True)
    st.markdown(_school_chips, unsafe_allow_html=True)
    st.caption("命中条数仅表示本库该流派收录量，不等同于该流派结论更强。")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="mystic-card" style="margin-top:6px;"><h4>五派结论</h4>', unsafe_allow_html=True)
    for out in school_outputs:
        meta = schools.SCHOOL_META[out["school"]]
        with st.expander(f"{meta['名称']} · 引用 {meta['引用']}", expanded=(out['school'] == '子平用神')):
            for dim_name in ("身强弱", "用神", "格局", "神煞"):
                dim = out.get(dim_name)
                if not dim:
                    continue
                if dim_name == "用神":
                    st.markdown(f"**{dim_name}**：{'、'.join(dim['value']) or '—'}")
                else:
                    st.markdown(f"**{dim_name}**：{dim['value']}")
                st.caption(f"依据：{dim['basis']}　|　出处：{dim['cites']}")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="mystic-card" style="margin-top:10px;"><h4>重合 / 矛盾</h4>', unsafe_allow_html=True)

    strength_outputs = []
    for out in school_outputs:
        dim = out.get("身强弱")
        if dim:
            strength_outputs.append({"school": out["school"], "身强弱": {"value": schools.norm_strength(dim["value"]), "basis": dim["basis"]}})
    strength_vote = schools.categorical_vote(strength_outputs, "身强弱", weights)
    strength_level = schools.level_from_confidence(strength_vote["confidence"], strength_vote["voter_count"])
    st.markdown(
        f"**身强弱（投票）**：{strength_vote['winner']}（{strength_vote['voter_count']} 派参与，置信{strength_level}，"
        f"重合度 {strength_vote['confidence']*100:.0f}%）"
    )
    for d in strength_vote["contradictions"]:
        st.caption(f"　· 矛盾：{schools.SCHOOL_META[d['school']]['名称']} 认为 {d['value']}（{d['basis']}）")

    ys = schools.yongshen_consensus(school_outputs, weights)
    if ys["ranked"]:
        parts = []
        for wx, sup in ys["ranked"]:
            tag = "高置信" if sup >= 2 else "单派主张"
            parts.append(f"{wx}（支持 {sup:.1f}，{tag}）")
        st.markdown(f"**用神（五行聚合）**：{'、'.join(parts)}")
        for d in ys["details"]:
            st.caption(f"　· {schools.SCHOOL_META[d['school']]['名称']} 取用「{'、'.join(d['value'])}」：{d['basis']}")

    geju_vote = schools.categorical_vote(school_outputs, "格局", weights)
    if geju_vote["winner"]:
        geju_level = schools.level_from_confidence(geju_vote["confidence"], geju_vote["voter_count"])
        st.markdown(f"**格局**：{geju_vote['winner']}（置信{geju_level}）")

    shensha_vote = schools.categorical_vote(school_outputs, "神煞", weights)
    if shensha_vote["winner"]:
        st.markdown(f"**神煞吉凶**：{shensha_vote['winner']}（神煞派）")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="mystic-card" style="margin-top:10px;"><h4>大运吉凶 · 五派对照</h4>', unsafe_allow_html=True)
    dayun_zw_rows = []
    if yun:
        try:
            for dy in yun.getDaYun()[:8]:
                gz = dy.getGanZhi()
                if not gz:
                    continue
                vs = schools.verdicts(school_chart, gz)
                score = 0.0
                for school_key, verdict in vs.items():
                    w = weights.get(school_key, 1.0)
                    score += w if verdict == "吉" else (-w if verdict == "凶" else 0.0)
                consensus = "吉" if score > 0 else ("凶" if score < 0 else "平")
                row = {"大运": gz, "起止": f"{dy.getStartYear()}–{dy.getEndYear()}", "加权合参": consensus}
                for school_key, verdict in vs.items():
                    row[schools.SCHOOL_META[school_key]["名称"]] = verdict
                dayun_zw_rows.append(row)
        except Exception as exc:  # noqa: BLE001
            st.caption(f"大运解析失败：{exc}")
    if dayun_zw_rows:
        st.dataframe(pd.DataFrame(dayun_zw_rows), hide_index=True)
    else:
        st.caption("暂无可展示的大运（请确认出生信息后查看八字页签大运）。")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="mystic-card" style="margin-top:10px;"><h4>反向校准 · 真实案例</h4>', unsafe_allow_html=True)
    st.caption("先确保左侧出生信息与该案例一致，再录入其某段大运/流年的已发生结果；各流派判断与实际一致则命中，权重随之更新。")
    with st.form("school_case_form"):
        c1, c2, c3, c4 = st.columns([3, 2, 2, 2])
        case_name = c1.text_input("命主 / 备注", value=name or "")
        case_period = c2.selectbox("时间段", ["大运", "流年"])
        case_gz = c3.text_input("干支（如 甲子）", value="")
        case_outcome = c4.selectbox("实际结果", ["吉", "平", "凶"])
        case_submit = st.form_submit_button("💾 保存案例并重算权重", width="stretch", type="primary")
    if case_submit:
        gz_clean = (case_gz or "").strip()
        if len(gz_clean) == 2 and gz_clean[0] in schools.GAN_WUXING and gz_clean[1] in schools.ZHI_WUXING:
            case_form = {
                "历法": cal_type, "年": y, "月": mo, "日": d, "时": h, "分": mi,
                "闰月": is_leap_month, "省": sel_province, "市": sel_city, "区": sel_district,
                "真太阳时": use_true_solar, "经度": longitude, "性别": gender, "子时": zi_time_mode, "姓名": name or "",
            }
            db.add_case(case_name, case_form, case_period, gz_clean, case_outcome)
            for school_key in schools.SCHOOL_META:
                verdict = schools.school_verdict(school_key, school_chart, gz_clean)
                db.update_school_weight(school_key, verdict == case_outcome)
            st.success("案例已入库，权重已重算。")
            st.rerun()
        else:
            st.warning("请输入正确的两字干支（如「甲子」）。")

    wrows = db.list_school_weights()
    wtable = []
    for r in wrows:
        wtable.append({
            "流派": schools.SCHOOL_META[r["school"]]["名称"],
            "命中": r["hits"],
            "样本": r["total"],
            "权重": r["weight"],
        })
    st.dataframe(pd.DataFrame(wtable), hide_index=True)
    if wrows:
        chart_names = [schools.SCHOOL_META[r["school"]]["名称"] for r in wrows]
        chart_df = pd.DataFrame(
            {
                "权重": [r["weight"] for r in wrows],
                "样本": [r["total"] for r in wrows],
            },
            index=chart_names,
        )
        st.bar_chart(chart_df)
        st.caption(
            "权重 = 命中 / 样本。样本为已录入并参与校准的真实案例数；"
            "样本为 0 时按等权 1.0 处理，样本越多，权重越能反映该流派与已发生结果的吻合度。"
        )

    case_rows = db.list_cases(50)
    if case_rows:
        st.markdown("**已录入案例**")
        for cr in case_rows:
            cc = dict(cr)
            del_col, _ = st.columns([1, 5])
            if del_col.button("删除", key=f"case_del_{cc['id']}"):
                db.delete_case(cc["id"])
                st.rerun()
            st.caption(f"[{cc['created_at']}] {cc['name'] or '未命名'} · {cc['period_type']} {cc['ganzhi']} · 实际 {cc['outcome']}")
    else:
        st.caption("暂无案例。录入至少若干条后，权重会从等权开始逐步校准。")
    st.markdown("</div>", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# 综合报告（只读快照）
# ---------------------------------------------------------------------------

def _report_citation_searches(rp_bz, rp_zw, rp_sx, rp_nm):
    """从已计算模块中提炼可溯源关键词，供报告页展开查看古籍原文。"""
    modules = []
    if rp_bz:
        keywords = []
        for stem, branch in rp_bz.get("pairs", []):
            keywords.append(stem)
            keywords.append(branch)
            keywords.append(GAN_WUXING.get(stem, ""))
            keywords.append(ZHI_WUXING.get(branch, ""))
        keywords.extend(rp_bz.get("xishen", {}).get("favorite_list", []))
        keywords.append(rp_bz.get("geju", {}).get("name", ""))
        for item in rp_bz.get("shensha", [])[:2]:
            keywords.append(item.get("name", ""))
        modules.append(("八字", keywords))
    if rp_zw:
        keywords = [rp_zw.get("fiveElementsClass", ""), rp_zw.get("soul", ""), rp_zw.get("body", "")]
        for palace in rp_zw.get("palaces", []):
            if palace.get("name") in ("命宫", "身宫"):
                for star in palace.get("majorStars", []):
                    keywords.append(star.get("name", ""))
        for text in collect_mutagen(rp_zw):
            star_name = text.split("（", 1)[0]
            keywords.append(star_name)
        modules.append(("紫微", keywords))
    if rp_sx:
        modules.append(("生肖", [rp_sx.get("animal", ""), rp_sx.get("zhi", ""), rp_sx.get("element", "")]))
    if rp_nm:
        keywords = []
        for row in rp_nm.get("analysis", {}).get("rows", []):
            keywords.append(row.get("字", ""))
            keywords.append(row.get("五行", ""))
        modules.append(("姓名", keywords))
    return modules


def _build_report_citation_blocks(rp_bz, rp_zw, rp_sx, rp_nm, limit=3):
    """返回 [(模块名, 关键词, ranked_hits), ...]，供报告页定位原文引用。"""
    blocks = []
    for module, raw_keywords in _report_citation_searches(rp_bz, rp_zw, rp_sx, rp_nm):
        seen = set()
        keywords = []
        for keyword in raw_keywords:
            keyword = (keyword or "").strip()
            if keyword and keyword not in seen and 1 <= len(keyword) <= 4:
                seen.add(keyword)
                keywords.append(keyword)
        for keyword in keywords[:limit]:
            try:
                hits = db.search_classics(keyword)
            except Exception:
                continue
            ranked = db.rank_classic_hits(hits)
            if ranked:
                blocks.append((module, keyword, ranked))
    return blocks


if active_module == "📋 综合报告":
    st.subheader("📋 综合报告")
    st.caption("报告只汇总当前会话已经算出的内容；规则结果与 AI 内容会分开标注。")
    st.caption("把本次会话已算出的八字、紫微、生肖、姓名结果拼成一份可导出的 Markdown 报告（只读快照）。")
    full = _ensure_full_report_data()
    report_mode = st.radio(
        "报告模板",
        ["完整版", "简洁版"],
        index=0,
        horizontal=True,
        key="report_template",
    )
    report_brief = report_mode == "简洁版"
    report_variant = "简洁版" if report_brief else "完整版"

    ri = st.session_state.get("report_inputs") or {}
    rep_name = (ri.get("name") or "").strip() or "未填"
    rep_name_raw = (ri.get("name") or "").strip()
    inputs = [
        ("历法类型", ri.get("cal_type", "")),
        ("原始出生时间", f"{ri.get('y', 0):04d}-{ri.get('mo', 0):02d}-{ri.get('d', 0):02d} {ri.get('h', 0):02d}:{ri.get('mi', 0):02d}"),
        ("是否闰月", "是" if ri.get("is_leap_month") else "否"),
        ("出生地", ri.get("birth_place") or "未填"),
        ("省 / 市 / 区", f"{ri.get('province', '')} / {ri.get('city', '')} / {ri.get('district', '')}"),
        ("经度", f"{ri.get('longitude', 120.0)}°"),
        ("真太阳时修正", "开" if ri.get("use_true_solar") else "关"),
        ("经度 + 均时差偏移", f"{ri.get('offset_minutes', 0)} 分钟"),
        ("出生时区", ri.get("timezone", "UTC+8（北京 / 新加坡）")),
        ("子时流派", ri.get("zi_time_mode", "")),
        ("性别", ri.get("gender", "")),
        ("姓名", rep_name),
    ]

    bazi_lines = full["bazi"]
    ziwei_lines = full["ziwei"]
    shengxiao_lines = full["shengxiao"]
    name_lines = full["name"]
    zhouyi_lines = full["zhouyi"]
    schools_lines = full["schools"]
    daily_fortune_lines = full["daily_fortune"]
    classics_lines = full["classics"]
    citation_lines = full["citations"]
    citation_blocks = full["citation_blocks"]

    ai_data = {
        "八字": st.session_state.get("bazi_ai_messages") or [],
        "紫微": st.session_state.get("ziwei_ai_messages") or [],
        "姓名": st.session_state.get("name_ai_messages") or [],
        "古书合参": st.session_state.get("classics_ai_messages") or [],
    }
    modules = full["modules"]
    generated_at = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    generated_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    snapshot = {
        "inputs": inputs,
        "rules": {
            "八字": bazi_lines,
            "紫微": ziwei_lines,
            "生肖": shengxiao_lines,
            "姓名": name_lines,
            "周易": zhouyi_lines,
            "流派合参": schools_lines,
            "每日运势": daily_fortune_lines,
            "古书合参": classics_lines,
        },
        "citations": citation_lines,
        "ai": ai_data,
        "modules": modules,
        "generated_at": generated_at,
    }
    report_md = report_utils.build_report_markdown(snapshot, brief=report_brief)
    report_html = report_utils.build_report_html(snapshot, brief=report_brief)

    status_badges = "　·　".join(
        f"{'✅' if modules.get(m) else '⬜'} **{m}**"
        for m in ("八字", "紫微", "生肖", "姓名", "周易", "流派合参", "每日运势", "古书合参")
    )
    st.markdown(status_badges)
    with st.expander("一、输入参数", expanded=True):
        for label, value in inputs:
            st.markdown(f"- **{label}**：{value}")
    report_module_specs = [
        ("八字", "二、八字", bazi_lines),
        ("紫微", "三、紫微斗数", ziwei_lines),
        ("生肖", "四、生肖命理", shengxiao_lines),
        ("姓名", "五、姓名命理", name_lines),
        ("周易", "六、周易占卜", zhouyi_lines),
        ("流派合参", "七、八字五派合参", schools_lines),
        ("每日运势", "八、每日运势", daily_fortune_lines),
        ("古书合参", "九、古书合参", classics_lines),
    ]
    for key, title, lines in report_module_specs:
        body = "\n".join(lines) if lines else "未计算"
        with st.expander(title, expanded=(key == "八字")):
            st.markdown(body)
    with st.expander("十、元信息", expanded=False):
        st.markdown(f"- 引擎版本：{ENGINE_VERSION}")
        st.markdown(f"- 数据结构版本：{SCHEMA_VERSION}")
        st.markdown(f"- 生成时间：{generated_at}")
        _rep_ai_status = selected_model_status()
        st.markdown(
            f"- 本地 AI：{'已连接（' + _rep_ai_status['local_model'] + '）' if _rep_ai_status['ollama_connected'] else '未连接（Ollama 未运行）'}"
        )
        for m in ("八字", "紫微", "生肖", "姓名", "周易", "流派合参", "每日运势", "古书合参"):
            st.markdown(f"- {m}：{'已计算' if modules.get(m) else '未计算'}")
    if citation_blocks:
        with st.expander("📍 引用原文定位", expanded=False):
            st.caption(
                "按已计算出的日主、喜用、格局、星曜、生肖与用字，自动检索本地古籍库，"
                "展示「书名 · 章节 + 命中句上下文」，方便点开核对依据。"
            )
            grouped = {}
            for module, keyword, ranked in citation_blocks:
                grouped.setdefault(module, []).append((keyword, ranked))
            for module, module_blocks in grouped.items():
                with st.expander(f"报告·{module} 引用定位", expanded=False):
                    for block_idx, (keyword, ranked) in enumerate(module_blocks):
                        st.markdown(f"**检索词：{keyword}**")
                        for entry in ranked[:2]:
                            book = entry["book"]
                            st.markdown(f"《{book}》 · 权重 {entry['score']}")
                            for item in entry["items"][:2]:
                                st.markdown(f"- {item['title']}：{item['snippet']}")
                        if st.button(
                            "在古书合参页检索此词",
                            key=f"report_citation_jump_{module}_{block_idx}",
                            width="stretch",
                        ):
                            st.session_state["_classics_query_prefill"] = keyword
                            st.session_state["_classics_jump_hint"] = keyword
                            st.rerun()
    if st.session_state.pop("_classics_jump_hint", None):
        st.toast("已预填关键词，请点击上方「古书合参」页签并点搜索/确认。")
    st.markdown("#### 🖼 导出 PDF / 图片")
    st.caption("使用本机 Chrome/Edge 无头模式生成，离线可用；长图 PNG 适合手机阅读。")
    pdf_col, png_col = st.columns(2)
    if pdf_col.button("🖨 生成 PDF", width="stretch", type="primary"):
        try:
            with st.spinner("正在生成 PDF……"):
                pdf_bytes = report_utils.render_report_pdf(report_html)
                pdf_name = report_utils.report_filename(
                    rep_name_raw, generated_stamp, report_variant
                ).replace(".md", ".pdf")
                st.session_state["report_pdf_bytes"] = pdf_bytes
                st.session_state["report_pdf_name"] = pdf_name
        except Exception as exc:  # noqa: BLE001
            st.error(f"PDF 生成失败：{exc}")
    if png_col.button("🖼 生成长图 PNG", width="stretch"):
        try:
            with st.spinner("正在生成图片……"):
                png_bytes = report_utils.render_report_png(report_html)
                png_name = report_utils.report_filename(
                    rep_name_raw, generated_stamp, report_variant
                ).replace(".md", ".png")
                st.session_state["report_png_bytes"] = png_bytes
                st.session_state["report_png_name"] = png_name
        except Exception as exc:  # noqa: BLE001
            st.error(f"图片生成失败：{exc}")
    if st.session_state.get("report_pdf_bytes"):
        st.download_button(
            "⬇ 下载 PDF",
            data=st.session_state["report_pdf_bytes"],
            file_name=st.session_state["report_pdf_name"],
            mime="application/pdf",
            width="stretch",
        )
    if st.session_state.get("report_png_bytes"):
        st.download_button(
            "⬇ 下载长图 PNG",
            data=st.session_state["report_png_bytes"],
            file_name=st.session_state["report_png_name"],
            mime="image/png",
            width="stretch",
        )

    st.markdown("#### 🌐 导出 HTML 版")
    st.caption("生成与报告同内容的离线自包含 HTML，双击即可在浏览器查看，也可另存为 PDF。")
    html_dl_col, html_exp_col = st.columns([1, 1])
    html_name = report_utils.report_html_filename(rep_name_raw, generated_stamp, report_variant)
    html_dl_col.download_button(
        "⬇ 下载 HTML",
        data=report_html,
        file_name=html_name,
        mime="text/html",
        width="stretch",
    )
    if html_exp_col.button("📥 导出 HTML 到 exports/", width="stretch"):
        try:
            html_path = report_utils.export_report_html(
                report_html, name=rep_name_raw, generated_at=generated_stamp, variant=report_variant
            )
            st.success(f"已导出：{html_path}")
        except Exception as exc:  # noqa: BLE001
            st.error(f"导出失败：{exc}")

    st.markdown("#### 🗂 保存到命例档案")
    st.caption("把当前完整报告（输入参数 + 六模块规则明细 + 古籍引用 + AI 对话）存为一条可检索命例，便于日后回看与对比。")
    save_col, _ = st.columns([1, 2])
    if save_col.button("💾 保存报告为命例", width="stretch", type="secondary", key="report_save_profile"):
        try:
            report_payload = {
                "schema_version": SCHEMA_VERSION,
                "engine_version": ENGINE_VERSION,
                "module": "综合报告",
                "姓名": rep_name_raw,
                "inputs": {label: value for label, value in inputs},
                "rules": snapshot["rules"],
                "citations": citation_lines,
                "modules": modules,
                "generated_at": generated_at,
                "report_markdown": report_md,
            }
            report_hid = db.save_history(
                "综合报告",
                report_payload,
                name=rep_name_raw or None,
                category="综合报告",
                note=f"{generated_at} · {report_variant}",
                tags=["综合报告", report_variant],
            )
            st.success(f"已保存为命例 #{report_hid}，可在「📁 命例档案」页检索、归档或导出。")
        except Exception as exc:  # noqa: BLE001
            st.error(f"保存失败：{exc}")

    with st.expander("📄 高级：Markdown 导出", expanded=False):
        st.caption("下面是即将导出/下载的原始 Markdown 文本，可先核对内容。")
        st.html(report_utils.copy_button_html(report_md), unsafe_allow_javascript=True)
        st.code(report_md, language="markdown")
        exp_col, dl_col = st.columns([1, 1])
        if exp_col.button("📥 导出到 exports/", width="stretch"):
            try:
                path = report_utils.export_report_markdown(
                    report_md, name=rep_name_raw, generated_at=generated_stamp, variant=report_variant
                )
                st.success(f"已导出：{path}")
            except Exception as exc:  # noqa: BLE001
                st.error(f"导出失败：{exc}")
        dl_col.download_button(
            "⬇ 下载 Markdown",
            data=report_md,
            file_name=report_utils.report_filename(rep_name_raw, generated_stamp, report_variant),
            mime="text/markdown",
            width="stretch",
        )


st.markdown(
    """
    <div style="text-align:center;color:#5f5748;font-size:12px;margin-top:24px;letter-spacing:1px;">
        本工具仅供传统文化研究与娱乐参考，不构成任何决策建议。
    </div>
    """,
    unsafe_allow_html=True,
)
