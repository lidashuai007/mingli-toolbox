#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扩充古书库：抓取专业命理典籍（Wikisource 公有领域）。"""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

import db

API = "https://zh.wikisource.org/w/api.php"
CLASSICS_DIR = os.path.join(BASE_DIR, "classics")
os.makedirs(CLASSICS_DIR, exist_ok=True)

# (book, title, wikisource_page)
TARGETS = [
    ("神峰通考", "神峰通考", "神峰通考"),
    ("李虛中命書", "四庫全書本", "李虛中命書 (四庫全書本)"),
    ("三命通會", "卷一", "三命通會/卷一"),
    ("三命通會", "卷二", "三命通會/卷二"),
    ("三命通會", "卷三", "三命通會/卷三"),
    ("三命通會", "卷四", "三命通會/卷四"),
    ("三命通會", "卷五", "三命通會/卷五"),
    ("三命通會", "卷六", "三命通會/卷六"),
    ("三命通會", "卷七", "三命通會/卷七"),
    ("三命通會", "卷八", "三命通會/卷八"),
    ("三命通會", "卷九", "三命通會/卷九"),
    ("紫微斗數全書", "卷一", "紫微斗數全書/卷一"),
    ("紫微斗數全書", "卷二", "紫微斗數全書/卷二"),
    ("紫微斗數全書", "卷三", "紫微斗數全書/卷三"),
    ("紫微斗數全書", "全覽", "紫微斗數全書/全覽"),
]

SEARCH_TARGETS = [
    "子平真詮",
    "穷通宝鉴",
    "星平會海",
    "李虛中命書",
    "滴天髓",
    "神峰通考",
    "說文解字",
    "康熙字典",
    "百家姓",
]


def api(params, retries=8):
    url = API + "?" + urllib.parse.urlencode(params)
    for i in range(retries):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "MingLiToolbox/1.0 (offline classics reference)",
                    "Api-User-Agent": "MingLiToolbox/1.0",
                },
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                time.sleep(6 * (i + 1))
                continue
            raise
        except Exception:
            time.sleep(4 * (i + 1))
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


def search_titles(query, limit=5):
    data = api({
        "action": "query",
        "format": "json",
        "list": "search",
        "srsearch": query,
        "srlimit": str(limit),
    })
    if not data:
        return []
    return [r.get("title", "") for r in data.get("query", {}).get("search", [])]


def main():
    db.init_db()
    for book, title, page in TARGETS:
        content = fetch_extract(page)
        if not content.strip():
            print(f"  [跳过] {book} / {title}：空内容")
            time.sleep(3)
            continue
        db.insert_classic(book, title, content)
        print(f"  [入库] {book} / {title}：{len(content)} 字")
        time.sleep(3)

    for book in SEARCH_TARGETS:
        print(f"搜索并抓取 {book} …", flush=True)
        titles = search_titles(book, limit=6)
        saved = 0
        for title in titles:
            if book not in title and title not in book:
                continue
            content = fetch_extract(title)
            if not content.strip():
                time.sleep(2)
                continue
            db.insert_classic(book, title, content)
            print(f"  [入库] {book} / {title}：{len(content)} 字", flush=True)
            saved += 1
            time.sleep(3)
            if saved >= 3:
                break
        if saved == 0:
            print(f"  [跳过] {book}：未找到可用页面", flush=True)

    print("完成。当前古书库：")
    for b in db.list_classic_books():
        print(f"  - {b}")


if __name__ == "__main__":
    main()
