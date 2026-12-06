# -*- coding: utf-8 -*-
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from streamlit.testing.v1 import AppTest


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def node_available():
    try:
        subprocess.run(["node", "--version"], capture_output=True, check=True)
        return True
    except Exception:
        return False


@unittest.skipUnless(node_available(), "node 不可用")
class TestZiweiInteraction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.at = AppTest.from_file(
            os.path.join(PROJECT_ROOT, "main.py"),
            default_timeout=240,
        )
        cls.at.run()
        cls.at.session_state["active_module"] = "🌀 紫微斗数"
        cls.at.run()

    def test_controls_present(self):
        self.assertTrue(any(d.label == "⬇ 导出命盘 HTML" for d in self.at.download_button))
        self.assertTrue(any(c.key == "ziwei_show_decadal" for c in self.at.checkbox))
        self.assertTrue(any(n.key == "ziwei_age" for n in self.at.number_input))

    def test_palace_selection_renders_trine(self):
        sel = self.at.get_by_key("ziwei_palace_sel")
        self.assertIsNotNone(sel)
        self.assertGreater(len(sel.options), 0)
        target = sel.options[1] if len(sel.options) > 1 else sel.options[0]
        sel.set_value(target)
        self.at.run()
        self.assertEqual(len(self.at.exception), 0)
        texts = [m.value for m in self.at.markdown]
        self.assertTrue(any("三方四正" in (t or "") for t in texts))


if __name__ == "__main__":
    unittest.main()
