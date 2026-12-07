# -*- coding: utf-8 -*-
import os
import sys
import datetime
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from streamlit.testing.v1 import AppTest

import db
import daily_fortune


class TestStreamlitRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.at = AppTest.from_file(
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py"),
            default_timeout=240,
        )
        cls.at.run()

    def _activate(self, label):
        self.at.session_state["active_module"] = label
        self.at.run()

    def _fresh_app(self):
        return AppTest.from_file(
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py"),
            default_timeout=240,
        )

    def _fresh_report_app(self, name="李四", extra_state=None):
        at = self._fresh_app()
        at.session_state["active_module"] = "📋 综合报告"
        if name:
            at.session_state["name_input"] = name
        for key, value in (extra_state or {}).items():
            at.session_state[key] = value
        at.run()
        return at

    def test_no_exceptions(self):
        self.assertEqual(len(self.at.exception), 0)

    def test_eleven_modules(self):
        segs = self.at.segmented_control
        self.assertEqual(len(segs), 1)
        self.assertEqual(len(segs[0].options), 11)

    def test_home_dashboard_present(self):
        self._activate("🏠 首页总览")
        markdown_values = [m.value for m in self.at.markdown]
        self.assertTrue(any("首页总览" in v for v in markdown_values))
        home_btns = [b for b in self.at.button if str(b.key).startswith("home_module_")]
        self.assertEqual(len(home_btns), 10)

    def test_home_hero_has_cultural_greeting(self):
        self._activate("🏠 首页总览")
        markdown_values = [m.value for m in self.at.markdown]
        self.assertTrue(any("节气" in v for v in markdown_values))
        self.assertTrue(any("今日农历" in v for v in markdown_values))

    def test_home_daily_fortune_card(self):
        self._activate("🏠 首页总览")
        self.assertEqual(len(self.at.exception), 0)
        markdown_values = [m.value for m in self.at.markdown]
        self.assertTrue(any("今日运势" in v for v in markdown_values))
        self.assertTrue(any("日柱" in v for v in markdown_values))
        self.assertIsNotNone(self.at.get_by_key("home_daily_fortune"))

    def test_wuxing_radar_rendered(self):
        self._activate("🀄 八字排盘")
        markdown_values = [m.value for m in self.at.markdown]
        self.assertTrue(any('viewBox="0 0 320 300"' in v for v in markdown_values))

    def test_pillar_luopan_rendered(self):
        self._activate("🀄 八字排盘")
        markdown_values = [m.value for m in self.at.markdown]
        self.assertTrue(any('class="luopan"' in v for v in markdown_values))
        self.assertTrue(any('lp-center' in v for v in markdown_values))

    def test_sidebar_guide_and_faq_present(self):
        self._activate("🏠 首页总览")
        expander_labels = {e.label for e in self.at.expander}
        self.assertIn("📖 三步上手", expander_labels)
        self.assertIn("❓ 命理结果是绝对的吗？", expander_labels)
        self.assertIn("❓ 我的数据会上传吗？", expander_labels)

    def test_expected_controls_present(self):
        checkboxes = {c.label for c in self.at.checkbox}
        radios = {r.label for r in self.at.radio}
        self.assertIn("允许联网 AI 备用", checkboxes)
        self.assertIn("真太阳时修正（经度 + 均时差）", checkboxes)
        self.assertIn("子时流派（八字日柱）", radios)
        self.assertIn("界面模式", radios)

    def test_report_citation_locator_present(self):
        self._activate("🀄 八字排盘")
        self._activate("📋 综合报告")
        expander_labels = {e.label for e in self.at.expander}
        self.assertIn("📍 引用原文定位", expander_labels)
        self.assertTrue(any(label.startswith("报告·") for label in expander_labels))

    def test_report_precomputes_without_visiting_modules(self):
        self._activate("📋 综合报告")
        self.assertEqual(len(self.at.exception), 0)
        markdown_values = [m.value for m in self.at.markdown]
        self.assertTrue(any("四柱：" in v for v in markdown_values))
        expander_labels = {e.label for e in self.at.expander}
        self.assertTrue(any(label.startswith("报告·") for label in expander_labels))

    def test_report_full_sections_present(self):
        at = self._fresh_report_app()
        self.assertEqual(len(at.exception), 0)
        markdown_values = [m.value for m in at.markdown]
        joined = "\n".join(markdown_values)
        for expected in (
            "流年逐年详批",
            "三才五格",
            "流派合参",
            "周易",
            "二十八宿值日",
            "建除值神",
            "彭祖百忌",
            "流年三方四正",
        ):
            self.assertIn(expected, joined)
        expander_labels = {e.label for e in at.expander}
        self.assertIn("📍 引用原文定位", expander_labels)
        self.assertTrue(any(label.startswith("报告·") for label in expander_labels))

    def test_report_zhouyi_without_gua_has_prompt(self):
        at = self._fresh_report_app()
        self.assertEqual(len(at.exception), 0)
        markdown_values = [m.value for m in at.markdown]
        self.assertTrue(any("未起卦" in v for v in markdown_values))

    def test_report_zhouyi_with_gua_includes_result(self):
        from ichingshifa import ichingshifa

        ic = ichingshifa.Iching()
        code = "777777"
        details = ic.mget_bookgua_details(code)
        at = self._fresh_report_app(extra_state={"gua_code": code, "gua_details": details})
        self.assertEqual(len(at.exception), 0)
        markdown_values = [m.value for m in at.markdown]
        self.assertTrue(any("本卦 / 之卦" in v for v in markdown_values))
        self.assertFalse(any("未起卦" in v for v in markdown_values))

    def test_report_save_to_profile(self):
        db.init_db()
        at = self._fresh_report_app()
        self.assertEqual(len(at.exception), 0)
        save_btn = at.get_by_key("report_save_profile")
        self.assertIsNotNone(save_btn)
        save_btn.click()
        at.run()
        self.assertEqual(len(at.exception), 0)
        row = db.list_history(limit=1)[0]
        self.assertEqual(row["module"], "综合报告")
        self.assertEqual(row["category"], "综合报告")
        self.assertIn("综合报告", db.list_history_tags())
        db.delete_history(row["id"])

    def test_report_html_export_control_present(self):
        at = self._fresh_report_app()
        self.assertEqual(len(at.exception), 0)
        labels = {d.label for d in at.download_button}
        self.assertIn("⬇ 下载 HTML", labels)
        self.assertIsNotNone(at.get_by_key("report_save_profile"))

    def test_daily_fortune_page_present(self):
        self._activate("🌅 每日运势")
        self.assertEqual(len(self.at.exception), 0)
        markdown_values = [m.value for m in self.at.markdown]
        self.assertTrue(any("十二生肖" in v for v in markdown_values))
        self.assertTrue(any("今日黄历宜忌" in v for v in markdown_values))
        self.assertTrue(any("日柱" in v for v in markdown_values))
        self.assertTrue(any("古籍佐证" in v for v in markdown_values))
        self.assertTrue(any("依据" in v for v in markdown_values))
        self.assertTrue(any("二十八宿值日" in v for v in markdown_values))

    def test_daily_fortune_filter_control(self):
        self._activate("🌅 每日运势")
        self.assertEqual(len(self.at.exception), 0)
        radios = [r for r in self.at.radio if r.key == "daily_fortune_scope"]
        self.assertEqual(len(radios), 1)
        options = radios[0].options
        self.assertIn("全部生肖", options)
        self.assertTrue(any("只看本命生肖" in o for o in options))

    def test_daily_fortune_save_to_profile(self):
        db.init_db()
        at = self._fresh_app()
        at.session_state["active_module"] = "🌅 每日运势"
        at.run()
        self.assertEqual(len(at.exception), 0)
        save_btn = at.get_by_key("daily_fortune_save")
        self.assertIsNotNone(save_btn)
        save_btn.click()
        at.run()
        self.assertEqual(len(at.exception), 0)
        row = db.list_history(limit=1)[0]
        self.assertEqual(row["module"], "每日运势")
        self.assertEqual(row["category"], "每日运势")
        db.delete_history(row["id"])

    def test_profile_daily_fortune_preview(self):
        db.init_db()
        fortune = daily_fortune.daily_fortune()
        hid = db.save_history(
            "每日运势",
            {
                "schema_version": 1,
                "engine_version": "0.1.0",
                "module": "每日运势",
                "date": fortune["overview"]["date"],
                "overview": fortune["overview"],
                "animals": fortune["animals"],
            },
            name="每日运势 测试",
            category="每日运势",
            note="回归",
            tags=["每日运势"],
        )
        try:
            at = self._fresh_app()
            at.session_state["active_module"] = "📁 命例档案"
            at.run()
            self.assertEqual(len(at.exception), 0)
            markdown_values = [m.value for m in at.markdown]
            self.assertTrue(any("运势快照" in v for v in markdown_values))
            self.assertTrue(any("日柱" in v for v in markdown_values))
            self.assertTrue(any("择日：" in v for v in markdown_values))
            self.assertTrue(any("宜：" in v and "忌：" in v for v in markdown_values))
        finally:
            db.delete_history(hid)

    def test_profile_daily_fortune_open_by_date(self):
        db.init_db()
        target = datetime.date(2026, 12, 5)
        fortune = daily_fortune.daily_fortune(target)
        hid = db.save_history(
            "每日运势",
            {
                "schema_version": 1,
                "engine_version": "0.1.0",
                "module": "每日运势",
                "date": fortune["overview"]["date"],
                "overview": fortune["overview"],
                "animals": fortune["animals"],
            },
            name="每日运势 指定日",
            category="每日运势",
            note="一键回填测试",
            tags=["每日运势"],
        )
        try:
            at = self._fresh_app()
            at.session_state["active_module"] = "📁 命例档案"
            at.run()
            self.assertEqual(len(at.exception), 0)
            open_btn = at.get_by_key(f"prof_open_daily_{hid}")
            self.assertIsNotNone(open_btn)
            open_btn.click()
            at.run()
            self.assertEqual(len(at.exception), 0)
            self.assertEqual(at.session_state["active_module"], "🌅 每日运势")
            date_input = at.get_by_key("daily_fortune_date")
            self.assertIsNotNone(date_input)
            self.assertEqual(date_input.value, target)
        finally:
            db.delete_history(hid)

    def test_liunian_table_has_detailed_plain_text(self):
        self._activate("🀄 八字排盘")
        liunian_df = None
        for dataframe in self.at.dataframe:
            value = dataframe.value
            columns = list(getattr(value, "columns", []))
            if "白话提示" in columns and "干支" in columns:
                liunian_df = value
                break
        self.assertIsNotNone(liunian_df)
        first_tip = str(liunian_df.iloc[0]["白话提示"])
        self.assertIn("运：", first_tip)

    def test_zhouyi_cast_control_present(self):
        self._activate("☯ 周易占卜")
        self.assertEqual(len(self.at.exception), 0)
        button_labels = {b.label for b in self.at.button}
        self.assertIn("🔮 起卦 / 解卦", button_labels)

    def test_zhouyi_cast_renders_result(self):
        at = self._fresh_app()
        at.session_state["active_module"] = "☯ 周易占卜"
        at.run()
        self.assertEqual(len(at.exception), 0)
        cast_buttons = [b for b in at.button if b.label == "🔮 起卦 / 解卦"]
        self.assertTrue(cast_buttons)
        cast_buttons[0].click()
        at.run()
        self.assertEqual(len(at.exception), 0)
        markdown_values = [m.value for m in at.markdown]
        self.assertTrue(any("本卦 / 之卦 · 白话解读" in v for v in markdown_values))
        self.assertTrue(any("六爻爻辞" in v for v in markdown_values))
        self.assertTrue(any("卦辞" in v for v in markdown_values))

    def test_shengxiao_matrix_rendered(self):
        self._activate("🐉 生肖命理")
        self.assertEqual(len(self.at.exception), 0)
        markdown_values = [m.value for m in self.at.markdown]
        self.assertTrue(any("sx-matrix" in v for v in markdown_values))

    def test_shengxiao_full_render(self):
        at = self._fresh_app()
        at.session_state["active_module"] = "🐉 生肖命理"
        at.run()
        self.assertEqual(len(at.exception), 0)
        metric_labels = {m.label for m in at.metric}
        self.assertTrue({"生肖", "年支", "五行"}.issubset(metric_labels))
        markdown_values = [m.value for m in at.markdown]
        self.assertTrue(any("生肖详解" in v for v in markdown_values))
        self.assertTrue(any("sx-matrix" in v for v in markdown_values))
        button_labels = {b.label for b in at.button}
        self.assertIn("💾 保存此生肖命理", button_labels)

    def test_name_module_prompts_when_empty(self):
        self._activate("📛 姓名命理")
        self.assertEqual(len(self.at.exception), 0)
        info_values = [m.value for m in self.at.info]
        self.assertTrue(any("请先在左侧填写并确认姓名" in v for v in info_values))

    def test_name_analysis_full_sections(self):
        at = self._fresh_app()
        at.session_state["name_input"] = "李四明"
        at.run()
        at.session_state["active_module"] = "📛 姓名命理"
        at.run()
        self.assertEqual(len(at.exception), 0)
        markdown_values = [m.value for m in at.markdown]
        self.assertTrue(any("姓名用字与喜用对照" in v for v in markdown_values))
        self.assertTrue(any("三才五格（民俗参考）" in v for v in markdown_values))
        self.assertTrue(any("白话结论" in v for v in markdown_values))

    def test_classics_search_controls_present(self):
        self._activate("📜 古书合参")
        self.assertEqual(len(self.at.exception), 0)
        text_labels = {t.label for t in self.at.text_input}
        self.assertIn("输入合参关键词（如：伤官、火、乾、紫微、鼠、财）", text_labels)
        button_labels = {b.label for b in self.at.button}
        self.assertIn("🔍 搜索 / 确认", button_labels)

    def test_classics_zeji_quick_fill(self):
        at = self._fresh_app()
        at.session_state["active_module"] = "📜 古书合参"
        at.run()
        self.assertEqual(len(at.exception), 0)
        quick = at.get_by_key("classics_zeji_quick_0")
        self.assertIsNotNone(quick)
        quick.click()
        at.run()
        self.assertEqual(len(at.exception), 0)
        self.assertEqual(at.session_state["classics_query"], "建除")

    def test_classics_citation_copy_button_after_search(self):
        at = self._fresh_app()
        at.session_state["active_module"] = "📜 古书合参"
        at.session_state["classics_query"] = "伤官"
        at.run()
        self.assertEqual(len(at.exception), 0)
        submit_buttons = [b for b in at.button if b.label == "🔍 搜索 / 确认"]
        self.assertTrue(submit_buttons)
        submit_buttons[0].click()
        at.run()
        self.assertEqual(len(at.exception), 0)
        html_values = [h.value for h in at.html]
        self.assertTrue(any("复制本章引用" in v for v in html_values))

    def test_classics_school_filter(self):
        at = self._fresh_app()
        at.session_state["active_module"] = "📜 古书合参"
        at.session_state["classics_query"] = "黄道"
        at.session_state["classic_school_filter"] = "择日"
        at.run()
        self.assertEqual(len(at.exception), 0)
        school_select = at.get_by_key("classic_school_filter")
        self.assertIsNotNone(school_select)
        self.assertIn("择日", school_select.options)
        submit_buttons = [b for b in at.button if b.label == "🔍 搜索 / 确认"]
        submit_buttons[0].click()
        at.run()
        self.assertEqual(len(at.exception), 0)
        last = at.session_state.get("classics_last_result") or {}
        self.assertIn("協紀辨方書", last.get("books") or [])
        self.assertNotIn("三命通會", last.get("books") or [])

    def test_ai_grounding_block_present(self):
        self._activate("🀄 八字排盘")
        self.at.session_state["bazi_ai_messages"] = [
            {"role": "assistant", "content": "测试 AI 回答", "time": "2026-12-07 00:00:00"}
        ]
        self.at.run()
        self.assertEqual(len(self.at.exception), 0)
        expander_labels = {e.label for e in self.at.expander}
        self.assertIn("📚 本地古籍佐证（八字）", expander_labels)

    def test_direct_entry_name_and_school_no_exception(self):
        at = self._fresh_app()
        at.session_state["name_input"] = "李四"
        at.run()

        at.session_state["active_module"] = "📛 姓名命理"
        at.run()
        self.assertEqual(len(at.exception), 0)
        markdown_values = [m.value for m in at.markdown]
        self.assertTrue(any("姓名用字与喜用对照" in v for v in markdown_values))

        at.session_state["active_module"] = "⚖️ 流派合参"
        at.run()
        self.assertEqual(len(at.exception), 0)
        school_markdown = [m.value for m in at.markdown]
        self.assertTrue(any("五派结论" in v for v in school_markdown))


if __name__ == "__main__":
    unittest.main()
