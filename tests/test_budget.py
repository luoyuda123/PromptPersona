"""提示词预算：字符统计、ChatGPT 两栏拆分、超限精简与画像体检（不依赖 tkinter）。"""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import budget, persona  # noqa: E402


def _memories():
    return [
        {
            "id": "a",
            "text": "我在做一个 Godot 2D 格斗游戏，每周更新一次，目标是在 Steam 上发售，回答时要记得游戏名",
            "tag": "项目",
            "pinned": False,
            "created_at": "2026-12-01 10:00:00",
        },
        {
            "id": "b",
            "text": "我在广州做产品运营，晚上折腾 AI 工具，白天上班没空回消息，周末才有时间写代码和做美术",
            "tag": "身份",
            "pinned": False,
            "created_at": "2026-12-02 10:00:00",
        },
        {
            "id": "c",
            "text": "回答先给结论，再给步骤，少寒暄",
            "tag": "偏好",
            "pinned": True,
            "created_at": "2026-12-03 10:00:00",
        },
    ]


def _persona():
    return persona.build_persona(
        {"dim1": "广州产品运营，晚上折腾 AI 工具", "dim3": "先给结论，再给步骤", "dim10": "不要营销腔，不要替我编数据"},
        "zh",
    )


def _full_prompt():
    return persona.build_system_prompt(_persona(), "不要提公司名", True, "coding", memories=_memories())


class MeasureTest(unittest.TestCase):
    def test_count_and_measure(self):
        self.assertEqual(budget.count_chars("  abc\n\n"), 3)
        self.assertEqual(budget.count_chars(None), 0)
        self.assertEqual(budget.measure("a\n\nb\n"), {"chars": 4, "lines": 2})

    def test_client_limits_match_hints(self):
        self.assertEqual(set(budget.CLIENT_LIMITS), set(persona.CLIENT_HINTS))
        self.assertEqual(budget.CLIENT_LIMITS["chatgpt"], 1500)
        self.assertEqual(budget.CLIENT_LIMITS["chatgpt-plus"], 5000)
        self.assertEqual(budget.CLIENT_LIMITS["generic"], 0)


class SectionsTest(unittest.TestCase):
    def test_split_sections(self):
        prompt = _full_prompt()
        sections = budget.split_sections(prompt)
        titles = [item["title"] for item in sections]
        self.assertEqual(titles, ["（开头）", "用户画像", "长期记忆", "私密备注", "回答要求", "任务适配：编程协作"])
        for item in sections:
            self.assertEqual(item["chars"], len(item["text"]))
            self.assertTrue(item["text"].strip())
        self.assertLessEqual(sum(item["chars"] for item in sections), budget.count_chars(prompt))

    def test_split_chatgpt_puts_profile_in_about_and_rules_in_style(self):
        boxes = budget.split_chatgpt(_full_prompt())
        self.assertIn("【用户画像】", boxes["about"])
        self.assertIn("【长期记忆", boxes["about"])
        self.assertIn("【私密备注", boxes["about"])
        self.assertNotIn("【回答要求】", boxes["about"])
        self.assertIn("【回答要求】", boxes["style"])
        self.assertIn("【任务适配：编程协作】", boxes["style"])
        self.assertNotIn("【用户画像】", boxes["style"])

    def test_chatgpt_document_marks_two_boxes_and_counts(self):
        prompt = _full_prompt()
        boxes = budget.split_chatgpt(prompt)
        total = len(boxes["about"]) + len(boxes["style"])
        doc = budget.chatgpt_document(prompt)
        self.assertIn("What would you like ChatGPT to know about you?", doc)
        self.assertIn("How would you like ChatGPT to respond?", doc)
        self.assertIn("合计 %d / 1500 字符" % total, doc)
        self.assertIn("— %d 字符" % len(boxes["about"]), doc)
        self.assertIn("— %d 字符" % len(boxes["style"]), doc)

    def test_chatgpt_document_warns_when_over(self):
        doc = budget.chatgpt_document(_full_prompt(), limit=50)
        self.assertIn("超出", doc)
        self.assertIn("/ 50 字符", doc)


class FitTest(unittest.TestCase):
    def setUp(self):
        self.persona = _persona()
        self.note = "不要提公司名"
        self.memories = _memories()
        self.pinned = [item for item in self.memories if item["pinned"]]
        self.full = persona.build_system_prompt(self.persona, self.note, True, "coding", memories=self.memories)
        self.full_chars = budget.count_chars(self.full)

    def test_within_budget_leaves_prompt_alone(self):
        result = budget.fit_prompt(self.persona, self.note, True, "coding", self.memories, self.full_chars)
        self.assertEqual(result["steps"], [])
        self.assertEqual(result["prompt"], self.full)
        self.assertEqual(result["chars"], self.full_chars)
        self.assertFalse(result["over"])
        self.assertTrue(result["fitted"])

        unlimited = budget.fit_prompt(self.persona, self.note, True, "coding", self.memories, 0)
        self.assertEqual(unlimited["steps"], [])
        self.assertEqual(unlimited["limit"], 0)

    def test_ladder_strips_hints_then_keeps_pinned_only(self):
        stripped = budget._strip_optional(self.full)
        result = budget.fit_prompt(self.persona, self.note, True, "coding", self.memories, budget.count_chars(stripped))
        self.assertEqual(result["steps"], ["strip_hints"])
        self.assertEqual(result["chars"], budget.count_chars(stripped))
        self.assertNotIn("尚未填写", result["prompt"])
        self.assertNotIn("已填写", result["prompt"])
        self.assertIn("【用户画像】", result["prompt"])

        pinned_prompt = budget._strip_optional(
            persona.build_system_prompt(self.persona, self.note, True, "coding", memories=self.pinned)
        )
        result = budget.fit_prompt(self.persona, self.note, True, "coding", self.memories, budget.count_chars(pinned_prompt))
        self.assertEqual(result["steps"], ["strip_hints", "pinned_only"])
        self.assertIn("回答先给结论", result["prompt"])
        self.assertNotIn("Godot", result["prompt"])
        self.assertFalse(result["over"])

    def test_ladder_drops_addon_then_note_then_intro(self):
        limit = budget.count_chars(budget._strip_optional(
            persona.build_system_prompt(self.persona, self.note, True, "general", memories=self.pinned)
        ))
        result = budget.fit_prompt(self.persona, self.note, True, "coding", self.memories, limit)
        self.assertEqual(result["steps"], ["strip_hints", "pinned_only", "drop_addon"])
        self.assertNotIn("任务适配", result["prompt"])
        self.assertIn("【私密备注", result["prompt"])

        limit = budget.count_chars(budget._strip_optional(
            persona.build_system_prompt(self.persona, self.note, False, "general", memories=self.pinned)
        ))
        result = budget.fit_prompt(self.persona, self.note, True, "coding", self.memories, limit)
        self.assertEqual(result["steps"], ["strip_hints", "pinned_only", "drop_addon", "drop_note"])
        self.assertNotIn("不要提公司名", result["prompt"])

        result = budget.fit_prompt(self.persona, self.note, True, "coding", self.memories, 20)
        self.assertEqual(
            result["steps"], ["strip_hints", "pinned_only", "drop_addon", "drop_note", "drop_intro"]
        )
        self.assertTrue(result["prompt"].startswith("【用户画像】"))
        self.assertTrue(result["over"])
        self.assertFalse(result["fitted"])
        self.assertEqual(result["original_chars"], self.full_chars)

    def test_answers_are_never_truncated(self):
        result = budget.fit_prompt(self.persona, self.note, True, "coding", self.memories, 20)
        for value in ("广州产品运营，晚上折腾 AI 工具", "先给结论，再给步骤", "不要营销腔，不要替我编数据"):
            self.assertIn(value, result["prompt"])

    def test_unpinned_memories_drop_the_whole_section(self):
        memories = [item for item in self.memories if not item["pinned"]]
        result = budget.fit_prompt(self.persona, self.note, True, "general", memories, 150)
        self.assertIn("drop_memory", result["steps"])
        self.assertNotIn("drop_addon", result["steps"])
        self.assertNotIn("【长期记忆", result["prompt"])

    def test_no_memories_skips_memory_steps(self):
        result = budget.fit_prompt(self.persona, self.note, True, "coding", [], 400)
        self.assertNotIn("drop_memory", result["steps"])
        self.assertNotIn("pinned_only", result["steps"])
        self.assertIn("drop_addon", result["steps"])


class LintTest(unittest.TestCase):
    def test_clean_profile_reports_only_infos(self):
        prompt = _full_prompt()
        items = budget.lint_profile(_persona(), "不要提公司名", True, _memories(), prompt, 0)
        codes = {item["code"] for item in items}
        self.assertIn("missing_dimensions", codes)
        self.assertIn("note_included", codes)
        self.assertFalse(any(item["level"] == "warn" for item in items))
        missing = next(item for item in items if item["code"] == "missing_dimensions")
        self.assertIn("9 of 12", missing["message"])

    def test_over_budget_is_warn(self):
        items = budget.lint_profile(_persona(), "", False, [], "x" * 200, 100)
        over = [item for item in items if item["code"] == "over_budget"]
        self.assertEqual(len(over), 1)
        self.assertEqual(over[0]["level"], "warn")
        self.assertIn("over budget 100 by 100", over[0]["message"])

    def test_duplicate_and_long_answers(self):
        data = persona.build_persona({"dim1": "一样的话", "dim3": "一样的话", "dim5": "长" * 130}, "zh")
        items = budget.lint_profile(data, "", False, [], "short", 0)
        codes = {item["code"] for item in items}
        self.assertIn("duplicate_answers", codes)
        self.assertIn("long_answers", codes)
        duplicate = next(item for item in items if item["code"] == "duplicate_answers")
        self.assertEqual(duplicate["level"], "warn")
        self.assertIn("身份与背景", duplicate["message"])

    def test_empty_profile_is_warn(self):
        data = persona.build_persona({}, "zh")
        items = budget.lint_profile(data, "", False, [], "", 0)
        self.assertIn("empty_profile", [item["code"] for item in items])
        self.assertEqual(next(item for item in items if item["code"] == "empty_profile")["level"], "warn")

    def test_memory_truncated_and_omitted_line_is_stripped(self):
        entries = [
            {"text": "记忆 %02d" % index, "tag": "", "pinned": False, "created_at": "2026-12-01 10:%02d:00" % index}
            for index in range(45)
        ]
        prompt = persona.build_system_prompt(_persona(), "", False, "general", memories=entries)
        self.assertIn("（另有 5 条较早的记忆未列出）", prompt)
        self.assertNotIn("较早的记忆未列出", budget._strip_optional(prompt))
        items = budget.lint_profile(_persona(), "", False, entries, prompt, 0)
        truncated = next(item for item in items if item["code"] == "memory_truncated")
        self.assertEqual(truncated["level"], "info")
        self.assertIn("40 of 45", truncated["message"])


if __name__ == "__main__":
    unittest.main()