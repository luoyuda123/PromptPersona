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

    def test_prompt_chatgpt_two_box_format(self):
        code, out, _ = run_cli(["--dir", self.temp.name, "prompt", "--format", "chatgpt"])
        self.assertEqual(code, 0)
        self.assertIn("What would you like ChatGPT to know about you?", out)
        self.assertIn("How would you like ChatGPT to respond?", out)
        self.assertIn("【用户画像】", out)
        self.assertIn("【回答要求】", out)
        self.assertIn("合计", out)
        self.assertIn("1500", out)

    def test_prompt_budget_warning_and_fit(self):
        code, out, err = run_cli(["--dir", self.temp.name, "prompt", "--budget", "500"])
        self.assertEqual(code, 3)
        self.assertIn("over the generic budget of 500", err)
        self.assertIn("try --fit", err)
        self.assertIn("【用户画像】", out)

        code, out, err = run_cli(["--dir", self.temp.name, "prompt", "--budget", "500", "--fit"])
        self.assertEqual(code, 0)
        self.assertIn("fitted: 519 ->", err)
        self.assertIn("strip_hints", err)
        self.assertLessEqual(len(out.strip()), 500)
        self.assertIn("【用户画像】", out)

        code, out, err = run_cli(["--dir", self.temp.name, "prompt", "--budget", "200", "--fit"])
        self.assertEqual(code, 3)
        self.assertIn("still over after --fit", err)

    def test_prompt_client_chatgpt_budget(self):
        code, out, err = run_cli(["--dir", self.temp.name, "prompt", "--client", "chatgpt"])
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn("【用户画像】", out)

    def test_check_text_and_json(self):
        code, out, _ = run_cli(["--dir", self.temp.name, "check", "--client", "chatgpt"])
        self.assertEqual(code, 0)
        self.assertIn("PromptPersona", out)
        self.assertIn("prompt   : 519 chars · budget 1500 (chatgpt) · 981 left", out)
        self.assertIn("sections :", out)
        self.assertIn("用户画像", out)
        self.assertIn("profile  : 2/12 dimensions filled", out)
        self.assertIn("warnings :", out)

        code, out, _ = run_cli(["--dir", self.temp.name, "check", "--budget", "500", "--json"])
        self.assertEqual(code, 3)
        data = json.loads(out)
        self.assertTrue(data["over"])
        self.assertEqual(data["limit"], 500)
        self.assertEqual(data["chars"], 519)
        self.assertEqual(data["remaining"], 0)
        titles = [item["title"] for item in data["sections"]]
        self.assertIn("用户画像", titles)
        self.assertEqual(data["profile"]["filled"], 2)
        self.assertTrue(any(item["code"] == "over_budget" for item in data["warnings"]))

        code, out, _ = run_cli(["--dir", self.temp.name, "check", "--client", "chatgpt-plus", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["limit"], 5000)
        self.assertEqual(data["remaining"], 5000 - 519)

    def test_check_fit_reports_steps(self):
        code, out, _ = run_cli(["--dir", self.temp.name, "check", "--budget", "400", "--fit", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertFalse(data["over"])
        self.assertEqual(data["steps"], ["strip_hints", "drop_addon"])
        self.assertEqual(data["original_chars"], 519)
        self.assertLessEqual(data["chars"], 400)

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

    def test_memory_add_list_remove(self):
        code, out, _ = run_cli(["--dir", self.temp.name, "memory", "add", "我在广州做前端", "--tag", "身份", "--pin"])
        self.assertEqual(code, 0)
        self.assertIn("added", out)
        entries = storage.load_memory()
        self.assertEqual(len(entries), 1)

        code, out, _ = run_cli(["--dir", self.temp.name, "memory", "list"])
        self.assertEqual(code, 0)
        self.assertIn("我在广州做前端", out)
        self.assertIn("★", out)

        code, out, _ = run_cli(["--dir", self.temp.name, "memory", "rm", entries[0]["id"]])
        self.assertEqual(code, 0)
        self.assertEqual(storage.load_memory(), [])

    def test_memory_duplicate_and_unknown_id(self):
        run_cli(["--dir", self.temp.name, "memory", "add", "我在广州"])
        code, out, _ = run_cli(["--dir", self.temp.name, "memory", "add", "我在广州"])
        self.assertEqual(code, 0)
        self.assertIn("already exists", out)
        self.assertEqual(len(storage.load_memory()), 1)

        code, _, err = run_cli(["--dir", self.temp.name, "memory", "rm", "deadbeef00"])
        self.assertEqual(code, 2)
        self.assertIn("no memory", err)

    def test_prompt_includes_memory_and_flag_skips(self):
        run_cli(["--dir", self.temp.name, "memory", "add", "回答先给结论", "--tag", "偏好"])
        code, out, _ = run_cli(["--dir", self.temp.name, "prompt"])
        self.assertEqual(code, 0)
        self.assertIn("【长期记忆", out)
        self.assertIn("[偏好] 回答先给结论", out)

        code, out, _ = run_cli(["--dir", self.temp.name, "prompt", "--no-memory"])
        self.assertEqual(code, 0)
        self.assertNotIn("【长期记忆", out)
        self.assertNotIn("回答先给结论", out)

    def test_pack_carries_memory_and_import_merges(self):
        run_cli(["--dir", self.temp.name, "memory", "add", "我在广州", "--tag", "身份"])
        target = os.path.join(self.temp.name, "me.personapack")
        code, _out, _ = run_cli(["--dir", self.temp.name, "pack", "--out", target])
        self.assertEqual(code, 0)

        pack = storage.load_json_at(target)
        self.assertEqual(pack["memories"][0]["text"], "我在广州")
        self.assertNotIn("id", pack["memories"][0])

        storage.save_memory([])
        code, out, _ = run_cli(["--dir", self.temp.name, "memory", "import", "--pack", target])
        self.assertEqual(code, 0)
        self.assertIn("imported 1", out)
        self.assertEqual(len(storage.load_memory()), 1)

    def test_status_reports_coverage_and_memory(self):
        run_cli(["--dir", self.temp.name, "memory", "add", "我在广州"])
        code, out, _ = run_cli(["--dir", self.temp.name, "status"])
        self.assertEqual(code, 0)
        self.assertIn("2/12 dims", out)
        self.assertIn("memory", out)
        self.assertIn("1 entries", out)
        self.assertIn("coding", out)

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
