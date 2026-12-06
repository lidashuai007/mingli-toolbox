#!/usr/bin/env python3
# -*- coding: utf-8 -*-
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
TARGETS = [
    ("三命通會", "卷六", "三命通會/卷六"),
    ("三命通會", "卷七", "三命通會/卷七"),
    ("三命通會", "卷八", "三命通會/卷八"),
    ("三命通會", "卷九", "三命通會/卷九"),
    ("李虛中命書", "四庫全書本", "李虛中命書 (四庫全書本)"),
    ("紫微斗數全書", "卷一", "紫微斗數全書/卷一"),
    ("紫微斗數全書", "卷二", "紫微斗數全書/卷二"),
    ("紫微斗數全書", "卷三", "紫微斗數全書/卷三"),
    ("紫微斗數全書", "全覽", "紫微斗數全書/全覽"),
]


def api(params, retries=6):
    url = API + "?" + urllib.parse.urlencode(params)
    for i in range(retries):
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "MingLiToolbox/1.0", "Api-User-Agent": "MingLiToolbox/1.0"},
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                print(f"  限流，等待 {6*(i+1)}s", flush=True)
                time.sleep(6 * (i + 1))
                continue
            raise
        except Exception as exc:
            print(f"  网络错误 {exc}，等待 {4*(i+1)}s", flush=True)
            time.sleep(4 * (i + 1))
    return None


def fetch_extract(title):
    data = api({"action": "query", "format": "json", "titles": title, "prop": "extracts", "explaintext": "1"})
    if not data:
        return ""
    for page in data.get("query", {}).get("pages", {}).values():
        return page.get("extract", "") or ""
    return ""


db.init_db()
for book, title, page in TARGETS:
    print(f"抓取 {book} / {title} …", flush=True)
    content = fetch_extract(page)
    if not content.strip():
        print("  -> 空内容，跳过", flush=True)
    else:
        db.insert_classic(book, title, content)
        print(f"  -> 入库 {len(content)} 字", flush=True)
    time.sleep(3)

print("剩余抓取完成", flush=True)
