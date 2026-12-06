#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把库里整本存储的古籍按标题层级拆成章节条目。

标题形如 `= 一级 =`、`== 二级 ==`、`=== 三级 ===`，用同一数量的等号
围住。拆条后沿用原书的 school 流派标记，保留原文内容不增删。
"""

import re

import db


HEADING_RE = re.compile(r"^(=+)\s*(.+?)\s*(\1)\s*$")


def split_hierarchical(text):
    """按 1-3 级等号标题拆分，返回 [(title, content), ...]。"""
    sections = []
    stack = []
    pending_lines = []

    def emit(stack, lines):
        content = "\n".join(lines).strip()
        if not content:
            return
        if stack:
            title = "·".join(t for _, t in stack)
        else:
            title = "卷首"
        sections.append((title, content))

    for line in text.splitlines():
        match = HEADING_RE.match(line.strip())
        if match:
            emit(stack, pending_lines)
            pending_lines = []
            level = len(match.group(1))
            title = match.group(2).strip()
            stack = [(l, t) for l, t in stack if l < level]
            stack.append((level, title))
        else:
            pending_lines.append(line)

    emit(stack, pending_lines)

    used = {}
    result = []
    for title, content in sections:
        if title in used:
            used[title] += 1
            title = f"{title}（{used[title]}）"
        else:
            used[title] = 1
        result.append((title, content))
    return result


def main():
    db.init_db()
    for book, school in [
        ("滴天髓闡微", "旺衰"),
        ("窮通寶鑑", "调候"),
    ]:
        conn = db.get_conn()
        rows = conn.execute(
            "SELECT id, content FROM classics WHERE book = ?", (book,)
        ).fetchall()
        conn.commit()
        conn.close()

        sections = []
        for row in rows:
            sections.extend(split_hierarchical(row["content"] or ""))

        if not sections:
            print(f"{book}：未拆出章节，跳过。")
            continue

        conn = db.get_conn()
        for row in rows:
            conn.execute("DELETE FROM classics WHERE id = ?", (row["id"],))
        conn.commit()
        conn.close()

        for title, content in sections:
            db.insert_classic(book, title, content)

        conn = db.get_conn()
        conn.execute(
            "UPDATE classics SET school = ? WHERE book = ? AND (school IS NULL OR school = '')",
            (school, book),
        )
        conn.commit()
        total = conn.execute(
            "SELECT COUNT(*) AS n FROM classics WHERE book = ?", (book,)
        ).fetchone()["n"]
        conn.close()
        print(f"《{book}》拆分为 {len(sections)} 节，库中现有 {total} 条。")


if __name__ == "__main__":
    main()
