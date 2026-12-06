# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ai_layer


class TestAICacheKey(unittest.TestCase):
    def _key(self, **overrides):
        values = {
            "prompt": "命盘信息：甲子 乙丑 丙寅 丁卯",
            "model": "group/spread-evenly",
            "local_model": "qwen2.5:7b",
            "temperature": 0.3,
            "max_tokens": 1800,
            "allow_online": False,
            "prompt_version": "1",
            "engine_version": "0.1.0",
            "regen_nonce": 0,
        }
        values.update(overrides)
        return ai_layer.cache_key(**values)

    def test_same_inputs_same_key(self):
        self.assertEqual(self._key(), self._key())

    def test_prompt_change_changes_key(self):
        self.assertNotEqual(self._key(), self._key(prompt="命盘信息：甲子 乙丑 丙寅 戊辰"))

    def test_model_change_changes_key(self):
        self.assertNotEqual(self._key(), self._key(local_model="llama3.2:3b"))
        self.assertNotEqual(self._key(), self._key(model="other/model"))

    def test_prompt_version_change_changes_key(self):
        self.assertNotEqual(self._key(), self._key(prompt_version="2"))

    def test_engine_version_change_changes_key(self):
        self.assertNotEqual(self._key(), self._key(engine_version="0.2.0"))

    def test_regen_nonce_change_changes_key(self):
        self.assertNotEqual(self._key(), self._key(regen_nonce=1))

    def test_temperature_and_online_mode_change_key(self):
        self.assertNotEqual(self._key(), self._key(temperature=0.8))
        self.assertNotEqual(self._key(), self._key(allow_online=True))


class TestAIStatusHelpers(unittest.TestCase):
    def test_selected_model_status_shape(self):
        status = ai_layer.selected_model_status()
        self.assertIn("local_model", status)
        self.assertIn("timeout_seconds", status)
        self.assertIn("ollama_connected", status)
        self.assertIsInstance(status["timeout_seconds"], int)
        self.assertIsInstance(status["ollama_connected"], bool)

    def test_timeout_message_includes_model(self):
        message = ai_layer._ollama_timeout_message("qwen2.5:7b")
        self.assertIn("qwen2.5:7b", message)
        self.assertIn("OLLAMA_TIMEOUT_SECONDS", message)


if __name__ == "__main__":
    unittest.main()
