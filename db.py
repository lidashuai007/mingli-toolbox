#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地 SQLite 数据库：知识库 + 查询历史。

完全离线，使用 Python 标准库 sqlite3，无额外依赖。
首次调用 init_db() 时会从 data_kb.py 自动建表并填充数据。
"""

import datetime
import json
import os
import sqlite3

import data_kb
import t2s_map
import zeji_classics


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "mingli.db")

# 简繁书名规范映射（用于合并展示，避免拆分统计）
BOOK_CANONICAL = {
    "穷通宝鉴": "窮通寶鑑",
    "李虚中命书": "李虛中命書",
    "渊海子平": "淵海子平",
    "三命通会": "三命通會",
    "紫微斗数全书": "紫微斗數全書",
    "说文解字": "說文解字",
    "太上感应篇": "太上感應篇",
    "协纪辨方书": "協紀辨方書",
    "星历考原": "星曆考原",
}


def canonical_book(name):
    return BOOK_CANONICAL.get(name, name)


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def _seed(conn):
    """从 data_kb 填充知识库表。"""
    cur = conn.cursor()

    for name, meaning in data_kb.SHISHEN.items():
        cur.execute("INSERT OR REPLACE INTO kb_shishen(name, meaning) VALUES(?, ?)", (name, meaning))

    for name, meaning in data_kb.WUXING.items():
        cur.execute("INSERT OR REPLACE INTO kb_wuxing(name, meaning) VALUES(?, ?)", (name, meaning))

    for name, d in data_kb.TIANGAN.items():
        cur.execute(
            "INSERT OR REPLACE INTO kb_tiangan(name, yinyang, wx, image, body, direction, nature) "
            "VALUES(?, ?, ?, ?, ?, ?, ?)",
            (name, d["阴阳"], d["五行"], d["意象"], d["身体"], d["方位"], d["性情"]),
        )

    for name, d in data_kb.DIZHI.items():
        cur.execute(
            "INSERT OR REPLACE INTO kb_dizhi(name, wx, animal, hour, month, hide, nature) "
            "VALUES(?, ?, ?, ?, ?, ?, ?)",
            (name, d["五行"], d["生肖"], d["时辰"], d["月令"], json.dumps(d["藏干"], ensure_ascii=False), d["性情"]),
        )

    for gz, nayin in data_kb.NAYIN.items():
        cur.execute("INSERT OR REPLACE INTO kb_nayin(ganzhi, nayin) VALUES(?, ?)", (gz, nayin))

    for animal, (zhi, wx, desc) in data_kb.SHENGXIAO.items():
        cur.execute(
            "INSERT OR REPLACE INTO kb_shengxiao(animal, zhi, wx, desc) VALUES(?, ?, ?, ?)",
            (animal, zhi, wx, desc),
        )

    for animal, d in data_kb.SHENGXIAO_FULL.items():
        for aspect, content in d.items():
            cur.execute(
                "INSERT OR REPLACE INTO kb_shengxiao_full(animal, aspect, content) VALUES(?, ?, ?)",
                (animal, aspect, content),
            )

    for name, meaning in data_kb.ZIWEI_STAR.items():
        cur.execute("INSERT OR REPLACE INTO kb_ziwei_star(name, meaning) VALUES(?, ?)", (name, meaning))

    for name, meaning in data_kb.SIHUA.items():
        cur.execute("INSERT OR REPLACE INTO kb_sihua(name, meaning) VALUES(?, ?)", (name, meaning))

    for name, meaning in data_kb.PALACE_MEANING.items():
        cur.execute("INSERT OR REPLACE INTO kb_palace(name, meaning) VALUES(?, ?)", (name, meaning))

    for name, meaning in data_kb.GUA64.items():
        cur.execute("INSERT OR REPLACE INTO kb_gua64(name, meaning) VALUES(?, ?)", (name, meaning))

    conn.commit()


def init_db():
    conn = get_conn()
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS kb_shishen (
            name TEXT PRIMARY KEY, meaning TEXT
        );
        CREATE TABLE IF NOT EXISTS kb_wuxing (
            name TEXT PRIMARY KEY, meaning TEXT
        );
        CREATE TABLE IF NOT EXISTS kb_tiangan (
            name TEXT PRIMARY KEY, yinyang TEXT, wx TEXT, image TEXT,
            body TEXT, direction TEXT, nature TEXT
        );
        CREATE TABLE IF NOT EXISTS kb_dizhi (
            name TEXT PRIMARY KEY, wx TEXT, animal TEXT, hour TEXT,
            month TEXT, hide TEXT, nature TEXT
        );
        CREATE TABLE IF NOT EXISTS kb_nayin (
            ganzhi TEXT PRIMARY KEY, nayin TEXT
        );
        CREATE TABLE IF NOT EXISTS kb_shengxiao (
            animal TEXT PRIMARY KEY, zhi TEXT, wx TEXT, desc TEXT
        );
        CREATE TABLE IF NOT EXISTS kb_shengxiao_full (
            animal TEXT, aspect TEXT, content TEXT,
            PRIMARY KEY (animal, aspect)
        );
        CREATE TABLE IF NOT EXISTS kb_ziwei_star (
            name TEXT PRIMARY KEY, meaning TEXT
        );
        CREATE TABLE IF NOT EXISTS kb_sihua (
            name TEXT PRIMARY KEY, meaning TEXT
        );
        CREATE TABLE IF NOT EXISTS kb_palace (
            name TEXT PRIMARY KEY, meaning TEXT
        );
        CREATE TABLE IF NOT EXISTS kb_gua64 (
            name TEXT PRIMARY KEY, meaning TEXT
        );
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT,
            module TEXT,
            payload TEXT
        );
        CREATE TABLE IF NOT EXISTS ai_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            module TEXT,
            fingerprint TEXT,
            messages TEXT,
            created_at TEXT,
            UNIQUE(module, fingerprint)
        );
        CREATE TABLE IF NOT EXISTS classics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book TEXT,
            title TEXT,
            content TEXT,
            UNIQUE(book, title)
        );
        CREATE TABLE IF NOT EXISTS school_weights (
            school TEXT PRIMARY KEY,
            hits INTEGER DEFAULT 0,
            total INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS cases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT,
            name TEXT,
            form TEXT,
            period_type TEXT,
            ganzhi TEXT,
            outcome TEXT
        );
        """
    )
    conn.commit()
    _seed(conn)
    _migrate(conn)
    conn.close()


def _migrate(conn):
    """一次性数据迁移：合并简繁重复书名、扩展 history 字段。"""
    cur = conn.cursor()

    # 合并《穷通宝鉴》到《窮通寶鑑》
    rows = cur.execute("SELECT id, title, content FROM classics WHERE book = ?", ("穷通宝鉴",)).fetchall()
    for _id, title, content in rows:
        existing = cur.execute(
            "SELECT id FROM classics WHERE book = ? AND title = ?", ("窮通寶鑑", title)
        ).fetchone()
        if existing:
            cur.execute("DELETE FROM classics WHERE id = ?", (_id,))
        else:
            cur.execute("UPDATE classics SET book = ? WHERE id = ?", ("窮通寶鑑", _id))

    # 为 history 增加命例档案字段（列存在则跳过，失败则显式报错）
    _add_column(conn, "history", "name", "TEXT")
    _add_column(conn, "history", "category", "TEXT")
    _add_column(conn, "history", "note", "TEXT")
    _add_column(conn, "history", "archived", "INTEGER DEFAULT 0")
    _add_column(conn, "history", "tags", "TEXT")

    # 为 classics 增加流派列并回填
    _add_column(conn, "classics", "school", "TEXT")
    for book, school in data_kb.BOOK_SCHOOL.items():
        cur.execute("UPDATE classics SET school = ? WHERE book = ? AND (school IS NULL OR school = '')", (school, book))

    # 为 classics 增加来源溯源字段（旧数据保留为空，界面显示「未记录来源」）
    _add_column(conn, "classics", "source_label", "TEXT")
    _add_column(conn, "classics", "source_url", "TEXT")
    _add_column(conn, "classics", "source_version", "TEXT")
    _add_column(conn, "classics", "fetched_at", "TEXT")
    for book, source_label in data_kb.BOOK_SOURCE_LABEL.items():
        cur.execute(
            "UPDATE classics SET source_label = ? WHERE book = ? AND (source_label IS NULL OR source_label = '')",
            (source_label, book),
        )

    # 择日类古籍条目（彭祖百忌、建除十二神、黄黑道十二神），幂等写入。
    zeji_classics.seed(conn)

    conn.commit()


def _add_column(conn, table, column, decl):
    """表内新增列（幂等）：列已存在则跳过，其它失败显式抛出。"""
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    if any(row["name"] == column for row in rows):
        return
    try:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
    except sqlite3.OperationalError as exc:
        if "duplicate column name" in str(exc).lower():
            return
        raise


def fetch_all(table):
    conn = get_conn()
    rows = conn.execute(f"SELECT * FROM {table}").fetchall()
    conn.close()
    return rows


def fetch_one(table, key, value):
    conn = get_conn()
    row = conn.execute(f"SELECT * FROM {table} WHERE {key} = ?", (value,)).fetchone()
    conn.close()
    return row


def _normalize_tags(tags):
    """把标签输入归一化为去重后的字符串列表。"""
    result = []
    for tag in tags or []:
        tag = str(tag).strip()
        if tag and tag not in result:
            result.append(tag)
    return result


def _encode_tags(tags):
    return json.dumps(_normalize_tags(tags), ensure_ascii=False)


def _parse_tags(raw):
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except Exception:
        data = []
    if isinstance(data, list):
        return [str(t).strip() for t in data if str(t).strip()]
    return []


def save_history(module, payload, name=None, category=None, note=None, tags=None):
    if name is None:
        name = payload.get("姓名") or payload.get("name") or ""
    conn = get_conn()
    conn.execute(
        "INSERT INTO history(created_at, module, payload, name, category, note, tags) VALUES(?, ?, ?, ?, ?, ?, ?)",
        (
            datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            module,
            json.dumps(payload, ensure_ascii=False),
            name or "",
            category or "",
            note or "",
            _encode_tags(tags),
        ),
    )
    conn.commit()
    last_id = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    conn.close()
    return last_id


def list_history(limit=20):
    conn = get_conn()
    rows = conn.execute("SELECT * FROM history ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return rows


def get_history(history_id):
    conn = get_conn()
    row = conn.execute("SELECT * FROM history WHERE id = ?", (history_id,)).fetchone()
    conn.close()
    return row


def update_history(history_id, name=None, category=None, note=None, tags=None):
    conn = get_conn()
    fields, values = [], []
    for col, val in (("name", name), ("category", category), ("note", note)):
        if val is not None:
            fields.append(f"{col} = ?")
            values.append(val)
    if tags is not None:
        fields.append("tags = ?")
        values.append(_encode_tags(tags))
    if fields:
        values.append(history_id)
        conn.execute(f"UPDATE history SET {', '.join(fields)} WHERE id = ?", values)
        conn.commit()
    conn.close()


def delete_history(history_id):
    conn = get_conn()
    conn.execute("DELETE FROM history WHERE id = ?", (history_id,))
    conn.commit()
    conn.close()


def save_ai_messages(module, fingerprint, messages):
    """按「模块 + 命盘指纹」保存最近一次 AI 对话，便于刷新/重启后继续。"""
    payload = json.dumps(messages or [], ensure_ascii=False)
    created_at = datetime.datetime.now().isoformat(timespec="seconds")
    conn = get_conn()
    conn.execute(
        """
        INSERT INTO ai_messages(module, fingerprint, messages, created_at)
        VALUES(?, ?, ?, ?)
        ON CONFLICT(module, fingerprint)
        DO UPDATE SET messages = excluded.messages, created_at = excluded.created_at
        """,
        (module, fingerprint, payload, created_at),
    )
    conn.commit()
    conn.close()


def load_ai_messages(module, fingerprint):
    """读取指定模块与命盘指纹下的最近一次 AI 对话；不存在或损坏时返回空列表。"""
    conn = get_conn()
    row = conn.execute(
        "SELECT messages FROM ai_messages WHERE module = ? AND fingerprint = ?",
        (module, fingerprint),
    ).fetchone()
    conn.close()
    if not row:
        return []
    try:
        messages = json.loads(row["messages"])
        return messages if isinstance(messages, list) else []
    except Exception:
        return []


def clear_ai_messages(module, fingerprint):
    conn = get_conn()
    conn.execute(
        "DELETE FROM ai_messages WHERE module = ? AND fingerprint = ?",
        (module, fingerprint),
    )
    conn.commit()
    conn.close()


def search_history(term, limit=50):
    like = f"%{term}%"
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM history WHERE name LIKE ? OR category LIKE ? OR note LIKE ? OR payload LIKE ? "
        "ORDER BY id DESC LIMIT ?",
        (like, like, like, like, limit),
    ).fetchall()
    conn.close()
    return rows


def list_history_modules():
    """返回历史记录中出现过的模块名（去重、按名称排序）。"""
    conn = get_conn()
    rows = conn.execute(
        "SELECT DISTINCT module FROM history WHERE module IS NOT NULL AND module != '' ORDER BY module"
    ).fetchall()
    conn.close()
    return [r["module"] for r in rows]


def list_history_tags():
    """返回所有已使用的标签（去重、按名称排序）。"""
    conn = get_conn()
    rows = conn.execute(
        "SELECT DISTINCT tags FROM history WHERE tags IS NOT NULL AND tags != ''"
    ).fetchall()
    conn.close()
    tags = set()
    for row in rows:
        for tag in _parse_tags(row["tags"]):
            tags.add(tag)
    return sorted(tags)


def filter_history(term=None, module=None, category=None, limit=200,
                   date_from=None, date_to=None, order="newest", archived=None, tags=None):
    """按关键词、模块、分类、保存日期、归档状态与排序方式筛选历史记录。"""
    clauses = []
    values = []
    if term:
        like = f"%{term}%"
        clauses.append("(name LIKE ? OR category LIKE ? OR note LIKE ? OR payload LIKE ?)")
        values.extend([like, like, like, like])
    if module:
        clauses.append("module = ?")
        values.append(module)
    if category:
        category_like = f"%{category}%"
        clauses.append("category LIKE ?")
        values.append(category_like)
    if tags:
        tag_clauses = []
        for tag in _normalize_tags(tags):
            tag_clauses.append("tags LIKE ?")
            values.append(f'%"{tag}"%')
        clauses.append("(" + " OR ".join(tag_clauses) + ")")
    if date_from:
        clauses.append("substr(created_at, 1, 10) >= ?")
        values.append(date_from)
    if date_to:
        clauses.append("substr(created_at, 1, 10) <= ?")
        values.append(date_to)
    if archived is not None:
        clauses.append("archived = ?")
        values.append(1 if archived else 0)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    order_sql = "ORDER BY id ASC" if order == "oldest" else "ORDER BY id DESC"
    sql = f"SELECT * FROM history{where} {order_sql} LIMIT ?"
    values.append(limit)
    conn = get_conn()
    rows = conn.execute(sql, values).fetchall()
    conn.close()
    return rows


def set_history_archived(history_id, archived=True):
    """把历史记录标记为已归档或取消归档。"""
    conn = get_conn()
    conn.execute(
        "UPDATE history SET archived = ? WHERE id = ?",
        (1 if archived else 0, history_id),
    )
    conn.commit()
    conn.close()


def count(table):
    conn = get_conn()
    row = conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()
    conn.close()
    return row["n"]


def stats():
    return {
        "十神": count("kb_shishen"),
        "五行": count("kb_wuxing"),
        "天干": count("kb_tiangan"),
        "地支": count("kb_dizhi"),
        "纳音": count("kb_nayin"),
        "生肖": count("kb_shengxiao_full"),
        "紫微星曜": count("kb_ziwei_star"),
        "六十四卦": count("kb_gua64"),
        "历史记录": count("history"),
        "古书条目": count("classics"),
    }


def insert_classic(book, title, content, source_label=None, source_url=None,
                   source_version=None, fetched_at=None):
    """插入/更新古籍条目；来源信息缺省时保留已有值，避免重建脚本覆盖溯源字段。"""
    conn = get_conn()
    fetched_at = fetched_at or datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        """
        INSERT INTO classics(book, title, content, source_label, source_url, source_version, fetched_at)
        VALUES(?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(book, title) DO UPDATE SET
            content = excluded.content,
            source_label = COALESCE(excluded.source_label, classics.source_label),
            source_url = COALESCE(excluded.source_url, classics.source_url),
            source_version = COALESCE(excluded.source_version, classics.source_version),
            fetched_at = COALESCE(excluded.fetched_at, classics.fetched_at)
        """,
        (book, title, content, source_label, source_url, source_version, fetched_at),
    )
    conn.commit()
    conn.close()


def _expand_terms(term):
    """归一化检索词并展开同义词，返回简体检索词列表。"""
    norm = t2s_map.normalize(term or "")
    terms = {norm}
    for synonym in data_kb.CLASSIC_SYNONYMS.get(norm, []):
        synonym_norm = t2s_map.normalize(synonym)
        if synonym_norm:
            terms.add(synonym_norm)
    return [t for t in terms if t]


def expand_classic_terms(term):
    """公开版：返回归一化并展开同义词后的检索词列表（供界面提示）。"""
    return _expand_terms(term)


def _context_snippet(text, idx, term_len, context_chars):
    start = max(0, idx - context_chars)
    end = min(len(text), idx + term_len + context_chars)
    pre = "…" if start > 0 else ""
    post = "…" if end < len(text) else ""
    return pre + text[start:end].replace("\n", " ") + post


def search_classics(term, context_chars=40):
    """在古籍库中检索关键词。

    书名、检索词、正文三侧先做繁→简归一，再用检索词及其同义词匹配；
    返回「规范书名 + 章节/条目名 + 命中句前后各 N 字」。
    """
    terms = _expand_terms(term)
    conn = get_conn()
    rows = conn.execute(
        "SELECT book, title, content, school, source_label, source_url, source_version, fetched_at "
        "FROM classics ORDER BY book, title"
    ).fetchall()
    conn.close()

    results = []
    for row in rows:
        raw_title = row["title"] or ""
        raw_content = row["content"] or ""
        raw_book = row["book"] or ""
        norm_book = t2s_map.normalize(raw_book)
        norm_title = t2s_map.normalize(raw_title)
        norm_content = t2s_map.normalize(raw_content)
        matched = False
        for t in terms:
            content_hits = 0
            search_from = 0
            while content_hits < 3:
                idx = norm_content.find(t, search_from)
                if idx < 0:
                    break
                raw_term = raw_content[idx:idx + len(t)] or t
                snippet = _context_snippet(raw_content, idx, len(t), context_chars)
                snippet = snippet.replace(raw_term, f"**{raw_term}**", 1)
                results.append({
                    "book": canonical_book(raw_book),
                    "title": raw_title,
                    "snippet": snippet,
                    "term": raw_term,
                    "school": row["school"] or "",
                    "source_label": row["source_label"] or "",
                    "source_url": row["source_url"] or "",
                    "source_version": row["source_version"] or "",
                    "fetched_at": row["fetched_at"] or "",
                })
                matched = True
                content_hits += 1
                search_from = idx + max(1, len(t))
            if matched:
                break
            idx = norm_title.find(t)
            if idx >= 0:
                raw_term = raw_title[idx:idx + len(t)] or t
                snippet = raw_title.replace(raw_term, f"**{raw_term}**", 1)
                results.append({
                    "book": canonical_book(raw_book),
                    "title": raw_title,
                    "snippet": snippet,
                    "term": raw_term,
                    "school": row["school"] or "",
                    "source_label": row["source_label"] or "",
                    "source_url": row["source_url"] or "",
                    "source_version": row["source_version"] or "",
                    "fetched_at": row["fetched_at"] or "",
                })
                matched = True
                break
        if not matched:
            for t in terms:
                if t in norm_book:
                    raw_term = t
                    snippet = raw_book.replace(raw_term, f"**{raw_term}**", 1)
                    results.append({
                        "book": canonical_book(raw_book),
                        "title": raw_book,
                        "snippet": snippet,
                        "term": raw_term,
                        "school": row["school"] or "",
                        "source_label": row["source_label"] or "",
                        "source_url": row["source_url"] or "",
                        "source_version": row["source_version"] or "",
                        "fetched_at": row["fetched_at"] or "",
                    })
                    break
    return results


def rank_classic_hits(hits):
    """按典籍内命中句数与章节覆盖度排序，返回可展示的排名列表。"""
    by_book = {}
    seen = set()
    for row in hits or []:
        book = row.get("book") or "未名典籍"
        key = (book, row.get("title"), row.get("snippet"))
        if key in seen:
            continue
        seen.add(key)
        by_book.setdefault(book, []).append(row)
    ranked = []
    for book, items in by_book.items():
        distinct_titles = len({i.get("title") for i in items})
        hit_count = len(items)
        first = items[0]
        ranked.append(
            {
                "book": book,
                "items": items,
                "hit_count": hit_count,
                "title_count": distinct_titles,
                "score": round(hit_count + 0.5 * distinct_titles, 2),
                "school": first.get("school") or "",
                "source_label": first.get("source_label") or "",
                "source_url": first.get("source_url") or "",
                "source_version": first.get("source_version") or "",
                "fetched_at": first.get("fetched_at") or "",
            }
        )
    ranked.sort(key=lambda r: (-r["score"], r["book"]))
    return ranked


def list_classic_books():
    conn = get_conn()
    rows = conn.execute("SELECT DISTINCT book FROM classics ORDER BY book").fetchall()
    conn.close()
    books = []
    seen = set()
    for r in rows:
        canonical = canonical_book(r["book"])
        if canonical not in seen:
            seen.add(canonical)
            books.append(canonical)
    return books


def list_classic_schools():
    """返回古书库中已标注的流派列表（去重、按名称排序）。"""
    conn = get_conn()
    rows = conn.execute(
        "SELECT DISTINCT school FROM classics WHERE school IS NOT NULL AND school != '' ORDER BY school"
    ).fetchall()
    conn.close()
    return [row["school"] for row in rows]


def _school_weight_row(school):
    return {"school": school, "hits": 0, "total": 0, "weight": 1.0}


def get_school_weight(school):
    conn = get_conn()
    row = conn.execute("SELECT hits, total FROM school_weights WHERE school = ?", (school,)).fetchone()
    conn.close()
    if not row:
        return _school_weight_row(school)
    hits, total = row["hits"], row["total"]
    weight = (hits / total) if total else 1.0
    return {"school": school, "hits": hits, "total": total, "weight": round(weight, 4)}


def list_school_weights():
    conn = get_conn()
    rows = conn.execute("SELECT school, hits, total FROM school_weights").fetchall()
    conn.close()
    data = {r["school"]: r for r in rows}
    result = []
    for school in data_kb.SCHOOL_META:
        r = data.get(school)
        if r:
            weight = (r["hits"] / r["total"]) if r["total"] else 1.0
            result.append({"school": school, "hits": r["hits"], "total": r["total"], "weight": round(weight, 4)})
        else:
            result.append(_school_weight_row(school))
    return result


def update_school_weight(school, hit):
    conn = get_conn()
    row = conn.execute("SELECT hits, total FROM school_weights WHERE school = ?", (school,)).fetchone()
    if row:
        hits = row["hits"] + (1 if hit else 0)
        total = row["total"] + 1
        conn.execute("UPDATE school_weights SET hits = ?, total = ? WHERE school = ?", (hits, total, school))
    else:
        conn.execute(
            "INSERT INTO school_weights(school, hits, total) VALUES(?, ?, ?)",
            (school, 1 if hit else 0, 1),
        )
    conn.commit()
    conn.close()
    return get_school_weight(school)


def add_case(name, form, period_type, ganzhi, outcome):
    conn = get_conn()
    conn.execute(
        "INSERT INTO cases(created_at, name, form, period_type, ganzhi, outcome) VALUES(?, ?, ?, ?, ?, ?)",
        (
            datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            name or "",
            json.dumps(form, ensure_ascii=False),
            period_type,
            ganzhi,
            outcome,
        ),
    )
    conn.commit()
    last_id = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    conn.close()
    return last_id


def list_cases(limit=100):
    conn = get_conn()
    rows = conn.execute("SELECT * FROM cases ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return rows


def delete_case(case_id):
    conn = get_conn()
    conn.execute("DELETE FROM cases WHERE id = ?", (case_id,))
    conn.commit()
    conn.close()
