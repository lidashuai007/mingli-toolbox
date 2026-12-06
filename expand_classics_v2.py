# -*- coding: utf-8 -*-
"""扩充古书库：按卷抓取 Wikisource 公有领域命理典籍并写入 classics 表。"""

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

TARGETS = [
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
    ("神峰通考", "神峰通考", "神峰通考"),
    ("李虛中命書", "四庫全書本", "李虛中命書 (四庫全書本)"),
    ("淵海子平", "淵海子平", "淵海子平"),
    ("滴天髓", "滴天髓", "滴天髓"),
    ("太上感應篇", "太上感應篇", "太上感應篇"),
]


def api(params, retries=5):
    url = API + "?" + urllib.parse.urlencode(params)
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "MingLiToolbox/2.0 (offline classics reference)"},
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                time.sleep(6 * (attempt + 1))
                continue
            return None
        except Exception:
            time.sleep(3 * (attempt + 1))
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


def main():
    db.init_db()
    saved = []
    for book, title, page in TARGETS:
        content = fetch_extract(page)
        if not content.strip():
            print(f"[跳过] {book} / {title}：空内容")
            continue
        db.insert_classic(book, title, content)
        print(f"[入库] {book} / {title}：{len(content)} 字")
        saved.append((book, title))
        time.sleep(1)
    print("完成。")
    print("本次新增/更新：")
    for book, title in saved:
        print(f"  - {book} / {title}")


if __name__ == "__main__":
    main()
