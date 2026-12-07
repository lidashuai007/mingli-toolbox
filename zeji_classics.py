# -*- coding: utf-8 -*-
"""择日类古籍条目（本地、确定性）。

彭祖百忌为通行本公版民俗文本；建除十二神、黄黑道十二神为参照《協紀辨方書》
等择日典籍所作的「今译整理」。全部写入 classics 表，供古书合参按关键词检索，
source_label 明确区分「原文/公版文本」与「今译整理」，不冒充古籍原文。
"""

import daily_fortune_kb as dfk


SCHOOL = "择日"


def build_entries():
    entries = []
    for key, item in dfk.PENGZU.items():
        entries.append(
            {
                "book": "彭祖百忌",
                "title": f"彭祖百忌·{key}",
                "content": f"{item['text']}；{item['说']}",
                "source_label": "通行本公版民俗文本",
            }
        )
    for key, item in dfk.JIAN_CHU.items():
        entries.append(
            {
                "book": "協紀辨方書",
                "title": f"建除十二神·{key}日",
                "content": f"{key}日：{item['说']} 宜：{'、'.join(item['宜']) or '无'}；忌：{'、'.join(item['忌']) or '无'}。",
                "source_label": "今译整理，参照《協紀辨方書·建除十二神》",
            }
        )
    for key, item in dfk.HUANG_HEI.items():
        entries.append(
            {
                "book": "協紀辨方書",
                "title": f"黃黑道十二神·{key}",
                "content": f"{key}：{item['道']}，{'吉神' if item['吉凶'] == '吉' else '凶神'}；{item['说']}",
                "source_label": "今译整理，参照《協紀辨方書·黃黑道》",
            }
        )
    return entries


ENTRIES = build_entries()


def seed(conn):
    """把择日古籍条目幂等写入 classics 表。"""
    for entry in ENTRIES:
        conn.execute(
            """
            INSERT INTO classics(book, title, content, school, source_label)
            VALUES(?, ?, ?, ?, ?)
            ON CONFLICT(book, title) DO UPDATE SET
                content = excluded.content,
                school = COALESCE(excluded.school, classics.school),
                source_label = COALESCE(excluded.source_label, classics.source_label)
            """,
            (
                entry["book"],
                entry["title"],
                entry["content"],
                SCHOOL,
                entry["source_label"],
            ),
        )

