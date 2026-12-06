# -*- coding: utf-8 -*-
"""抓取《滴天髓》各篇并写入古书库，用篇首短句作为章节标题。"""

import os
import re
import sys
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

import db
from expand_classics_v3 import api, fetch_extract


def prefix_titles(term, limit=80):
    data = api({
        "action": "query",
        "format": "json",
        "list": "prefixsearch",
        "pssearch": term,
        "pslimit": str(limit),
    })
    if not data:
        return []
    return [item.get("title") for item in data.get("query", {}).get("prefixsearch", [])]


def short_title(content):
    for line in content.splitlines():
        line = line.strip()
        if not line:
            continue
        line = re.sub(r"[\s。；，、：！？　]+", "", line)
        if line:
            return line[:14]
    return "未命名篇"


def main():
    db.init_db()
    pages = [p for p in prefix_titles("滴天髓/") if re.search(r"/\d{2}$", p)]
    pages = sorted(pages)
    print("发现", len(pages), "篇")

    fetched = []
    for page in pages:
        content = fetch_extract(page)
        if not content.strip():
            print("[跳过]", page, "空内容")
            continue
        num = re.search(r"/(\d{2})$", page).group(1)
        title = f"第{int(num)}篇·{short_title(content)}"
        fetched.append((page, title, content))
        print(f"[待入库] 滴天髓 / {title}：{len(content)} 字")
        time.sleep(0.8)

    if not fetched:
        print("未抓取到任何内容，保留原条目。")
        return

    conn = db.get_conn()
    conn.execute("DELETE FROM classics WHERE book = ? AND title LIKE ?", ("滴天髓", "滴天髓/%"))
    conn.commit()
    conn.close()

    for page, title, content in fetched:
        db.insert_classic("滴天髓", title, content)
        print(f"[入库] 滴天髓 / {title}")
    print("完成。")


if __name__ == "__main__":
    main()
