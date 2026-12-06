# -*- coding: utf-8 -*-
"""抓取《李虛中命書》四庫全書本并写入古书库。"""

import json
import os
import re
import sys
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

import db


API = "https://zh.wikisource.org/w/api.php"
TITLES = [
    "李虛中命書 (四庫全書本)/卷上",
    "李虛中命書 (四庫全書本)/卷中",
    "李虛中命書 (四庫全書本)/卷下",
]


def fetch_wikitext(titles):
    url = API + "?" + urllib.parse.urlencode({
        "action": "query",
        "format": "json",
        "titles": "|".join(titles),
        "prop": "revisions",
        "rvprop": "content",
        "rvslots": "main",
    })
    req = urllib.request.Request(url, headers={"User-Agent": "MingLiToolbox/2.0"})
    data = json.load(urllib.request.urlopen(req, timeout=60))
    result = {}
    for page in data.get("query", {}).get("pages", {}).values():
        revisions = page.get("revisions") or []
        if revisions:
            result[page.get("title")] = revisions[0]["slots"]["main"].get("*", "")
    return result


def clean_wikitext(text):
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"\{\{[^{}]*?\}\}", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("{{", "").replace("}}", "")
    text = text.replace("SK notes|", "").replace("SK anchor|", "").replace("SK notes", "")
    text = re.sub(r"　", "", text)
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("請根據四庫全書掃描版校對"):
            continue
        lines.append(line)
    return "\n".join(lines)


def main():
    db.init_db()
    wikitext = fetch_wikitext(TITLES)
    for title in TITLES:
        raw = wikitext.get(title, "")
        if not raw:
            print(f"[跳过] {title}：空内容")
            continue
        clean = clean_wikitext(raw)
        section = title.split("/")[-1]
        db.insert_classic("李虛中命書", section, clean)
        print(f"[入库] 李虛中命書 / {section}：{len(clean)} 字")


if __name__ == "__main__":
    main()
