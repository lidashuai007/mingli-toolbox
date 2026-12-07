# -*- coding: utf-8 -*-
import json
import os
import sys
import unittest
import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db
import t2s_map


class TestDatabase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init_db()

    def test_knowledge_base_counts(self):
        s = db.stats()
        self.assertEqual(s["十神"], 10)
        self.assertEqual(s["五行"], 5)
        self.assertEqual(s["纳音"], 60)
        self.assertEqual(s["六十四卦"], 64)
        self.assertGreaterEqual(s["紫微星曜"], 60)

    def test_save_and_read_back(self):
        payload = {"姓名": "测试命例", "性别": "男", "四柱": ["甲子", "乙丑", "丙寅", "丁卯"]}
        hid = db.save_history("八字", payload, category="测试", note="回归用例")
        row = db.get_history(hid)
        self.assertIsNotNone(row)
        self.assertEqual(row["module"], "八字")
        self.assertEqual(row["name"], "测试命例")
        self.assertEqual(row["category"], "测试")
        self.assertEqual(json.loads(row["payload"])["四柱"][0], "甲子")
        db.delete_history(hid)
        self.assertIsNone(db.get_history(hid))

    def test_ai_messages_persistence(self):
        fp = "fp-test-123"
        messages = [
            {"role": "user", "content": "我的八字怎么样？", "time": "2026-12-07 00:00:00"},
            {"role": "assistant", "content": "白话解读……", "time": "2026-12-07 00:00:01"},
        ]
        db.save_ai_messages("bazi", fp, messages)
        try:
            self.assertEqual(db.load_ai_messages("bazi", fp), messages)
            self.assertEqual(db.load_ai_messages("ziwei", fp), [])
            db.save_ai_messages("bazi", fp, [{"role": "assistant", "content": "更新后"}])
            self.assertEqual(db.load_ai_messages("bazi", fp)[0]["content"], "更新后")
        finally:
            db.clear_ai_messages("bazi", fp)
        self.assertEqual(db.load_ai_messages("bazi", fp), [])

    def test_search_history(self):
        hid = db.save_history("八字", {"姓名": "张三"}, name="张三", category="客户")
        rows = db.search_history("张三")
        self.assertTrue(any(r["id"] == hid for r in rows))
        db.delete_history(hid)

    def test_filter_history_by_module_and_category(self):
        hid = db.save_history(
            "姓名",
            {"姓名": "李四"},
            name="李四",
            category="VIP",
            note="分类筛选测试",
        )
        try:
            module_rows = db.filter_history(module="姓名", limit=20)
            self.assertTrue(any(r["id"] == hid for r in module_rows))
            category_rows = db.filter_history(category="VIP", limit=20)
            self.assertTrue(any(r["id"] == hid for r in category_rows))
            none_rows = db.filter_history(module="八字", category="不存在", limit=20)
            self.assertFalse(any(r["id"] == hid for r in none_rows))
            self.assertIn("姓名", db.list_history_modules())
        finally:
            db.delete_history(hid)

    def test_filter_history_date_range_and_order(self):
        today = datetime.date.today().isoformat()
        h1 = db.save_history("八字", {"姓名": "日期A"}, name="日期A", category="日期筛选")
        h2 = db.save_history("八字", {"姓名": "日期B"}, name="日期B", category="日期筛选")
        try:
            rows_today = db.filter_history(
                category="日期筛选", date_from=today, date_to=today, limit=50
            )
            self.assertTrue(any(r["id"] == h1 for r in rows_today))
            self.assertTrue(any(r["id"] == h2 for r in rows_today))
            rows_old = db.filter_history(
                category="日期筛选", date_from="1900-01-01", date_to="1900-01-02", limit=50
            )
            self.assertFalse(any(r["id"] == h1 for r in rows_old))
            asc = db.filter_history(category="日期筛选", order="oldest", limit=50)
            asc_ids = [r["id"] for r in asc if r["id"] in (h1, h2)]
            self.assertEqual(asc_ids, sorted(asc_ids))
            desc = db.filter_history(category="日期筛选", order="newest", limit=50)
            desc_ids = [r["id"] for r in desc if r["id"] in (h1, h2)]
            self.assertEqual(desc_ids, sorted(desc_ids, reverse=True))
        finally:
            db.delete_history(h1)
            db.delete_history(h2)

    def test_history_archive_toggle(self):
        hid = db.save_history("八字", {"姓名": "归档测试"}, name="归档测试", category="归档")
        try:
            self.assertTrue(any(r["id"] == hid for r in db.filter_history(archived=False, limit=50)))
            self.assertFalse(any(r["id"] == hid for r in db.filter_history(archived=True, limit=50)))
            db.set_history_archived(hid, True)
            self.assertTrue(any(r["id"] == hid for r in db.filter_history(archived=True, limit=50)))
            self.assertFalse(any(r["id"] == hid for r in db.filter_history(archived=False, limit=50)))
            db.set_history_archived(hid, False)
            self.assertTrue(any(r["id"] == hid for r in db.filter_history(archived=False, limit=50)))
        finally:
            db.delete_history(hid)

    def test_history_tags_roundtrip_and_filter(self):
        hid = db.save_history(
            "八字",
            {"姓名": "标签测试"},
            name="标签测试",
            category="标签",
            note="标签筛选",
            tags=["财运", "事业"],
        )
        try:
            row = db.get_history(hid)
            self.assertEqual(db._parse_tags(row["tags"]), ["财运", "事业"])
            self.assertIn("财运", db.list_history_tags())
            self.assertTrue(any(r["id"] == hid for r in db.filter_history(tags=["事业"], limit=50)))
            self.assertFalse(any(r["id"] == hid for r in db.filter_history(tags=["健康"], limit=50)))
            db.update_history(hid, tags=["健康", "财运"])
            row = db.get_history(hid)
            self.assertEqual(db._parse_tags(row["tags"]), ["健康", "财运"])
        finally:
            db.delete_history(hid)

    def test_classics_book_merged(self):
        books = db.list_classic_books()
        self.assertIn("窮通寶鑑", books)
        self.assertNotIn("穷通宝鉴", books)

    def test_zeji_classics_seeded_and_searchable(self):
        books = db.list_classic_books()
        self.assertIn("協紀辨方書", books)
        self.assertIn("彭祖百忌", books)
        self.assertIn("星曆考原", books)

        jian = db.search_classics("建除")
        self.assertTrue(jian)
        self.assertTrue(all(h["book"] == "協紀辨方書" for h in jian))

        pengzu = db.search_classics("彭祖百忌")
        self.assertTrue(pengzu)
        self.assertTrue(any(h["book"] == "彭祖百忌" for h in pengzu))

        huangdao = db.search_classics("黄道")
        self.assertTrue(any(h["book"] == "協紀辨方書" for h in huangdao))

        xiu = db.search_classics("二十八宿")
        self.assertTrue(any(h["book"] == "星曆考原" for h in xiu))
        jiao = db.search_classics("角宿")
        self.assertTrue(any(h["book"] == "星曆考原" for h in jiao))

    def test_classics_search_normalization(self):
        # 繁→简归一
        self.assertEqual(t2s_map.normalize("傷官見財"), "伤官见财")
        # 简体词命中繁体正文 / 繁体词命中简体正文
        jian = db.search_classics("伤官")
        fan = db.search_classics("傷官")
        self.assertTrue(jian)
        self.assertTrue(fan)
        # 同义词扩展：七杀 ↔ 偏官
        self.assertTrue(any("偏官" in h["snippet"] for h in db.search_classics("七杀")))
        # 命中词加粗高亮
        self.assertTrue(any("**" in h["snippet"] for h in db.search_classics("伤官")))
        # 返回结构含规范书名、章节名与上下文
        self.assertTrue(all("book" in h and "title" in h and "snippet" in h for h in jian))
        # 返回结构含流派与来源溯源字段
        self.assertTrue(all("school" in h and "source_label" in h for h in jian))

    def test_classics_provenance_fields(self):
        book, title, content = "溯源测试", "溯源章", "这是一段用于来源溯源的专用文本。"
        db.insert_classic(
            book,
            title,
            content,
            source_label="测试来源",
            source_url="https://example.com/classic",
            source_version="v1",
            fetched_at="2026-12-06 00:00:00",
        )
        try:
            hits = db.search_classics("来源溯源")
            self.assertTrue(hits)
            self.assertEqual(hits[0]["source_label"], "测试来源")
            self.assertEqual(hits[0]["source_url"], "https://example.com/classic")
            self.assertEqual(hits[0]["source_version"], "v1")
            self.assertEqual(hits[0]["fetched_at"], "2026-12-06 00:00:00")
        finally:
            conn = db.get_conn()
            conn.execute("DELETE FROM classics WHERE book = ? AND title = ?", (book, title))
            conn.commit()
            conn.close()

    def test_yuanhai_split_into_sections(self):
        titles = {
            h["title"]
            for h in db.search_classics("伤官")
            if h["book"] == "淵海子平"
        }
        self.assertIn("伤官说", titles)
        self.assertNotIn("淵海子平", titles)

    def test_qiongtong_and_ditian_split(self):
        qiongtong_titles = {
            h["title"]
            for h in db.search_classics("三春甲木")
            if h["book"] == "窮通寶鑑"
        }
        self.assertIn("十干分论·论甲木·三春甲木", qiongtong_titles)
        ditian_titles = {
            h["title"]
            for h in db.search_classics("天道")
            if h["book"] == "滴天髓闡微"
        }
        self.assertTrue(any(t.startswith("通神论·") for t in ditian_titles))

    def test_shenfeng_split_into_sections(self):
        titles = {
            h["title"]
            for h in db.search_classics("弃命从杀")
            if h["book"] == "神峰通考"
        }
        self.assertIn("偏官格附弃命从杀格", titles)
        self.assertIn("弃命从杀格", titles)

    def test_ziping_zhenquan_sections(self):
        titles = {
            h["title"]
            for h in db.search_classics("用神")
            if h["book"] == "子平真詮"
        }
        self.assertIn("論用神", titles)

    def test_rank_classic_hits_prefers_more_coverage(self):
        hits = [
            {"book": "甲", "title": "章一", "snippet": "x1"},
            {"book": "甲", "title": "章一", "snippet": "x2"},
            {"book": "甲", "title": "章二", "snippet": "x3"},
            {"book": "乙", "title": "章一", "snippet": "y1"},
            {"book": "乙", "title": "章一", "snippet": "y2"},
        ]
        ranked = db.rank_classic_hits(hits)
        self.assertEqual(ranked[0]["book"], "甲")
        self.assertEqual(ranked[0]["hit_count"], 3)
        self.assertEqual(ranked[0]["title_count"], 2)
        self.assertGreaterEqual(ranked[0]["score"], ranked[1]["score"])

    def test_rank_classic_hits_empty(self):
        self.assertEqual(db.rank_classic_hits([]), [])

    def test_rank_classic_hits_deduplicates_identical_passages(self):
        hits = [
            {"book": "甲", "title": "章一", "snippet": "同一段原文"},
            {"book": "甲", "title": "章一", "snippet": "同一段原文"},
            {"book": "甲", "title": "章二", "snippet": "另一段原文"},
        ]
        ranked = db.rank_classic_hits(hits)
        self.assertEqual(len(ranked), 1)
        self.assertEqual(ranked[0]["hit_count"], 2)
        self.assertEqual(ranked[0]["title_count"], 2)

    def test_classic_synonym_expansion(self):
        self.assertIn("偏官", db._expand_terms("七杀"))
        self.assertIn("偏官", db.expand_classic_terms("七杀"))
        self.assertIn("正财", db._expand_terms("财星"))
        self.assertIn("阳刃", db._expand_terms("羊刃"))
        self.assertIn("日主", db._expand_terms("日元"))
        self.assertIn("咸池", db._expand_terms("桃花"))
        self.assertIn("岁运", db._expand_terms("流年"))
        self.assertEqual(db.expand_classic_terms("伤官"), db._expand_terms("伤官"))
        self.assertEqual(t2s_map.normalize("紅鸞天喜"), "红鸾天喜")
        self.assertEqual(t2s_map.normalize("大運歲運"), "大运岁运")

    def test_form_roundtrip(self):
        form = {
            "历法": "农历", "年": 1990, "月": 5, "日": 5, "时": 23, "分": 30,
            "闰月": True, "省": "广东省", "市": "（不指定，用省会）", "区": "（不指定，用市级）",
            "真太阳时": True, "经度": 113.2, "性别": "男", "子时": "早子时", "姓名": "测试",
        }
        hid = db.save_history("八字", {"姓名": "测试", "form": form}, name="测试")
        row = db.get_history(hid)
        payload = json.loads(row["payload"])
        self.assertEqual(payload["form"]["经度"], 113.2)
        self.assertTrue(payload["form"]["闰月"])
        self.assertEqual(payload["form"]["子时"], "早子时")
        db.delete_history(hid)

    def test_school_weight_update(self):
        conn = db.get_conn()
        conn.execute("DELETE FROM school_weights WHERE school = ?", ("子平用神",))
        conn.commit()
        conn.close()
        w0 = db.update_school_weight("子平用神", True)
        self.assertEqual(w0["hits"], 1)
        self.assertEqual(w0["total"], 1)
        self.assertAlmostEqual(w0["weight"], 1.0, places=3)
        w1 = db.update_school_weight("子平用神", False)
        self.assertEqual(w1["hits"], 1)
        self.assertEqual(w1["total"], 2)
        self.assertAlmostEqual(w1["weight"], 0.5, places=3)
        rows = db.list_school_weights()
        self.assertTrue(any(r["school"] == "子平用神" and r["total"] == 2 for r in rows))

    def test_case_roundtrip(self):
        cid = db.add_case("测试案例", {"历法": "公历", "年": 1990}, "大运", "甲子", "吉")
        rows = db.list_cases(10)
        self.assertTrue(any(r["id"] == cid and r["outcome"] == "吉" for r in rows))
        db.delete_case(cid)
        self.assertFalse(any(r["id"] == cid for r in db.list_cases(10)))


if __name__ == "__main__":
    unittest.main()
