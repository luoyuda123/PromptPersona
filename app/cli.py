"""命令行入口：不打开界面也能生成提示词、导出画像包、比较画像包、汇总运行记录。

用法：
    python -m app.cli prompt --pack me.personapack --format md --out prompt.md
    python -m app.cli prompt --addon coding
    python -m app.cli pack --out me.personapack
    python -m app.cli diff old.personapack new.personapack
    python -m app.cli history --limit 10

退出码：0 成功，2 输入有误（缺文件、画像包不合法、没有回答）。
"""

from __future__ import annotations

import argparse
import sys

from . import __version__, i18n, persona, storage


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


def command_prompt(args) -> int:
    config = _config()
    addon = _addon_from(config, args.addon)

    if args.pack:
        try:
            pack = storage.load_json_at(args.pack)
            payload = persona.parse_pack(pack)
        except (OSError, ValueError) as error:
            return _fail("invalid pack: %s" % error)
        data = persona.build_persona(payload["answers"], str(pack.get("ui_language") or ""))
        note, include_note = payload["note"], payload["include_note"]
    else:
        try:
            data = _load_persona_file(args.persona)
        except (OSError, ValueError):
            # 还没点过「生成画像」时，直接用问卷回答现拼一份
            answers = config.get("answers") or {}
            if not any(str(value or "").strip() for value in answers.values()):
                return _fail("no persona file found; run the app once or pass --pack")
            data = persona.build_persona(answers, str(config.get("lang") or ""))
        secret = storage.load_json(storage.SECRET_FILE, {})
        secret = secret if isinstance(secret, dict) else {}
        note = str(secret.get("note") or config.get("note") or "")
        if "include_in_prompt" in secret:
            include_note = bool(secret.get("include_in_prompt"))
        else:
            include_note = bool(config.get("include_note", True))

    if args.note:
        note, include_note = args.note, True
    if args.no_note:
        include_note = False

    prompt = persona.build_system_prompt(data, note, include_note, addon)
    if args.format == "md":
        prompt = persona.markdown_document(prompt, args.client)
    return _emit(prompt, args.out)


def command_pack(args) -> int:
    config = _config()
    answers = config.get("answers") or {}
    if not isinstance(answers, dict) or not any(str(value or "").strip() for value in answers.values()):
        return _fail("config.json has no answers; fill the questionnaire in the app first")
    addon = _addon_from(config)
    data = persona.build_persona(answers, str(config.get("lang") or ""))
    note = str(config.get("note") or "")
    include_note = bool(config.get("include_note", True))
    prompt = persona.build_system_prompt(data, note, include_note, addon)
    pack = persona.build_pack(data, answers, note, include_note, prompt)
    try:
        storage.save_json_at(args.out, pack)
    except OSError as error:
        return _fail("cannot write %s: %s" % (args.out, error))
    print("wrote " + args.out)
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description="PromptPersona headless tools: prompt, pack, diff, history.",
    )
    parser.add_argument("--version", action="version", version="PromptPersona " + __version__)
    parser.add_argument("--dir", default="", help="data directory (default: the app directory)")

    sub = parser.add_subparsers(dest="command", required=True)

    prompt = sub.add_parser("prompt", help="build a system prompt and print or write it")
    prompt.add_argument("--pack", default="", help="read answers from a .personapack")
    prompt.add_argument("--persona", default="", help="persona.json path (default: in the data dir)")
    prompt.add_argument("--note", default="", help="override the private note")
    prompt.add_argument("--no-note", action="store_true", help="never inject the private note")
    prompt.add_argument("--addon", default="", choices=[""] + persona.ADDONS, help="task add-on")
    prompt.add_argument("--format", default="txt", choices=["txt", "md"], help="md adds a client usage header")
    prompt.add_argument("--client", default="generic", choices=sorted(persona.CLIENT_HINTS), help="header for --format md")
    prompt.add_argument("--out", default="", help="write to a file instead of stdout")
    prompt.set_defaults(func=command_prompt)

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
