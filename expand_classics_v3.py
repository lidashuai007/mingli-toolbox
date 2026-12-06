# -*- coding: utf-8 -*-
"""扩充古书库（第三批）：滴天髓闡微、珞琭子、玉照定真經、五行大義。

纯本地运行不依赖本脚本；本脚本仅用于开发期从 Wikisource 抓取公有领域原文，
抓取失败或网络不可用时不影响主程序。带 429 退避重试与模板清洗。
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

import db


API = "https://zh.wikisource.org/w/api.php"
USER_AGENT = "MingLiToolbox/2.0 (offline classics reference)"

# (书名, 条目名, 页面标题, 是否使用 wikitext 抓取)
TARGETS = [
    ("滴天髓闡微", "全書", "滴天髓闡微", False),
    ("珞琭子三命消息賦注", "全書", "珞琭子三命消息賦注", False),
    ("玉照定真經", "四庫全書本", "玉照定真經 (四庫全書本)", True),
    ("五行大義", "卷一", "五行大義/1", True),
    ("五行大義", "卷二", "五行大義/2", True),
    ("五行大義", "卷三", "五行大義/3", True),
    ("五行大義", "卷四", "五行大義/4", True),
    ("五行大義", "卷五", "五行大義/5", True),
]


def api(params, retries=6):
    url = API + "?" + urllib.parse.urlencode(params)
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                time.sleep(8 * (attempt + 1))
                continue
            return None
        except Exception:
            time.sleep(4 * (attempt + 1))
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


def fetch_wikitext(title):
    data = api({
        "action": "query",
        "format": "json",
        "titles": title,
        "prop": "revisions",
        "rvprop": "content",
        "rvslots": "main",
    })
    if not data:
        return ""
    for page in data.get("query", {}).get("pages", {}).values():
        revisions = page.get("revisions") or []
        if revisions:
            return revisions[0]["slots"]["main"].get("*", "") or ""
    return ""


def clean_wikitext(text):
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"<onlyinclude>|</onlyinclude>", "", text)
    # 先展开 SK notes / SKchar / YL 等包裹，保留其中的注文内容
    for _ in range(4):
        text = re.sub(r"\{\{\s*SK notes\s*\|([^{}]*)\}\}", r"\1", text)
        text = re.sub(r"\{\{\s*SKchar\s*\|([^{}]*)\}\}", r"\1", text)
        text = re.sub(r"\{\{\s*YL\s*\|([^{}]*)\}\}", r"\1", text)
    text = re.sub(r"\{\{[^{}]*?\}\}", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("{{", "").replace("}}", "")
    for marker in ("SK notes|", "SK anchor|", "SK notes", "SKQS header", "Header"):
        text = text.replace(marker, "")
    text = re.sub(r"\u3000", "", text)
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("請根據四庫全書掃描版校對"):
            continue
        if re.match(r"^\s*={2,}.*={2,}\s*$", line):
            line = line.strip("=").strip()
        lines.append(line)
    return "\n".join(lines)


def main():
    db.init_db()
    saved = []
    for book, title, page, use_wikitext in TARGETS:
        raw = fetch_wikitext(page) if use_wikitext else fetch_extract(page)
        if use_wikitext:
            content = clean_wikitext(raw)
        else:
            content = raw.strip()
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
