# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from classics_export import (
    classify_classic_hits,
    mark_highlight,
    citation_text,
    citation_block,
    ranked_citations_text,
    ranked_school_summary,
    ranked_hits_to_csv,
    ranked_hits_to_markdown,
    ranked_hits_to_detailed_markdown,
    ranked_hits_to_cited_markdown,
)


class TestClassicsExport(unittest.TestCase):
    def setUp(self):
        self.ranked = [
            {
                "book": "淵海子平",
                "hit_count": 2,
                "title_count": 1,
                "items": [
                    {"book": "淵海子平", "title": "論傷官", "snippet": "**傷官**見官為禍", "term": "傷官"},
                    {"book": "淵海子平", "title": "論傷官", "snippet": "又見**傷官**", "term": "傷官"},
                ],
            }
        ]

    def test_csv_flattens_items(self):
        csv_text = ranked_hits_to_csv(self.ranked)
        self.assertIn("book,title,snippet,term", csv_text)
        self.assertIn("淵海子平", csv_text)
        self.assertIn("**傷官**", csv_text)

    def test_markdown_preserves_highlight(self):
        md = ranked_hits_to_markdown(self.ranked, query="伤官")
        self.assertIn("# 古书合参检索结果", md)
        self.assertIn("关键词：伤官", md)
        self.assertIn("**傷官**", md)
        self.assertIn("命中 2 条", md)

    def test_detailed_markdown_has_toc_and_anchors(self):
        md = ranked_hits_to_detailed_markdown(self.ranked, query="伤官")
        self.assertIn("# 古书合参检索结果（详细版）", md)
        self.assertIn("## 目录", md)
        self.assertIn("[《淵海子平》](#book-0-", md)
        self.assertIn('<a id="book-0-', md)
        self.assertIn("### 論傷官（2 条）", md)
        self.assertIn("**傷官**", md)

    def test_detailed_markdown_is_stable(self):
        first = ranked_hits_to_detailed_markdown(self.ranked, query="伤官")
        second = ranked_hits_to_detailed_markdown(self.ranked, query="伤官")
        self.assertEqual(first, second)

    def test_mark_highlight_wraps_term(self):
        result = mark_highlight("**傷官**見官為禍")
        self.assertIn("<mark>傷官</mark>", result)
        self.assertNotIn("**", result)

    def test_mark_highlight_escapes_html(self):
        result = mark_highlight("<b>**傷官**</b>")
        self.assertIn("&lt;b&gt;", result)
        self.assertIn("<mark>傷官</mark>", result)

    def test_citation_text_strips_highlight(self):
        item = {"book": "淵海子平", "title": "論傷官", "snippet": "**傷官**見官為禍"}
        self.assertEqual(
            citation_text(item),
            "《淵海子平》·論傷官：傷官見官為禍",
        )

    def test_citation_block_joins_items(self):
        book = "淵海子平"
        title = "論傷官"
        items = [
            {"book": book, "title": title, "snippet": "**傷官**見官為禍"},
            {"book": book, "title": title, "snippet": "又見**傷官**"},
        ]
        text = citation_block(book, title, items)
        self.assertIn("《淵海子平》·論傷官：傷官見官為禍", text)
        self.assertIn("《淵海子平》·論傷官：又見傷官", text)
        self.assertEqual(text.count("\n"), 1)

    def test_ranked_citations_text(self):
        text = ranked_citations_text(self.ranked)
        self.assertIn("《淵海子平》·論傷官：傷官見官為禍", text)
        self.assertIn("《淵海子平》·論傷官：又見傷官", text)
        self.assertNotIn("**", text)

    def test_ranked_school_summary_groups_by_school(self):
        ranked = [
            {"book": "淵海子平", "hit_count": 3, "title_count": 2, "school": "子平用神", "items": []},
            {"book": "子平真詮", "hit_count": 1, "title_count": 1, "school": "子平用神", "items": []},
            {"book": "滴天髓", "hit_count": 2, "title_count": 1, "school": "旺衰病药", "items": []},
        ]
        summary = ranked_school_summary(ranked)
        self.assertEqual(len(summary), 2)
        self.assertEqual(summary[0]["school"], "子平用神")
        self.assertEqual(summary[0]["hit_count"], 4)
        self.assertEqual(summary[0]["books"], ["淵海子平", "子平真詮"])
        self.assertEqual(summary[1]["school"], "旺衰病药")

    def test_export_marks_include_school_summary(self):
        ranked = [
            {
                "book": "淵海子平",
                "hit_count": 1,
                "title_count": 1,
                "school": "子平用神",
                "items": [{"book": "淵海子平", "title": "論傷官", "snippet": "傷官見官"}],
            },
            {
                "book": "滴天髓",
                "hit_count": 1,
                "title_count": 1,
                "school": "旺衰病药",
                "items": [{"book": "滴天髓", "title": "通神論", "snippet": "何知其人壽"}],
            },
        ]
        detailed = ranked_hits_to_detailed_markdown(ranked, query="伤官")
        cited = ranked_hits_to_cited_markdown(ranked, query="伤官")
        self.assertIn("## 按流派聚合", detailed)
        self.assertIn("子平用神", detailed)
        self.assertIn("旺衰病药", detailed)
        self.assertIn("## 按流派聚合", cited)

    def test_cited_markdown_has_citations(self):
        md = ranked_hits_to_cited_markdown(self.ranked, query="伤官")
        self.assertIn("# 古书合参检索结果（引用版）", md)
        self.assertIn("[1] 《淵海子平》·論傷官", md)
        self.assertIn("## 引用出处", md)
        self.assertIn("[1] 《淵海子平》·論傷官 ——", md)

    def test_cited_markdown_citation_index_matches(self):
        md = ranked_hits_to_cited_markdown(self.ranked, query="伤官")
        self.assertEqual(md.count("[1]"), 2)
        self.assertEqual(md.count("[2]"), 2)

    def test_classify_single_book(self):
        result = classify_classic_hits(self.ranked)
        self.assertEqual(result["status"], "单书命中")
        self.assertEqual(result["confidence"], "低")
        self.assertEqual(result["books"], ["淵海子平"])

    def test_classify_multi_book_mutual_support(self):
        ranked = [
            {"book": "淵海子平", "hit_count": 3, "title_count": 2, "items": []},
            {"book": "子平真詮", "hit_count": 1, "title_count": 1, "items": []},
        ]
        result = classify_classic_hits(ranked)
        self.assertEqual(result["status"], "多书互证")
        self.assertEqual(result["confidence"], "高")

    def test_classify_multi_book_tie(self):
        ranked = [
            {"book": "淵海子平", "hit_count": 2, "title_count": 1, "items": []},
            {"book": "子平真詮", "hit_count": 2, "title_count": 1, "items": []},
        ]
        result = classify_classic_hits(ranked)
        self.assertEqual(result["status"], "并列呈现")
        self.assertEqual(result["confidence"], "中")


if __name__ == "__main__":
    unittest.main()
