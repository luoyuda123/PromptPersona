"""命令行入口：不打开界面也能生成提示词、导出画像包、比较画像包、汇总运行记录。

用法：
    python -m app.cli prompt --pack me.personapack --format md --out prompt.md
    python -m app.cli prompt --addon coding
    python -m app.cli prompt --client chatgpt --format chatgpt --fit --out chatgpt.md
    python -m app.cli check --client chatgpt
    python -m app.cli pack --out me.personapack
    python -m app.cli diff old.personapack new.personapack
    python -m app.cli history --limit 10
    python -m app.cli memory add "我在广州做前端" --tag 身份 --pin
    python -m app.cli memory list
    python -m app.cli status

退出码：0 成功，2 输入有误（缺文件、画像包不合法、没有回答），
3 超出字符预算或有体检警告（只在指定了 --client chatgpt / chatgpt-plus 或 --budget 时出现）。
"""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__, budget, i18n, memory, persona, storage


def diff_packs(left: dict, right: dict) -> list:
    """逐维比较两个画像包，返回 [{key, label, old, new, status}]，status 为 + - ~。"""
    rows = []
    for key in i18n.DIM_KEYS:
        old = str((left or {}).get(key, "") or "").strip()
        new = str((right or {}).get(key, "") or "").strip()
        if old == new:
            continue
        status = "+" if not old else ("-" if not new else "~")
        rows.append({"key": key, "label": i18n.DIM_LABELS[key], "old": old, "new": new, "status": status})
    return rows


def summarize_history(records: list) -> dict:
    """把运行记录汇总成一行统计所需的字段。"""
    calls = 0
    ok = 0
    tokens = 0
    elapsed = 0
    for record in records:
        models = record.get("models") or []
        calls += len(models)
        ok += sum(1 for item in models if item.get("ok"))
        tokens += int(record.get("tokens") or 0)
        elapsed += int(record.get("total_ms") or 0)
    return {
        "runs": len(records),
        "calls": calls,
        "ok": ok,
        "tokens": tokens,
        "total_ms": elapsed,
        "avg_ms": (elapsed / calls) if calls else 0.0,
    }


def _fail(message: str, code: int = 2) -> int:
    print("error: " + message, file=sys.stderr)
    return code


def _config() -> dict:
    return storage.load_config()


def _addon_from(config: dict, override: str = "") -> str:
    addon = override or str(config.get("addon") or "general")
    return addon if addon in persona.ADDONS else "general"


def _load_persona_file(path: str) -> dict:
    data = storage.load_json_at(path) if path else storage.load_json(storage.PERSONA_FILE)
    if not isinstance(data, dict) or not isinstance(data.get("dimensions"), dict):
        raise ValueError("not a persona file")
    return data


def _emit(text: str, out: str) -> int:
    if not out:
        sys.stdout.write(text if text.endswith("\n") else text + "\n")
        return 0
    with open(out, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text if text.endswith("\n") else text + "\n")
    print("wrote " + out)
    return 0


def _resolve_prompt(args) -> dict:
    """按参数读取画像、备注与长期记忆并拼出提示词；prompt 与 check 共用。"""
    config = _config()
    addon = _addon_from(config, getattr(args, "addon", ""))
    memories = [] if getattr(args, "no_memory", False) else memory.clean_entries(storage.load_memory())

    if getattr(args, "pack", ""):
        try:
            pack = storage.load_json_at(args.pack)
            payload = persona.parse_pack(pack)
        except (OSError, ValueError) as error:
            raise ValueError("invalid pack: %s" % error)
        data = persona.build_persona(payload["answers"], str(pack.get("ui_language") or ""))
        note, include_note = payload["note"], payload["include_note"]
        if not args.no_memory:
            memories, _added = memory.merge(memories, payload.get("memories") or [])
    else:
        try:
            data = _load_persona_file(getattr(args, "persona", ""))
        except (OSError, ValueError):
            # 还没点过「生成画像」时，直接用问卷回答现拼一份
            answers = config.get("answers") or {}
            if not any(str(value or "").strip() for value in answers.values()):
                raise LookupError("no persona file found; run the app once or pass --pack")
            data = persona.build_persona(answers, str(config.get("lang") or ""))
        secret = storage.load_json(storage.SECRET_FILE, {})
        secret = secret if isinstance(secret, dict) else {}
        note = str(secret.get("note") or config.get("note") or "")
        if "include_in_prompt" in secret:
            include_note = bool(secret.get("include_in_prompt"))
        else:
            include_note = bool(config.get("include_note", True))

    if getattr(args, "note", ""):
        note, include_note = args.note, True
    if getattr(args, "no_note", False):
        include_note = False

    prompt = persona.build_system_prompt(data, note, include_note, addon, memories=memories)
    return {
        "persona": data,
        "note": note,
        "include_note": include_note,
        "addon": addon,
        "memories": memories,
        "prompt": prompt,
    }


def _budget_for(args) -> tuple:
    """返回 (字符预算, 客户端名)。--budget 优先；否则按 --client 查表；--format chatgpt 默认按 chatgpt 算。"""
    client = getattr(args, "client", "generic") or "generic"
    if getattr(args, "format", "txt") == "chatgpt" and client == "generic":
        client = "chatgpt"
    limit = max(0, int(getattr(args, "budget", 0) or 0))
    if limit <= 0:
        limit = budget.CLIENT_LIMITS.get(client, 0)
    return limit, client


def command_prompt(args) -> int:
    try:
        context = _resolve_prompt(args)
    except (LookupError, ValueError, OSError) as error:
        return _fail(str(error))

    limit, client = _budget_for(args)
    prompt = context["prompt"]
    original_chars = budget.count_chars(prompt)
    steps = []
    if getattr(args, "fit", False) and limit > 0:
        fitted = budget.fit_prompt(
            context["persona"], context["note"], context["include_note"],
            context["addon"], context["memories"], limit,
        )
        prompt, steps = fitted["prompt"], fitted["steps"]

    chars = budget.count_chars(prompt)
    over = limit > 0 and chars > limit

    if args.format == "chatgpt":
        output = budget.chatgpt_document(prompt, limit)
    elif args.format == "md":
        output = persona.markdown_document(prompt, client)
    else:
        output = prompt

    code = _emit(output, args.out)
    if code:
        return code

    if steps:
        print("fitted: %d -> %d chars (%s)" % (original_chars, chars, ", ".join(steps)), file=sys.stderr)
    if over:
        hint = "try --fit to compact" if not getattr(args, "fit", False) else "still over after --fit; trim memories or answers"
        print("warning: prompt is %d chars, over the %s budget of %d by %d (%s)" % (
            chars, client, limit, chars - limit, hint,
        ), file=sys.stderr)
        return 3
    return 0


def command_check(args) -> int:
    try:
        context = _resolve_prompt(args)
    except (LookupError, ValueError, OSError) as error:
        return _fail(str(error))

    limit, client = _budget_for(args)
    prompt = context["prompt"]
    original_chars = budget.count_chars(prompt)
    steps = []
    if getattr(args, "fit", False) and limit > 0:
        fitted = budget.fit_prompt(
            context["persona"], context["note"], context["include_note"],
            context["addon"], context["memories"], limit,
        )
        prompt, steps = fitted["prompt"], fitted["steps"]

    chars = budget.count_chars(prompt)
    over = limit > 0 and chars > limit
    sections = budget.split_sections(prompt)
    report = persona.coverage(context["persona"].get("dimensions") or {})
    entries = context["memories"]
    shown = len(memory.prompt_items(entries)) if entries else 0
    warnings = budget.lint_profile(
        context["persona"], context["note"], context["include_note"], entries, prompt, limit,
    )
    has_warn = any(item["level"] == "warn" for item in warnings)

    if args.json:
        payload = {
            "version": __version__,
            "client": client,
            "limit": limit,
            "chars": chars,
            "original_chars": original_chars,
            "over": over,
            "remaining": max(0, limit - chars) if limit > 0 else None,
            "sections": [{"title": item["title"], "chars": item["chars"]} for item in sections],
            "profile": {"filled": report["filled"], "total": report["total"], "missing": report["missing"]},
            "memory": {"entries": len(entries), "pinned": memory.stats(entries)["pinned"], "in_prompt": shown},
            "addon": context["addon"],
            "steps": steps,
            "warnings": warnings,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 3 if has_warn else 0

    print("PromptPersona " + __version__ + " · prompt check")
    print("")
    if limit > 0:
        tail = "over by %d" % (chars - limit) if over else "%d left" % (limit - chars)
        print("prompt   : %d chars · budget %d (%s) · %s" % (chars, limit, client, tail))
    else:
        print("prompt   : %d chars · no budget (pass --client chatgpt or --budget N)" % chars)
    if steps:
        print("fit      : %d -> %d chars (%s)" % (original_chars, chars, ", ".join(steps)))
    print("sections : " + " · ".join("%s %d" % (item["title"], item["chars"]) for item in sections))
    print("profile  : %d/%d dimensions filled" % (report["filled"], report["total"]))
    print("memory   : %d entries (%d pinned) · %d in prompt" % (
        len(entries), memory.stats(entries)["pinned"], shown,
    ))
    print("add-on   : " + context["addon"])
    if warnings:
        print("warnings :")
        for item in warnings:
            print("  %s %s" % ("!" if item["level"] == "warn" else "-", item["message"]))
    else:
        print("warnings : none")
    return 3 if has_warn else 0


def command_pack(args) -> int:
    config = _config()
    answers = config.get("answers") or {}
    if not isinstance(answers, dict) or not any(str(value or "").strip() for value in answers.values()):
        return _fail("config.json has no answers; fill the questionnaire in the app first")
    addon = _addon_from(config)
    data = persona.build_persona(answers, str(config.get("lang") or ""))
    note = str(config.get("note") or "")
    include_note = bool(config.get("include_note", True))
    memories = memory.clean_entries(storage.load_memory())
    prompt = persona.build_system_prompt(data, note, include_note, addon, memories=memories)
    pack = persona.build_pack(data, answers, note, include_note, prompt, memories=memories)
    try:
        storage.save_json_at(args.out, pack)
    except OSError as error:
        return _fail("cannot write %s: %s" % (args.out, error))
    print("wrote " + args.out)
    return 0


def command_memory(args) -> int:
    entries = memory.clean_entries(storage.load_memory())

    if args.action == "add":
        try:
            entries, entry, created = memory.add(entries, " ".join(args.text), args.tag, args.pin)
        except ValueError as error:
            return _fail(str(error))
        storage.save_memory(entries)
        print(("added " if created else "already exists ") + entry["id"] + "  " + entry["text"])
        return 0

    if args.action == "rm":
        entries, removed = memory.remove(entries, args.id)
        if not removed:
            return _fail("no memory with id " + args.id)
        storage.save_memory(entries)
        print("removed " + args.id)
        return 0

    if args.action == "import":
        try:
            payload = persona.parse_pack(storage.load_json_at(args.pack))
        except (OSError, ValueError) as error:
            return _fail("invalid pack: %s" % error)
        entries, added = memory.merge(entries, payload.get("memories") or [])
        storage.save_memory(entries)
        print("imported %d memories (%d total)" % (added, len(entries)))
        return 0

    rows = memory.ordered(entries)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    stats = memory.stats(entries)
    print("%d memories (%d pinned)" % (stats["count"], stats["pinned"]))
    for item in rows:
        print("%s %s  %s%s" % (
            "★" if item.get("pinned") else " ",
            item.get("id", ""),
            ("[%s] " % item["tag"]) if item.get("tag") else "",
            item.get("text", ""),
        ))
    return 0


def command_status(args) -> int:
    config = _config()
    try:
        data = _load_persona_file(args.persona)
        report = persona.coverage(data.get("dimensions") or {})
        source = "persona.json"
    except (OSError, ValueError):
        answers = config.get("answers") or {}
        report = persona.coverage_from_answers(answers)
        source = "config.json answers"
    entries = memory.clean_entries(storage.load_memory())
    models_total = len(config.get("models") or [])
    models_on = sum(1 for item in (config.get("models") or []) if isinstance(item, dict) and item.get("enabled", True))

    print("PromptPersona " + __version__)
    print("profile : %d/%d dims (%s)" % (report["filled"], report["total"], source))
    if report["missing"]:
        print("missing : " + "、".join(report["missing"]))
    print("memory  : %d entries (%d pinned)" % (len(entries), memory.stats(entries)["pinned"]))
    print("models  : %d mounted, %d enabled" % (models_total, models_on))
    print("addon   : " + _addon_from(config))
    return 0


def command_diff(args) -> int:
    try:
        left = persona.parse_pack(storage.load_json_at(args.left))
        right = persona.parse_pack(storage.load_json_at(args.right))
    except (OSError, ValueError) as error:
        return _fail("invalid pack: %s" % error)

    rows = diff_packs(left["answers"], right["answers"])
    if not rows and left["note"] == right["note"]:
        print("no differences")
        return 0

    for row in rows:
        print("%s %s" % (row["status"], row["label"]))
        if row["status"] in ("~", "-"):
            print("    - " + row["old"].replace("\n", " "))
        if row["status"] in ("~", "+"):
            print("    + " + row["new"].replace("\n", " "))
    if left["note"] != right["note"]:
        print("~ 私密备注 (private note)")
    return 0


def command_history(args) -> int:
    records = storage.load_history(args.limit)
    if not records:
        print("no runs recorded yet")
        return 0
    stats = summarize_history(records)
    print("runs %d · calls %d · ok %d/%d · avg %.2fs · %d tok" % (
        stats["runs"], stats["calls"], stats["ok"], stats["calls"],
        stats["avg_ms"] / 1000.0, stats["tokens"],
    ))
    for record in records[-args.show:]:
        models = record.get("models") or []
        ok = sum(1 for item in models if item.get("ok"))
        print("%s  %s · %s · %d/%d ok · %.1fs · %d tok" % (
            record.get("at", ""), record.get("strategy", ""), record.get("addon", ""),
            ok, len(models), int(record.get("total_ms") or 0) / 1000.0, int(record.get("tokens") or 0),
        ))
    return 0


def _add_prompt_source(parser) -> None:
    """prompt 与 check 共用的画像来源参数。"""
    parser.add_argument("--pack", default="", help="read answers from a .personapack")
    parser.add_argument("--persona", default="", help="persona.json path (default: in the data dir)")
    parser.add_argument("--note", default="", help="override the private note")
    parser.add_argument("--no-note", action="store_true", help="never inject the private note")
    parser.add_argument("--no-memory", action="store_true", help="skip the long-term memory section")
    parser.add_argument("--addon", default="", choices=[""] + persona.ADDONS, help="task add-on")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description="PromptPersona headless tools: prompt, check, pack, diff, history, memory, status.",
    )
    parser.add_argument("--version", action="version", version="PromptPersona " + __version__)
    parser.add_argument("--dir", default="", help="data directory (default: the app directory)")

    sub = parser.add_subparsers(dest="command", required=True)

    prompt = sub.add_parser("prompt", help="build a system prompt and print or write it")
    _add_prompt_source(prompt)
    prompt.add_argument("--format", default="txt", choices=["txt", "md", "chatgpt"],
                        help="md adds a client usage header; chatgpt splits into the two custom-instruction boxes")
    prompt.add_argument("--client", default="generic", choices=sorted(persona.CLIENT_HINTS),
                        help="client hint and character budget")
    prompt.add_argument("--budget", type=int, default=0, help="character budget (0 = use the client's limit)")
    prompt.add_argument("--fit", action="store_true", help="compact the prompt when it is over budget")
    prompt.add_argument("--out", default="", help="write to a file instead of stdout")
    prompt.set_defaults(func=command_prompt)

    check = sub.add_parser("check", help="report prompt length, section breakdown and profile warnings")
    _add_prompt_source(check)
    check.add_argument("--client", default="generic", choices=sorted(persona.CLIENT_HINTS),
                       help="client whose character budget to check against")
    check.add_argument("--budget", type=int, default=0, help="character budget (0 = use the client's limit)")
    check.add_argument("--fit", action="store_true", help="check the prompt after automatic compaction")
    check.add_argument("--json", action="store_true", help="machine readable output")
    check.set_defaults(func=command_check)

    pack = sub.add_parser("pack", help="export the current answers as a .personapack")
    pack.add_argument("--out", required=True, help="destination file")
    pack.set_defaults(func=command_pack)

    diff = sub.add_parser("diff", help="compare two persona packs")
    diff.add_argument("left")
    diff.add_argument("right")
    diff.set_defaults(func=command_diff)

    history = sub.add_parser("history", help="summarize history.jsonl")
    history.add_argument("--limit", type=int, default=20, help="how many recent records to read")
    history.add_argument("--show", type=int, default=5, help="how many records to print")
    history.set_defaults(func=command_history)

    mem = sub.add_parser("memory", help="manage the long-term memory file")
    mem_sub = mem.add_subparsers(dest="action", required=True)
    mem_add = mem_sub.add_parser("add", help="add one entry")
    mem_add.add_argument("text", nargs="+", help="what the assistant should remember")
    mem_add.add_argument("--tag", default="", help="identity / preference / project / taboo, free text")
    mem_add.add_argument("--pin", action="store_true", help="keep it at the top of the prompt")
    mem_add.set_defaults(func=command_memory)
    mem_list = mem_sub.add_parser("list", help="print every entry")
    mem_list.add_argument("--json", action="store_true", help="machine readable output")
    mem_list.set_defaults(func=command_memory)
    mem_rm = mem_sub.add_parser("rm", help="delete one entry by id")
    mem_rm.add_argument("id")
    mem_rm.set_defaults(func=command_memory)
    mem_import = mem_sub.add_parser("import", help="merge the memories of a .personapack")
    mem_import.add_argument("--pack", required=True)
    mem_import.set_defaults(func=command_memory)

    stats = sub.add_parser("status", help="show profile coverage, memory and model counts")
    stats.add_argument("--persona", default="", help="persona.json path (default: in the data dir)")
    stats.set_defaults(func=command_status)

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.dir:
        resolved = args.dir
        storage.app_dir = lambda: resolved
    try:
        return args.func(args)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
