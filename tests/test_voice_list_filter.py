"""Exercise list commands with real catalog data, without starting AstrBot."""
import ast
import tempfile
import unittest
from pathlib import Path

from voice_catalog import VoiceCatalog

source = Path(__file__).resolve().parents[1] / "main.py"
tree = ast.parse(source.read_text(encoding="utf-8"))
cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "AiriVoice")
names = {"list_voices", "_render_voice_list", "_voice_list_page", "_voice_page_result", "_send_all_voice_pages"}
methods = [n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names]
for method in methods:
    if method.name == "list_voices":
        method.decorator_list = []
        method.args.args[1].annotation = None

class Plain:
    def __init__(self, text):
        self.text = text

class Event:
    def __init__(self, text):
        self.message_str = text
        self.sent = []

    def plain_result(self, text):
        return text

    async def send(self, result):
        self.sent.append(result)

    def get_platform_name(self):
        return "test"

namespace = {"AstrMessageEvent": Event, "Plain": Plain, "PAGE_SIZE": 15, "IMAGE_PAGE_SIZE": 60, "mode_hint": lambda _: ""}
exec(compile(ast.Module(body=[ast.ClassDef(name="Listing", bases=[], keywords=[], body=methods, decorator_list=[], lineno=1, col_offset=0)], type_ignores=[]), str(source), "exec"), namespace)
Listing = namespace["Listing"]

class VoiceListTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.voices = root / "voices"
        self.voices.mkdir()
        for name in ("爱莉希雅你好", "早上好", "晚安", "其他"):
            (self.voices / (name + ".wav")).touch()
        self.catalog = VoiceCatalog(self.voices, root / "data")
        self.catalog.allow_shared_aliases = True
        entries = {e.name: e.id for e in self.catalog.list_entries()}
        self.catalog.add_alias(entries["早上好"], "爱莉希雅问候")
        self.catalog.add_alias(entries["晚安"], "爱莉希雅问候")
        self.catalog.add_alias(entries["爱莉希雅你好"], "爱莉希雅招呼")
        self.plugin = Listing()
        self.plugin.catalog = self.catalog
        self.plugin.config = {"voice_list_all_send_mode": "separate"}
        self.plugin.list_as_image = False
        self.plugin.trigger_mode = "prefix"
        self.plugin.sorted_keys = sorted(self.catalog.refresh())

    async def run_list(self, command):
        event = Event(command)
        replies = [r async for r in self.plugin.list_voices(event)]
        return replies + event.sent

    async def test_primary_and_shared_alias_matches_without_duplicates(self):
        replies = await self.run_list("语音列表 爱莉希雅")
        self.assertEqual(len(replies), 1)
        content = replies[0]
        self.assertIn("共 3 个关键词", content)
        for name in ("爱莉希雅你好", "早上好", "晚安"):
            self.assertEqual(content.splitlines().count(name), 1)
        self.assertNotIn("其他", content)

    async def test_alias_command(self):
        replies = await self.run_list("voice.list 爱莉希雅问候")
        self.assertIn("共 2 个关键词", replies[0])
        self.assertNotIn("爱莉希雅你好", replies[0])

    async def test_multiword_and_case_insensitive_query(self):
        (self.voices / "Airi Hello.wav").touch()
        self.plugin.sorted_keys = sorted(self.catalog.refresh())
        replies = await self.run_list("语音列表 airi hello")
        self.assertIn("共 1 个关键词", replies[0])
        self.assertIn("Airi Hello", replies[0])

    async def test_no_matches(self):
        replies = await self.run_list("音频列表 无匹配")
        self.assertEqual(len(replies), 1)
        self.assertIn("没有找到", replies[0])

    async def test_search_returns_all_matching_pages(self):
        for number in range(17):
            (self.voices / f"测试角色{number:02}.wav").touch()
        self.plugin.sorted_keys = sorted(self.catalog.refresh())
        replies = await self.run_list("语音列表 测试角色")
        self.assertEqual(len(replies), 2)
        self.assertIn("共 17 个关键词", replies[0])
        self.assertIn("测试角色16", replies[1])
        self.assertNotIn("其他", "\n".join(replies))
        self.assertNotIn("下一页：/语音列表", replies[0])

    async def test_legacy_page_and_all(self):
        for command in ("语音列表", "语音列表 1", "语音列表 all"):
            replies = await self.run_list(command)
            self.assertIn("共 4 个关键词", replies[0])
        self.assertIn("正确页码", (await self.run_list("语音列表 0"))[0])

if __name__ == "__main__":
    unittest.main()
