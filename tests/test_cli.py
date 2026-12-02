"""命令行与画像包比较的单元测试（不依赖 tkinter）。"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import cli, persona, storage  # noqa: E402


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


class DiffTest(unittest.TestCase):
    def test_added_removed_changed(self):
        left = {"dim1": "广州", "dim3": "直接", "dim5": "跑步"}
        right = {"dim1": "广州", "dim3": "委婉", "dim7": "看数据"}
        rows = {row["key"]: row for row in cli.diff_packs(left, right)}
        self.assertEqual(rows["dim3"]["status"], "~")
        self.assertEqual(rows["dim5"]["status"], "-")
        self.assertEqual(rows["dim7"]["status"], "+")
        self.assertNotIn("dim1", rows)

    def test_whitespace_only_change_ignored(self):
        self.assertEqual(cli.diff_packs({"dim1": "广州"}, {"dim1": " 广州 "}), [])


class HistorySummaryTest(unittest.TestCase):
    def test_totals(self):
        records = [
            {"total_ms": 1000, "tokens": 100, "models": [{"ok": True}, {"ok": False}]},
            {"total_ms": 3000, "tokens": 300, "models": [{"ok": True}]},
        ]
        stats = cli.summarize_history(records)
        self.assertEqual(stats["runs"], 2)
        self.assertEqual(stats["calls"], 3)
        self.assertEqual(stats["ok"], 2)
        self.assertEqual(stats["tokens"], 400)
        self.assertAlmostEqual(stats["avg_ms"], 4000 / 3)

    def test_empty(self):
        stats = cli.summarize_history([])
        self.assertEqual(stats["calls"], 0)
        self.assertEqual(stats["avg_ms"], 0.0)


class MarkdownTest(unittest.TestCase):
    def test_header_and_prompt(self):
        text = persona.markdown_document("你是助手。", "claude")
        self.assertIn("Project instructions", text)
        self.assertIn("你是助手。", text)
        self.assertTrue(text.startswith("#"))

    def test_unknown_client_falls_back(self):
        self.assertIn("任意支持", persona.markdown_document("x", "nope"))


class CliTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.original = storage.app_dir
        with open(os.path.join(self.temp.name, "config.json"), "w", encoding="utf-8") as handle:
            json.dump({
                "lang": "zh",
                "addon": "coding",
                "answers": {"dim1": "广州 产品运营", "dim3": "先结论后步骤"},
                "note": "不要提公司名",
                "include_note": True,
            }, handle, ensure_ascii=False)

    def tearDown(self):
        storage.app_dir = self.original
        self.temp.cleanup()

    def test_prompt_uses_answers_and_config_addon(self):
        code, out, _ = run_cli(["--dir", self.temp.name, "prompt"])
        self.assertEqual(code, 0)
        self.assertIn("身份与背景", out)
        self.assertIn("【任务适配：编程协作】", out)
        self.assertIn("不要提公司名", out)

    def test_prompt_no_note_and_override_addon(self):
        code, out, _ = run_cli(["--dir", self.temp.name, "prompt", "--no-note", "--addon", "analysis"])
        self.assertEqual(code, 0)
        self.assertNotIn("不要提公司名", out)
        self.assertIn("分析研究", out)

    def test_prompt_markdown(self):
        code, out, _ = run_cli(["--dir", self.temp.name, "prompt", "--format", "md", "--client", "chatgpt"])
        self.assertEqual(code, 0)
        self.assertIn("自定义指令", out)
        self.assertIn("【用户画像】", out)

    def test_pack_export_then_prompt_from_pack(self):
        target = os.path.join(self.temp.name, "me.personapack")
        code, out, _ = run_cli(["--dir", self.temp.name, "pack", "--out", target])
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(target))

        payload = persona.parse_pack(storage.load_json_at(target))
        self.assertEqual(payload["answers"]["dim1"], "广州 产品运营")

        code, out, _ = run_cli(["--dir", self.temp.name, "prompt", "--pack", target, "--no-note"])
        self.assertEqual(code, 0)
        self.assertIn("广州 产品运营", out)

    def test_diff_and_history(self):
        first = os.path.join(self.temp.name, "a.personapack")
        second = os.path.join(self.temp.name, "b.personapack")
        run_cli(["--dir", self.temp.name, "pack", "--out", first])

        pack = storage.load_json_at(first)
        pack["answers"]["dim3"] = "更委婉"
        pack["answers"]["dim9"] = "表格"
        storage.save_json_at(second, pack)

        code, out, _ = run_cli(["--dir", self.temp.name, "diff", first, second])
        self.assertEqual(code, 0)
        self.assertIn("~ 沟通风格", out)
        self.assertIn("+ 内容格式偏好", out)

        code, out, _ = run_cli(["--dir", self.temp.name, "history"])
        self.assertEqual(code, 0)
        self.assertIn("no runs", out)

        storage.append_history({
            "at": "2026-12-02 10:00:00", "strategy": "parallel", "addon": "coding",
            "total_ms": 2500, "tokens": 900, "models": [{"ok": True}, {"ok": True}],
        })
        code, out, _ = run_cli(["--dir", self.temp.name, "history"])
        self.assertEqual(code, 0)
        self.assertIn("runs 1", out)
        self.assertIn("900 tok", out)

    def test_pack_without_answers_fails(self):
        empty = tempfile.mkdtemp()
        try:
            with open(os.path.join(empty, "config.json"), "w", encoding="utf-8") as handle:
                json.dump({"answers": {}}, handle)
            code, _, err = run_cli(["--dir", empty, "pack", "--out", os.path.join(empty, "x.personapack")])
            self.assertEqual(code, 2)
            self.assertIn("no answers", err)
        finally:
            for name in os.listdir(empty):
                os.remove(os.path.join(empty, name))
            os.rmdir(empty)

    def test_prompt_without_persona_fails(self):
        empty = tempfile.mkdtemp()
        try:
            code, _, err = run_cli(["--dir", empty, "prompt"])
            self.assertEqual(code, 2)
            self.assertIn("no persona", err)
        finally:
            os.rmdir(empty)


if __name__ == "__main__":
    unittest.main()
