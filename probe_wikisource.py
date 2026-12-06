#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import urllib.parse
import urllib.request

API = "https://zh.wikisource.org/w/api.php"
TITLES = [
    "周易",
    "道德經",
    "淵海子平",
    "三命通會",
    "滴天髓",
    "紫微斗數全書",
    "黃帝內經素問",
    "太上感應篇",
    "子平真詮",
    "窮通寶鑑",
    "神峰通考",
    "命理探原",
]


def api(params):
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "MingLiToolbox/1.0 (offline classics)"})
    with urllib.request.urlopen(req, timeout=40) as resp:
        return json.load(resp)


def prefix(term, limit=10):
    d = api({
        "action": "query",
        "format": "json",
        "list": "prefixsearch",
        "pssearch": term,
        "pslimit": str(limit),
    })
    return [x.get("title") for x in d.get("query", {}).get("prefixsearch", [])]


for t in TITLES:
    try:
        d = api({
            "action": "query",
            "format": "json",
            "titles": t,
            "prop": "extracts",
            "explaintext": "1",
        })
        pages = d.get("query", {}).get("pages", {})
        for pid, page in pages.items():
            title = page.get("title", "")
            text = page.get("extract", "") or ""
            print(f"== {title} == len={len(text)}")
            print(text[:80].replace("\n", " "))
    except Exception as exc:
        print(f"== {t} == ERROR {exc}")

print("### 三命通會 子页")
print(prefix("三命通會/", 30))
print("### 紫微斗數全書 子页")
print(prefix("紫微斗數全書/", 30))
print("### 子平真詮 子页")
print(prefix("子平真詮/", 20))


for t in TITLES:
    try:
        d = api({
            "action": "query",
            "format": "json",
            "titles": t,
            "prop": "extracts",
            "explaintext": "1",
        })
        pages = d.get("query", {}).get("pages", {})
        for pid, page in pages.items():
            title = page.get("title", "")
            text = page.get("extract", "") or ""
            print(f"== {title} == len={len(text)}")
            print(text[:120].replace("\n", " "))
    except Exception as exc:
        print(f"== {t} == ERROR {exc}")
