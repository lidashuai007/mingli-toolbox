#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抓取《子平真詮》原文（沈孝瞻，清，公有领域）并按节入库。

来源为 deeporacle 的简体原文页；只提取「原文」与「本站導讀」之间的正文，
不收录该站自行撰写的导语与评注。
"""

import html
import re
import time
import urllib.request

import db


BASE = "https://www.deeporacle.ai"
INDEX = BASE + "/zh-TW/dianji/ziping-zhenquan"
BOOK = "子平真詮"
SCHOOL = "子平用神"
USER_AGENT = "Mozilla/5.0 (compatible; mingli-toolbox; local research)"
TITLE_FIXES = {
    "論食神取運食": "論食神取運",
}


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", "replace")


def strip_tags(raw):
    raw = re.sub(r"<script.*?</script>", " ", raw, flags=re.S | re.I)
    raw = re.sub(r"<style.*?</style>", " ", raw, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", "\n", raw)
    text = html.unescape(text)
    return [line.strip() for line in text.splitlines() if line.strip()]


def parse_index(raw):
    start = raw.find("目錄")
    if start == -1:
        start = raw.find("目录")
    if start == -1:
        raise RuntimeError("目录未找到")
    seg = raw[start : start + 60000]
    pattern = re.compile(
        r'href="(/zh-TW/dianji/ziping-zhenquan/\d+-[^"]+)"[^>]*>(.*?)</a>',
        flags=re.S,
    )
    items = []
    seen = set()
    for href, inner in pattern.findall(seg):
        if href in seen:
            continue
        seen.add(href)
        items.append(BASE + href)
    return items


def extract_title(raw):
    match = re.search(r"<title>(.*?)</title>", raw, flags=re.S)
    if not match:
        return ""
    title = html.unescape(match.group(1))
    title = re.split(r"[｜|]", title, maxsplit=1)[0].strip()
    return TITLE_FIXES.get(title, title)


def extract_original(lines):
    try:
        start = next(i for i, line in enumerate(lines) if line == "原文")
    except StopIteration:
        return ""
    parts = []
    for line in lines[start + 1 :]:
        if line == "本站導讀" or line == "本站导读":
            break
        if line.startswith("本書現存可校對") or line.startswith("本书现存可校对"):
            continue
        parts.append(line)
    return "\n".join(parts).strip()


def main():
    db.init_db()
    index_html = fetch(INDEX)
    items = parse_index(index_html)
    if not items:
        raise RuntimeError("未解析到章节链接")

    conn = db.get_conn()
    conn.execute("DELETE FROM classics WHERE book = ?", (BOOK,))
    conn.commit()
    conn.close()

    inserted = 0
    for idx, url in enumerate(items, 1):
        raw = fetch(url)
        title = extract_title(raw)
        if not title:
            print(f"跳过无标题：{url}")
            continue
        lines = strip_tags(raw)
        content = extract_original(lines)
        if not content:
            print(f"跳过空节：{title}")
            continue
        db.insert_classic(BOOK, title, content)
        inserted += 1
        print(f"[{idx}/{len(items)}] {title}（{len(content)} 字）")
        time.sleep(0.25)

    conn = db.get_conn()
    conn.execute(
        "UPDATE classics SET school = ? WHERE book = ? AND (school IS NULL OR school = '')",
        (SCHOOL, BOOK),
    )
    conn.commit()
    total = conn.execute(
        "SELECT COUNT(*) AS n FROM classics WHERE book = ?", (BOOK,)
    ).fetchone()["n"]
    conn.close()
    print(f"《{BOOK}》入库 {inserted} 节，库中现有 {total} 条。")


if __name__ == "__main__":
    main()
