# -*- coding: utf-8 -*-
"""古书合参检索结果导出（纯文本生成，不依赖 Streamlit）。"""

import csv
import hashlib
import html
import io
import re


CSV_COLUMNS = [
    "book", "title", "snippet", "term", "school",
    "source_label", "source_url", "source_version", "fetched_at",
]


def _anchor_slug(text, prefix):
    """生成稳定的 Markdown 锚点，避免书名/章节中的特殊字符影响跳转。"""
    digest = hashlib.md5(str(text).encode("utf-8")).hexdigest()[:8]
    return prefix + digest


def classify_classic_hits(ranked):
    """把 rank_classic_hits 的结果分成合参状态。

    状态只描述「馆藏覆盖与互证情况」，不声称典籍观点已经自动统一：
    - 单书命中：仅一部典籍命中，暂无其他典籍互证。
    - 并列呈现：多部典籍命中量相同，暂不强行分高下，分歧需人工/AI 阅读原文判定。
    - 多书互证：多部典籍命中且可分出最高命中典籍，重合论述可作为较高置信参考。
    """
    if not ranked:
        return {"status": "无命中", "icon": "—", "confidence": "低", "books": []}
    books = [entry.get("book") or "未名典籍" for entry in ranked]
    top_hits = ranked[0].get("hit_count", 0)
    if len(ranked) == 1:
        return {
            "status": "单书命中",
            "icon": "⚠️",
            "confidence": "低",
            "books": books,
        }
    hit_counts = [entry.get("hit_count", 0) for entry in ranked]
    if hit_counts[0] == hit_counts[1]:
        return {
            "status": "并列呈现",
            "icon": "⚖️",
            "confidence": "中",
            "books": books,
        }
    return {
        "status": "多书互证",
        "icon": "✅",
        "confidence": "高" if top_hits >= 2 else "中",
        "books": books,
    }


def ranked_hits_to_csv(ranked):
    """把 rank_classic_hits 的排名结果展平为 CSV 文本。"""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=CSV_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    for entry in ranked:
        for item in entry.get("items", []):
            writer.writerow({key: item.get(key, "") for key in CSV_COLUMNS})
    return buf.getvalue()


def ranked_hits_to_markdown(ranked, query=""):
    """把 rank_classic_hits 的排名结果转成 Markdown，保留命中词加粗。"""
    lines = ["# 古书合参检索结果", ""]
    if query:
        lines.append(f"关键词：{query}")
        lines.append("")
    for entry in ranked:
        lines.append(
            f"## 《{entry.get('book', '')}》"
            f"（命中 {entry.get('hit_count', 0)} 条 · 覆盖 {entry.get('title_count', 0)} 个章节/条目）"
        )
        lines.append("")
        for item in entry.get("items", []):
            lines.append(
                f"- 《{item.get('book', '')}》·{item.get('title', '')}：{item.get('snippet', '')}"
            )
        lines.append("")
    return "\n".join(lines)


def ranked_hits_to_detailed_markdown(ranked, query=""):
    """生成带目录、章节分组与锚点定位的合参 Markdown。"""
    lines = ["# 古书合参检索结果（详细版）", ""]
    if query:
        lines.append(f"关键词：{query}")
        lines.append("")
    lines.extend(_school_summary_lines(ranked))
    lines.append("## 目录")
    lines.append("")
    for index, entry in enumerate(ranked):
        book = entry.get("book", "")
        anchor = _anchor_slug(book, f"book-{index}-")
        lines.append(
            f"- [《{book}》](#{anchor})（命中 {entry.get('hit_count', 0)} 条 · "
            f"覆盖 {entry.get('title_count', 0)} 个章节/条目）"
        )
    lines.append("")
    for index, entry in enumerate(ranked):
        book = entry.get("book", "")
        anchor = _anchor_slug(book, f"book-{index}-")
        lines.append(f"## 《{book}》")
        lines.append("")
        lines.append(f'<a id="{anchor}"></a>')
        lines.append("")
        lines.append(
            f"命中 {entry.get('hit_count', 0)} 条 · 覆盖 {entry.get('title_count', 0)} 个章节/条目"
        )
        school = entry.get("school") or "未标注流派"
        lines.append(f"流派：{school}")
        source_label = entry.get("source_label") or "未记录来源"
        source_url = entry.get("source_url") or ""
        source_version = entry.get("source_version") or ""
        fetched_at = entry.get("fetched_at") or "未记录入库时间"
        source_parts = [source_label]
        if source_version:
            source_parts.append(f"版本 {source_version}")
        if source_url:
            source_parts.append(source_url)
        source_parts.append(f"入库 {fetched_at}")
        lines.append("来源：" + " · ".join(source_parts))
        lines.append("")
        title_groups = {}
        for item in entry.get("items", []):
            title_groups.setdefault(item.get("title", ""), []).append(item)
        for title, items in title_groups.items():
            chapter_anchor = _anchor_slug(title, f"{anchor}-chapter-")
            lines.append(f"### {title}（{len(items)} 条）")
            lines.append("")
            lines.append(f'<a id="{chapter_anchor}"></a>')
            lines.append("")
            for item in items:
                lines.append(
                    f"- 《{item.get('book', book)}》·{title}：{item.get('snippet', '')}"
                )
            lines.append("")
    return "\n".join(lines)


def mark_highlight(snippet):
    """把检索结果里的 **命中词** 转成 <mark> 高亮（页面显示用，需 unsafe_allow_html）。"""
    escaped = html.escape(snippet or "")
    return re.sub(r"\*\*(.+?)\*\*", r"<mark>\1</mark>", escaped)


def citation_text(item):
    """把单条命中整理成「《书名》·章节：原文」的引用文本（去除高亮标记）。"""
    book = item.get("book", "")
    title = item.get("title", "")
    snippet = (item.get("snippet") or "").replace("**", "")
    return f"《{book}》·{title}：{snippet}"


def citation_block(book, title, items):
    """把同一章节的多条命中整理成多行引用文本，方便一键复制。"""
    return "\n".join(citation_text(item) for item in items)


def ranked_citations_text(ranked):
    """把全部命中整理成多行「《书名》·章节：原文」引用文本。"""
    parts = []
    for entry in ranked:
        groups = {}
        for item in entry.get("items", []):
            groups.setdefault(item.get("title", ""), []).append(item)
        for title, items in groups.items():
            parts.append(citation_block(entry.get("book", ""), title, items))
    return "\n".join(parts)


def ranked_school_summary(ranked):
    """按命理流派聚合命中，返回 [{school, books, hit_count, title_count}]（按命中量降序）。"""
    groups = {}
    for entry in ranked or []:
        school = (entry.get("school") or "").strip() or "未标注流派"
        group = groups.setdefault(
            school,
            {"school": school, "books": [], "hit_count": 0, "title_count": 0},
        )
        group["books"].append(entry.get("book") or "未名典籍")
        group["hit_count"] += entry.get("hit_count", 0)
        group["title_count"] += entry.get("title_count", 0)
    summary = list(groups.values())
    for group in summary:
        group["books"] = list(dict.fromkeys(group["books"]))
    summary.sort(key=lambda g: (-g["hit_count"], g["school"]))
    return summary


def _school_summary_lines(ranked):
    """把流派聚合转成 Markdown 段落；只有单一流派或空结果时返回空列表。"""
    summary = ranked_school_summary(ranked)
    if len(summary) <= 1:
        return []
    lines = ["## 按流派聚合", ""]
    for group in summary:
        lines.append(
            f"- {group['school']}：《{'》《'.join(group['books'])}》"
            f" 命中 {group['hit_count']} 条 / {group['title_count']} 章"
        )
    lines.append("")
    lines.append("> 多流派均有收录仅说明覆盖范围，不构成观点互证。")
    lines.append("")
    return lines


def ranked_hits_to_cited_markdown(ranked, query=""):
    """生成带编号引用角标 + 文末引用出处清单的合参 Markdown。"""
    lines = ["# 古书合参检索结果（引用版）", ""]
    if query:
        lines.append(f"关键词：{query}")
        lines.append("")
    lines.extend(_school_summary_lines(ranked))

    flat = []
    for entry in ranked:
        for item in entry.get("items", []):
            flat.append((entry, item))

    lines.append("## 目录")
    lines.append("")
    for index, entry in enumerate(ranked):
        book = entry.get("book", "")
        anchor = _anchor_slug(book, f"book-{index}-")
        lines.append(
            f"- [《{book}》](#{anchor})（命中 {entry.get('hit_count', 0)} 条 · "
            f"覆盖 {entry.get('title_count', 0)} 个章节/条目）"
        )
    lines.append("")

    ref_index = 1
    for index, entry in enumerate(ranked):
        book = entry.get("book", "")
        anchor = _anchor_slug(book, f"book-{index}-")
        lines.append(f"## 《{book}》")
        lines.append("")
        lines.append(f'<a id="{anchor}"></a>')
        lines.append("")
        lines.append(
            f"命中 {entry.get('hit_count', 0)} 条 · 覆盖 {entry.get('title_count', 0)} 个章节/条目"
        )
        school = entry.get("school") or "未标注流派"
        lines.append(f"流派：{school}")
        lines.append("")
        title_groups = {}
        for item in entry.get("items", []):
            title_groups.setdefault(item.get("title", ""), []).append(item)
        for title, items in title_groups.items():
            lines.append(f"### {title}（{len(items)} 条）")
            lines.append("")
            for item in items:
                lines.append(
                    f"- [{ref_index}] 《{item.get('book', book)}》·{title}：{item.get('snippet', '')}"
                )
                ref_index += 1
            lines.append("")

    lines.append("## 引用出处")
    lines.append("")
    ref_index = 1
    for entry in ranked:
        book = entry.get("book", "")
        source_label = entry.get("source_label") or "未记录来源"
        source_url = entry.get("source_url") or ""
        source_version = entry.get("source_version") or ""
        fetched_at = entry.get("fetched_at") or "未记录入库时间"
        title_groups = {}
        for item in entry.get("items", []):
            title_groups.setdefault(item.get("title", ""), []).append(item)
        for title, items in title_groups.items():
            for _item in items:
                source_parts = [source_label]
                if source_version:
                    source_parts.append(f"版本 {source_version}")
                if source_url:
                    source_parts.append(source_url)
                source_parts.append(f"入库 {fetched_at}")
                lines.append(f"[{ref_index}] 《{book}》·{title} —— " + " · ".join(source_parts))
                ref_index += 1
    return "\n".join(lines)
