#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 classics/淵海子平.txt 按章节拆条入库，替换原先的单条全文。

章节标题形如 `== 标题 ==`，首段无标题内容归入「基础」。
"""

import os
import re

import db


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(BASE_DIR, "classics", "淵海子平.txt")
BOOK = "淵海子平"


def parse_sections(path):
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()

    sections = []
    current_title = "基础"
    current_lines = []

    for line in lines:
        stripped = line.strip()
        is_header = (
            stripped.startswith("==")
            and not stripped.startswith("===")
            and stripped.endswith("==")
            and not stripped.endswith("===")
        )
        sub_header = (
            stripped.startswith("===")
            and stripped.endswith("===")
            and len(stripped) >= 6
        )
        if is_header:
            if current_lines:
                sections.append((current_title, "\n".join(current_lines).strip()))
            current_title = stripped[2:-2].strip()
            current_lines = []
        elif sub_header:
            current_lines.append(stripped[3:-3].strip())
        else:
            current_lines.append(line)

    if current_lines:
        sections.append((current_title, "\n".join(current_lines).strip()))

    return [(t, c) for t, c in sections if c]


def main():
    db.init_db()
    conn = db.get_conn()
    old_ids = [
        row["id"]
        for row in conn.execute(
            "SELECT id FROM classics WHERE book = ?", (BOOK,)
        ).fetchall()
    ]
    for row_id in old_ids:
        conn.execute("DELETE FROM classics WHERE id = ?", (row_id,))
    conn.commit()
    conn.close()

    sections = parse_sections(SRC)
    for title, content in sections:
        db.insert_classic(BOOK, title, content)

    conn = db.get_conn()
    conn.execute(
        "UPDATE classics SET school = ? WHERE book = ? AND (school IS NULL OR school = '')",
        ("子平用神", BOOK),
    )
    conn.commit()
    total = conn.execute(
        "SELECT COUNT(*) AS n FROM classics WHERE book = ?", (BOOK,)
    ).fetchone()["n"]
    conn.close()

    print(f"《{BOOK}》拆分为 {len(sections)} 节，库中现有 {total} 条。")


if __name__ == "__main__":
    main()
