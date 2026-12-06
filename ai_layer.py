#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地 AI 层：Ollama 优先、联网备用（仅在用户显式开启时回退）。

只负责模型探测、提示词构建与 LLM 调用；排盘与解读规则不在此层。
缓存 key 由「实际解析后的模型名 + prompt 版本 + 引擎版本 + 重新生成 nonce」
共同决定，保证更换出生参数、模型或提示词模板后不会命中旧缓存。
"""

import json
import hashlib
import os
import time
import urllib.error
import urllib.request

import streamlit as st

from version import ENGINE_VERSION


OLLAMA_BASE = "http://localhost:11434"
OLLAMA_TIMEOUT = int(os.environ.get("OLLAMA_TIMEOUT_SECONDS", "180"))

AI_BASE_URL = "http://127.0.0.1:3425/v1"
AI_API_KEY = os.environ.get("MAGPIE_API_KEY", "")
AI_MODEL = "group/spread-evenly"

# 提示词模板版本：修改任何 prompt 文案时递增，以避免命中旧缓存。
PROMPT_VERSION = "1"


def cache_key(prompt, model, local_model, temperature, max_tokens,
              allow_online, prompt_version, engine_version, regen_nonce):
    """生成确定性缓存键：规范化输入参数 + 模型名 + 模板/引擎版本 + 重生成序号。"""
    payload = {
        "prompt": prompt or "",
        "model": model or "",
        "local_model": local_model or "",
        "temperature": float(temperature),
        "max_tokens": int(max_tokens),
        "allow_online": bool(allow_online),
        "prompt_version": prompt_version or "",
        "engine_version": engine_version or "",
        "regen_nonce": int(regen_nonce),
    }
    normalized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _is_timeout_error(exc):
    if isinstance(exc, (TimeoutError, urllib.error.URLError)):
        reason = getattr(exc, "reason", None)
        return isinstance(reason, TimeoutError) or isinstance(exc, TimeoutError)
    return False


def _ollama_timeout_message(model=""):
    model_note = f"（模型：{model}）" if model else ""
    return (
        f"本地 Ollama 响应超时（{OLLAMA_TIMEOUT} 秒）{model_note}，"
        "请确认模型已加载，或调大环境变量 OLLAMA_TIMEOUT_SECONDS 后重试；"
        "生成过程中请勿重复点击分析按钮。"
    )


def ollama_available():
    try:
        with urllib.request.urlopen(OLLAMA_BASE + "/api/tags", timeout=2) as resp:
            return resp.status == 200
    except Exception:
        return False


def ollama_models():
    try:
        with urllib.request.urlopen(OLLAMA_BASE + "/api/tags", timeout=3) as resp:
            data = json.load(resp)
            return [m.get("name") for m in data.get("models", [])]
    except Exception:
        return []


def ollama_latency_ms():
    """返回 Ollama /api/tags 的响应延迟（毫秒）；不可用时返回 None。"""
    try:
        start = time.perf_counter()
        with urllib.request.urlopen(OLLAMA_BASE + "/api/tags", timeout=3) as resp:
            if resp.status != 200:
                return None
            resp.read()
        return int((time.perf_counter() - start) * 1000)
    except Exception:
        return None


@st.cache_data(ttl=60, show_spinner=False)
def _ollama_status():
    return ollama_available()


@st.cache_data(ttl=60, show_spinner=False)
def _ollama_models():
    return ollama_models()


@st.cache_data(ttl=60, show_spinner=False)
def _ollama_latency_ms():
    return ollama_latency_ms()


def _selected_local_model():
    """返回当前应使用的本地模型；未检测到模型时返回空字符串。"""
    models = _ollama_models()
    if not models:
        return ""
    chosen = st.session_state.get("ai_local_model", "")
    if chosen in models:
        return chosen
    return "qwen2.5:7b" if "qwen2.5:7b" in models else models[0]


def selected_model_status():
    """返回当前模型与超时信息，供界面显示生成状态。"""
    return {
        "local_model": _selected_local_model(),
        "timeout_seconds": OLLAMA_TIMEOUT,
        "ollama_connected": bool(_ollama_models()),
    }


def _ollama_stream(model, prompt, temperature, max_tokens, cancel_event=None):
    """逐段读取 Ollama 流式响应，yield 文本块。"""
    req = urllib.request.Request(
        OLLAMA_BASE + "/api/chat",
        data=json.dumps({
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": True,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=OLLAMA_TIMEOUT) as resp:
            for raw in resp:
                if cancel_event is not None and cancel_event.is_set():
                    break
                line = raw.decode("utf-8", "replace").strip()
                if not line:
                    continue
                try:
                    chunk = json.loads(line)
                except Exception:
                    continue
                piece = (chunk.get("message") or {}).get("content", "")
                if piece:
                    yield piece
                if chunk.get("done"):
                    break
    except Exception as exc:
        if _is_timeout_error(exc):
            raise RuntimeError(_ollama_timeout_message(model)) from exc
        raise


@st.cache_data(ttl=3600, show_spinner=False)
def _ai_chat_cached(key, prompt, model, local_model, temperature, max_tokens,
                    allow_online, prompt_version, engine_version, regen_nonce):
    # 优先使用本地 Ollama（安装完成且模型可用时走本地，响应更快、可离线）
    try:
        if local_model:
            req = urllib.request.Request(
                OLLAMA_BASE + "/api/chat",
                data=json.dumps({
                    "model": local_model,
                    "messages": [{"role": "user", "content": prompt}],
                    "stream": False,
                    "options": {"temperature": temperature, "num_predict": max_tokens},
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=OLLAMA_TIMEOUT) as resp:
                data = json.load(resp)
                content = (data.get("message") or {}).get("content", "").strip()
                if content:
                    return content
    except Exception as exc:
        if _is_timeout_error(exc):
            raise RuntimeError(_ollama_timeout_message(local_model)) from exc
        pass

    # 本地不可用时，仅在用户显式开启联网 AI 且配置了密钥的情况下回退
    if not allow_online:
        raise RuntimeError("本地 Ollama 未运行，且未开启联网 AI 备用")
    if not AI_API_KEY:
        raise RuntimeError("未配置 MAGPIE_API_KEY 环境变量")
    req = urllib.request.Request(
        AI_BASE_URL + "/chat/completions",
        data=json.dumps({
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + AI_API_KEY,
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=OLLAMA_TIMEOUT) as resp:
        data = json.load(resp)
        return data["choices"][0]["message"]["content"]


def ai_chat(prompt, model=AI_MODEL, temperature=0.3, max_tokens=1800,
            allow_online=False, regen_nonce=0):
    local_model = _selected_local_model()
    key = cache_key(
        prompt, model, local_model, temperature, max_tokens,
        allow_online, PROMPT_VERSION, ENGINE_VERSION, regen_nonce,
    )
    return _ai_chat_cached(
        key, prompt, model, local_model, temperature, max_tokens, allow_online,
        PROMPT_VERSION, ENGINE_VERSION, regen_nonce,
    )


def stream_chat(prompt, temperature=0.3, max_tokens=1800, allow_online=False,
                cancel_event=None):
    """AI 流式入口：本地 Ollama 优先，联网备用仅在开关开启时回退。"""
    local_model = _selected_local_model()
    if local_model:
        yielded = False
        try:
            for piece in _ollama_stream(
                local_model, prompt, temperature, max_tokens,
                cancel_event=cancel_event,
            ):
                yielded = True
                yield piece
            return
        except Exception as exc:  # noqa: BLE001
            if yielded:
                yield f"\n\n〔生成中断：{exc}〕"
                return
    if not allow_online:
        raise RuntimeError("本地 Ollama 未运行，且未开启联网 AI 备用")
    if not AI_API_KEY:
        raise RuntimeError("未配置 MAGPIE_API_KEY 环境变量")
    yield ai_chat(prompt, temperature=temperature, max_tokens=max_tokens, allow_online=True)


def bazi_reading_prompt(context, question=""):
    prompt = (
        "你是一位专业、克制、可溯源的命理解读师。请基于以下命盘信息，用通俗中文写一份白话解读，"
        "不要夸大、不要恐吓、不要下绝对断言。请按小节输出：总评、性格、事业财运、感情婚姻、健康、大运流年重点、古籍依据。"
        "每节 1-3 句，结论尽量和喜用神、格局、神煞对应。\n\n"
        "命盘信息：\n" + context
    )
    if question:
        prompt += "\n\n用户追问：" + question
    return prompt


def ai_bazi_reading(context, question="", allow_online=False, regen_nonce=0,
                    max_tokens=2200):
    prompt = bazi_reading_prompt(context, question)
    return ai_chat(prompt, temperature=0.3, max_tokens=max_tokens,
                   allow_online=allow_online, regen_nonce=regen_nonce)


def stream_bazi_reading(context, question="", allow_online=False, max_tokens=2200,
                        cancel_event=None):
    return stream_chat(bazi_reading_prompt(context, question),
                       temperature=0.3, max_tokens=max_tokens,
                       allow_online=allow_online, cancel_event=cancel_event)


def ziwei_reading_prompt(context, question=""):
    prompt = (
        "你是一位专业、克制、可溯源的紫微斗数解读师。请基于以下命盘信息，用通俗中文写一份大白话分析，"
        "分节输出：总评、性格、事业财运、感情婚姻、健康、四化重点、古籍依据。"
        "每节 1-3 句，避免恐吓和绝对断言，明确这是传统文化参考。\n\n"
        "紫微命盘信息：\n" + context
    )
    if question:
        prompt += "\n\n用户追问：" + question
    return prompt


def ai_ziwei_reading(context, question="", allow_online=False, regen_nonce=0,
                     max_tokens=1200):
    prompt = ziwei_reading_prompt(context, question)
    return ai_chat(prompt, temperature=0.3, max_tokens=max_tokens,
                   allow_online=allow_online, regen_nonce=regen_nonce)


def stream_ziwei_reading(context, question="", allow_online=False, max_tokens=1200,
                         cancel_event=None):
    return stream_chat(ziwei_reading_prompt(context, question),
                       temperature=0.3, max_tokens=max_tokens,
                       allow_online=allow_online, cancel_event=cancel_event)
