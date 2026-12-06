#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把《神峰通考》按纯文本章节标题拆条入库。

该书的标题没有 `==` 等号围栏，采用保守规则：标题是 2-16 字的短行，
且不含句读、数字、空格、制表符；同时排除「地支造化图」到「天干五阳通变」
之间的图表碎片区，以及少数已知非标题短行。
"""

import re

import db


BOOK = "神峰通考"
SCHOOL = "子平用神"
NOISE_TITLES = {
    "甲丙戊庚壬",
    "乙丁己辛癸",
    "六二分",
    "日三分",
    "十日二",
    "图",
    "分辛十",
    "丁十三长日分",
    "分乙十",
    "癸十三",
    "十三九",
    "八日日",
    "日一分",
    "日一二",
}


def heading_candidates(lines):
    candidates = []
    for idx, line in enumerate(lines):
        s = line.strip()
        if not s or "\t" in s:
            continue
        if not 2 <= len(s) <= 16:
            continue
        if re.search(r"[。，！？：；、〈〉《》“”\u3000]", s):
            continue
        if re.search(r"\d", s):
            continue
        if " " in s:
            continue
        if s in NOISE_TITLES:
            continue
        candidates.append((idx, s))
    return candidates


def main():
    db.init_db()
    conn = db.get_conn()
    rows = conn.execute(
        "SELECT id, content FROM classics WHERE book = ?", (BOOK,)
    ).fetchall()
    conn.commit()
    conn.close()

    text = "".join(row["content"] or "" for row in rows)
    lines = text.splitlines()
    candidates = heading_candidates(lines)

    diagram_start = next(
        (idx for idx, title in candidates if title == "地支造化图"), None
    )
    diagram_end = next(
        (idx for idx, title in candidates if title == "天干五阳通变"), None
    )
    heading_indexes = set()
    for idx, title in candidates:
        if diagram_start is not None and diagram_end is not None:
            if diagram_start < idx < diagram_end:
                continue
        heading_indexes.add(idx)

    sections = []
    current_title = "卷首"
    current_lines = []
    for idx, line in enumerate(lines):
        if idx in heading_indexes:
            sections.append((current_title, "\n".join(current_lines).strip()))
            current_title = line.strip()
            current_lines = []
        else:
            current_lines.append(line)
    sections.append((current_title, "\n".join(current_lines).strip()))
    sections = [(t, c) for t, c in sections if c]

    if not sections:
        print(f"{BOOK}：未拆出章节，跳过。")
        return

    conn = db.get_conn()
    for row in rows:
        conn.execute("DELETE FROM classics WHERE id = ?", (row["id"],))
    conn.commit()
    conn.close()

    for title, content in sections:
        db.insert_classic(BOOK, title, content)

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
    print(f"《{BOOK}》拆分为 {len(sections)} 节，库中现有 {total} 条。")


if __name__ == "__main__":
    main()
