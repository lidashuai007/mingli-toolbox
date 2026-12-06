# -*- coding: utf-8 -*-
"""本地偏好持久化：最近使用出生地等轻量数据。"""

import json
import os


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RECENT_PLACES_PATH = os.path.join(BASE_DIR, "recent_places.json")


def load_recent_places():
    """读取最近使用出生地列表；文件缺失或损坏时返回空列表。"""
    if not os.path.exists(RECENT_PLACES_PATH):
        return []
    try:
        with open(RECENT_PLACES_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return []
    if not isinstance(data, list):
        return []
    places = []
    for item in data:
        if isinstance(item, list) and len(item) >= 3:
            places.append(tuple(item[:3]))
    return places[-10:]


def save_recent_places(places):
    """把最近使用出生地列表写入本地文件；写入失败静默忽略。"""
    try:
        with open(RECENT_PLACES_PATH, "w", encoding="utf-8") as fh:
            json.dump([list(p) for p in places[-10:]], fh, ensure_ascii=False, indent=2)
    except Exception:
        pass
