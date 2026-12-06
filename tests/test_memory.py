"""长期记忆与画像完整度的单元测试（不依赖 tkinter）。"""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import memory, persona  # noqa: E402


class NormalizeTest(unittest.TestCase):
    def test_collapses_whitespace_and_newlines(self):
        self.assertEqual(memory.normalize_text("  我在广州\n\t做前端  "), "我在广州 做前端")

    def test_truncates_long_text(self):
        self.assertEqual(len(memory.normalize_text("字" * 500)), memory.MAX_TEXT)

    def test_empty_text_rejected(self):
        with self.assertRaises(ValueError):
            memory.make_entry("   \n ")


class MemoryStoreTest(unittest.TestCase):
    def test_add_returns_entry_and_flag(self):
        entries, entry, created = memory.add([], "我在广州做前端", "身份", True)
        self.assertTrue(created)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entry["tag"], "身份")
        self.assertTrue(entry["pinned"])
        self.assertEqual(len(entry["id"]), 10)

    def test_duplicate_is_ignored_case_insensitively(self):
        entries, first, _ = memory.add([], "Use TypeScript")
        entries, second, created = memory.add(entries, "  use typescript ")
        self.assertFalse(created)
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(len(entries), 1)

    def test_remove(self):
        entries, entry, _ = memory.add([], "答先给结论")
        entries, removed = memory.remove(entries, entry["id"])
        self.assertTrue(removed)
        self.assertEqual(entries, [])
        self.assertEqual(memory.remove([], "nope"), ([], False))

    def test_set_pinned(self):
        entries, entry, _ = memory.add([], "少寒暄")
        entries, changed = memory.set_pinned(entries, entry["id"], True)
        self.assertTrue(changed)
        self.assertTrue(entries[0]["pinned"])
        self.assertEqual(memory.find(entries, entry["id"])["pinned"], True)

    def test_cap_keeps_pinned_when_over_limit(self):
        entries = []
        for index in range(6):
            entries, _entry, _ = memory.add(entries, "条目 %d" % index)
        entries, pinned, _ = memory.add(entries, "必须保留", pinned=True)
        capped = memory.cap(entries, 3)
        self.assertEqual(len(capped), 3)
        self.assertIn("必须保留", [item["text"] for item in capped])

    def test_ordered_puts_pinned_first(self):
        entries, first, _ = memory.add([], "普通条目")
        entries, pinned, _ = memory.add(entries, "置顶条目", pinned=True)
        self.assertEqual(memory.ordered(entries)[0]["text"], "置顶条目")
        self.assertEqual(memory.ordered(entries)[1]["text"], "普通条目")

    def test_prompt_items_respects_limit(self):
        entries = []
        for index in range(10):
            entries, _entry, _ = memory.add(entries, "条目 %d" % index)
        self.assertEqual(len(memory.prompt_items(entries, 4)), 4)

    def test_merge_accepts_dicts_and_strings(self):
        entries, added = memory.merge([], [
            {"text": "我在广州", "tag": "身份", "pinned": True},
            "回答先给结论",
            {"text": "我在广州"},
            {"nope": 1},
        ])
        self.assertEqual(added, 2)
        self.assertEqual(len(entries), 2)

    def test_stats(self):
        entries, _e, _ = memory.add([], "A", pinned=True)
        entries, _e, _ = memory.add(entries, "B")
        self.assertEqual(memory.stats(entries), {"count": 2, "pinned": 1})

    def test_export_items_drops_internal_fields(self):
        entries, _entry, _ = memory.add([], "我在广州", "身份", True)
        items = memory.export_items(entries)
        self.assertEqual(items[0], {"text": "我在广州", "tag": "身份", "pinned": True})

    def test_clean_entries_tolerates_broken_rows(self):
        cleaned = memory.clean_entries([{"text": "  "}, "有效条目", 3, {"text": "有效条目"}])
        self.assertEqual([item["text"] for item in cleaned], ["有效条目"])


class PromptMemoryTest(unittest.TestCase):
    def _persona(self):
        return persona.build_persona({"dim1": "广州 前端", "dim3": "先结论"}, "zh")

    def test_memory_section_is_injected(self):
        entries, _entry, _ = memory.add([], "我在广州做前端", "身份", True)
        prompt = persona.build_system_prompt(self._persona(), memories=entries)
        self.assertIn("【长期记忆", prompt)
        self.assertIn("[身份] 我在广州做前端", prompt)

    def test_memory_can_be_switched_off(self):
        entries, _entry, _ = memory.add([], "我在广州做前端")
        prompt = persona.build_system_prompt(self._persona(), memories=entries, include_memory=False)
        self.assertNotIn("【长期记忆", prompt)

    def test_no_memory_no_section(self):
        self.assertNotIn("【长期记忆", persona.build_system_prompt(self._persona()))

    def test_omitted_count_is_reported(self):
        entries = []
        for index in range(memory.PROMPT_LIMIT + 3):
            entries, _entry, _ = memory.add(entries, "条目 %d" % index)
        prompt = persona.build_system_prompt(self._persona(), memories=entries)
        self.assertIn("另有 3 条较早的记忆未列出", prompt)


class CoverageTest(unittest.TestCase):
    def test_counts_filled_and_missing(self):
        report = persona.coverage_from_answers({"dim1": "广州", "dim2": "中文"})
        self.assertEqual(report["filled"], 2)
        self.assertEqual(report["total"], 12)
        self.assertAlmostEqual(report["ratio"], 2 / 12)
        self.assertIn("兴趣爱好", report["missing"])
        self.assertNotIn("身份与背景", report["missing"])

    def test_full_profile_has_no_rule_six(self):
        answers = {key: "x" for key in ("dim1", "dim2", "dim3", "dim4", "dim5", "dim6", "dim7", "dim8", "dim9", "dim10", "dim11", "dim12")}
        data = persona.build_persona(answers, "zh")
        prompt = persona.build_system_prompt(data)
        self.assertIn("（已填写 12 / 12 维）", prompt)
        self.assertNotIn("6. 画像里没有写到的维度", prompt)

    def test_missing_profile_asks_before_assuming(self):
        prompt = persona.build_system_prompt(persona.build_persona({"dim1": "广州"}, "zh"))
        self.assertIn("（尚未填写：", prompt)
        self.assertIn("6. 画像里没有写到的维度", prompt)


class PackMemoryTest(unittest.TestCase):
    def test_pack_roundtrip_keeps_memories(self):
        data = persona.build_persona({"dim1": "广州"}, "zh")
        entries, _entry, _ = memory.add([], "我在广州做前端", "身份", True)
        pack = persona.build_pack(data, {"dim1": "广州"}, "备注", True, "提示词", memories=entries)
        self.assertEqual(pack["schema"], 2)
        parsed = persona.parse_pack(pack)
        self.assertEqual(len(parsed["memories"]), 1)
        self.assertEqual(parsed["memories"][0]["text"], "我在广州做前端")
        self.assertTrue(parsed["memories"][0]["pinned"])
        self.assertNotIn("id", pack["memories"][0])

    def test_old_pack_without_memories_is_accepted(self):
        pack = {
            "kind": persona.PACK_KIND,
            "answers": {"dim1": "广州"},
            "note": "",
            "include_note": True,
        }
        parsed = persona.parse_pack(pack)
        self.assertEqual(parsed["memories"], [])


if __name__ == "__main__":
    unittest.main()
