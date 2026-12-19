"""Exercise the actual selection methods without importing AstrBot."""
import ast
import random
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

source = Path(__file__).resolve().parents[1] / "main.py"
tree = ast.parse(source.read_text(encoding="utf-8"))
cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "AiriVoice")
methods = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in {"_choose_voice_path", "_choose_available_path"}]
namespace = {"Path": Path, "random": random, "time": time}
exec(compile(ast.Module(body=methods, type_ignores=[]), str(source), "exec"), namespace)
Selection = type("Selection", (), {n.name: namespace[n.name] for n in methods})

class AudioSelectionTests(unittest.TestCase):
    def setUp(self):
        self.plugin = Selection()
        self.plugin.config = {}
        self.plugin.catalog = SimpleNamespace(trigger_candidates=lambda: {"baka": ["a.wav", "b.wav"], "alias": ["a.wav"]})
        self.event = SimpleNamespace(unified_msg_origin="group:1")

    def test_shared_keyword_can_select_alias(self):
        with patch.object(random, "choice", side_effect=lambda paths: paths[-1]):
            self.assertEqual(self.plugin._choose_voice_path("baka", self.event), "b.wav")

    def test_cooldown_across_keywords_and_expiry(self):
        with patch.object(time, "monotonic", side_effect=[100, 101, 160]):
            self.assertEqual(self.plugin._choose_voice_path("alias", self.event), "a.wav")
            self.assertIsNone(self.plugin._choose_voice_path("alias", self.event))
            self.assertEqual(self.plugin._choose_voice_path("alias", self.event), "a.wav")

    def test_other_candidate_and_session(self):
        with patch.object(random, "choice", side_effect=lambda paths: paths[0]):
            self.assertEqual(self.plugin._choose_voice_path("baka", self.event), "a.wav")
            self.assertEqual(self.plugin._choose_voice_path("baka", self.event), "b.wav")
            self.assertIsNone(self.plugin._choose_voice_path("baka", self.event))
            self.assertEqual(self.plugin._choose_voice_path("baka", SimpleNamespace(unified_msg_origin="group:2")), "a.wav")

    def test_disabled_and_zero(self):
        for config in ({"audio_cooldown_enabled": False}, {"audio_cooldown_seconds": 0}):
            self.plugin.config = config
            for _ in range(2):
                self.assertEqual(self.plugin._choose_voice_path("alias", self.event), "a.wav")

if __name__ == "__main__":
    unittest.main()
