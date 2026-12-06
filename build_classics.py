#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抓取/整理命理古书原文，并写入本地 classics 表。

来源：
- Wikisource（公有领域开放文本）
- ichingshifa 内置《周易》64 卦卦爻辞（本地，已剥离 AI）
"""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.join(BASE_DIR, "src"))

import db
import data_kb

API = "https://zh.wikisource.org/w/api.php"
CLASSICS_DIR = os.path.join(BASE_DIR, "classics")
os.makedirs(CLASSICS_DIR, exist_ok=True)

WIKI_BOOKS = [
    "淵海子平",
    "滴天髓",
    "太上感應篇",
]


def api(params, retries=6):
    url = API + "?" + urllib.parse.urlencode(params)
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "MingLiToolbox/1.0 (offline classics reference)"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                time.sleep(5 * (i + 1))
                continue
            raise
        except Exception:
            time.sleep(3 * (i + 1))
    return None


def fetch_extract(title):
    data = api({
        "action": "query",
        "format": "json",
        "titles": title,
        "prop": "extracts",
        "explaintext": "1",
    })
    if not data:
        return ""
    for page in data.get("query", {}).get("pages", {}).values():
        return page.get("extract", "") or ""
    return ""


def save_txt(name, content):
    safe = "".join(ch if ch not in '\\/:*?"<>|' else "_" for ch in name)
    path = os.path.join(CLASSICS_DIR, f"{safe}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path


def build_wikisource():
    print("开始抓取 Wikisource 古书……")
    for book in WIKI_BOOKS:
        content = fetch_extract(book)
        if not content:
            print(f"  [跳过] {book}：未取到内容")
            continue
        path = save_txt(book, content)
        db.insert_classic(book, book, content)
        print(f"  [入库] {book}：{len(content)} 字 -> {path}")
        time.sleep(3)


def build_yijing():
    from ichingshifa import ichingshifa

    print("整理《周易》64 卦卦爻辞……")
    ic = ichingshifa.Iching()
    total = 0
    for name, yd in ic.sixtyfourgua_description.items():
        parts = []
        for i in range(1, 7):
            if yd.get(i):
                parts.append(yd[i])
        if yd.get(7):
            parts.append("彖：" + yd[7])
        meaning = data_kb.GUA64.get(name, "")
        if meaning:
            parts.append("白话：" + meaning)
        content = "\n".join(parts)
        db.insert_classic("周易", name, content)
        total += 1
    print(f"  [入库] 周易：{total} 卦")


if __name__ == "__main__":
    db.init_db()
    build_wikisource()
    build_yijing()
    print("完成。当前古书库：")
    for b in db.list_classic_books():
        print(f"  - {b}")
