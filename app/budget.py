"""提示词长度预算：统计字符、按客户端拆分导出、超限时按优先级精简。

背景：ChatGPT 的「自定义指令」有整段字符上限（Free / Go 1,500 字符，Plus 及以上 5,000 字符），
而画像 + 长期记忆 + 私密备注 + 任务适配很容易超过 1,500。这里只做确定性的文本处理，不调用模型：

- measure()          统计字符数与有效行数
- split_sections()   按【标题】切段，看字数都花在哪里
- split_chatgpt()    拆成 ChatGPT 的两个输入框（关于你 / 如何回应）
- chatgpt_document() 生成可直接照抄的两栏 Markdown
- fit_prompt()       超出预算时按「信息量最低优先」逐级精简
- lint_profile()     画像体检：超预算、重复回答、过长的回答、被截断的记忆
"""

from __future__ import annotations

import re

from . import memory as memory_mod
from . import persona as persona_mod

# 各客户端的整段字符预算；0 表示不限制。
# ChatGPT：Free / Go 合计 1,500 字符，Plus / Pro / Business / Enterprise / Edu 合计 5,000 字符。
CLIENT_LIMITS = {
    "generic": 0,
    "chatgpt": 1500,
    "chatgpt-plus": 5000,
    "claude": 0,
    "ollama": 0,
}

# 单个维度回答超过这个长度就提醒精简
LONG_ANSWER = 120

# 精简步骤代码 -> 命令行显示的英文说明（顺序即执行顺序）
FIT_STEP_LABELS = {
    "strip_hints": "drop empty-dimension hints",
    "pinned_only": "keep pinned memories only",
    "drop_memory": "drop long-term memory",
    "drop_addon": "drop the task add-on",
    "drop_note": "drop the private note",
    "drop_intro": "drop the opening line",
}

_HEADING = re.compile(r"^【([^】]+)】")
_INTRO_PREFIX = "你是我的长期 AI 助手"


def count_chars(text) -> int:
    """与 ChatGPT 计数口径一致：按字符数算，忽略首尾空白。"""
    return len(str(text or "").strip())


def measure(text) -> dict:
    body = str(text or "").strip()
    return {
        "chars": len(body),
        "lines": sum(1 for line in body.splitlines() if line.strip()),
    }


def _short_title(raw: str) -> str:
    """【长期记忆（我要求你长期记住的事）】 -> 长期记忆"""
    return raw.split("（")[0].strip()


def split_sections(prompt) -> list:
    """按行首的【标题】切段，返回 [{title, text, chars}]；开头没有标题的行归入「（开头）」。"""
    sections = []
    title = "（开头）"
    buf = []

    def flush():
        text = "\n".join(buf).strip()
        if text:
            sections.append({"title": title, "text": text, "chars": len(text)})

    for line in str(prompt or "").strip().splitlines():
        match = _HEADING.match(line)
        if match:
            flush()
            title = _short_title(match.group(1))
            buf = [line]
        else:
            buf.append(line)
    flush()
    return sections


def _section_side(title: str) -> str:
    """回答要求与任务适配属于「如何回应」，其余属于「关于你」。"""
    if title.startswith(("回答要求", "任务适配")):
        return "style"
    return "about"


def split_chatgpt(prompt) -> dict:
    """按 ChatGPT 自定义指令的两个输入框拆分：about=你希望它了解你什么，style=你希望它如何回应。"""
    parts = {"about": [], "style": []}
    for section in split_sections(prompt):
        parts[_section_side(section["title"])].append(section["text"])
    return {
        "about": "\n\n".join(parts["about"]).strip(),
        "style": "\n\n".join(parts["style"]).strip(),
    }


CHATGPT_BOXES = (
    ("about", "① What would you like ChatGPT to know about you?（关于你）"),
    ("style", "② How would you like ChatGPT to respond?（如何回应）"),
)


def chatgpt_document(prompt, limit=None) -> str:
    """把提示词拆成 ChatGPT 自定义指令两栏的 Markdown，两栏分别标注字数与合计预算。"""
    if limit is None:
        limit = CLIENT_LIMITS["chatgpt"]
    boxes = split_chatgpt(prompt)
    total = len(boxes["about"]) + len(boxes["style"])

    lines = [
        "# 粘贴到 ChatGPT「自定义指令」",
        "",
        "> 设置 → 个性化 → 自定义指令：两段分别粘贴到两个输入框，标题行不用复制。",
    ]
    if limit > 0:
        status = "合计 %d / %d 字符" % (total, limit)
        if total > limit:
            status += "，超出 %d 字符：用 --fit 自动精简，或减少长期记忆 / 私密备注" % (total - limit)
        lines.append("> " + status + "。")
    lines.append("")
    for key, heading in CHATGPT_BOXES:
        body = boxes[key]
        lines.extend(["## %s — %d 字符" % (heading, len(body)), "", body if body else "（空）", ""])
    return "\n".join(lines).rstrip() + "\n"


# ---------------------------------------------------------------------- 精简


def _strip_optional(text: str) -> str:
    """去掉不承载画像本身的提示行：已填写计数、尚未填写清单、省略记忆提示。"""
    kept = []
    for line in text.splitlines():
        if line.startswith("（尚未填写："):
            continue
        if line.startswith("（另有 ") and "较早的记忆未列出" in line:
            continue
        if line.startswith("【用户画像】"):
            line = "【用户画像】"
        kept.append(line)
    return "\n".join(kept).strip() + "\n"


def _drop_intro(text: str) -> str:
    """去掉开场的寒暄句，让提示词直接从【用户画像】开始。"""
    lines = text.splitlines()
    while lines and (not lines[0].strip() or lines[0].startswith(_INTRO_PREFIX)):
        lines.pop(0)
    return "\n".join(lines).strip() + "\n"


def fit_prompt(
    persona_data: dict,
    note: str = "",
    include_note: bool = True,
    addon: str = "general",
    memories=None,
    limit: int = 0,
) -> dict:
    """在预算内构造提示词；超出时按信息量从低到高逐级精简，不截断任何一句画像回答。

    精简顺序：去掉未填写提示行 -> 只保留置顶记忆（没有置顶则整个去掉）-> 去掉任务适配
    -> 去掉私密备注 -> 去掉开场白。每一步只在真的变短时才记账。

    返回 {prompt, chars, original_chars, limit, over, fitted, steps}；
    steps 是实际生效的步骤代码（见 FIT_STEP_LABELS），按执行顺序排列。
    """
    memories = [item for item in (memories or []) if isinstance(item, dict)]
    limit = max(0, int(limit or 0))
    state = {"strip": False, "mems": memories, "addon": addon, "note": bool(include_note), "intro": True}

    def render():
        prompt = persona_mod.build_system_prompt(
            persona_data, note, state["note"], state["addon"], memories=state["mems"]
        )
        if state["strip"]:
            prompt = _strip_optional(prompt)
        if not state["intro"]:
            prompt = _drop_intro(prompt)
        return prompt

    original = render()
    original_chars = count_chars(original)
    prompt = original
    steps = []

    def result():
        chars = count_chars(prompt)
        over = limit > 0 and chars > limit
        return {
            "prompt": prompt,
            "chars": chars,
            "original_chars": original_chars,
            "limit": limit,
            "over": over,
            "fitted": not over,
            "steps": list(steps),
        }

    if limit <= 0 or original_chars <= limit:
        return result()

    def attempt(code: str, **changes):
        nonlocal prompt
        previous = dict(state)
        state.update(changes)
        candidate = render()
        if count_chars(candidate) < count_chars(prompt):
            prompt = candidate
            steps.append(code)
            return True
        state.clear()
        state.update(previous)
        return False

    if attempt("strip_hints", strip=True) and count_chars(prompt) <= limit:
        return result()

    pinned = [item for item in memories if item.get("pinned")]
    if pinned:
        if attempt("pinned_only", mems=pinned) and count_chars(prompt) <= limit:
            return result()
    elif memories:
        if attempt("drop_memory", mems=[]) and count_chars(prompt) <= limit:
            return result()

    if state["addon"] != "general":
        if attempt("drop_addon", addon="general") and count_chars(prompt) <= limit:
            return result()

    if state["note"] and str(note or "").strip():
        if attempt("drop_note", note=False) and count_chars(prompt) <= limit:
            return result()

    if state["intro"]:
        attempt("drop_intro", intro=False)

    return result()


# ---------------------------------------------------------------------- 体检


def lint_profile(
    persona_data: dict,
    note: str = "",
    include_note: bool = True,
    memories=None,
    prompt: str = "",
    limit: int = 0,
) -> list:
    """画像体检：返回 [{code, level, message}]，level 为 warn 或 info（warn 会让 check 退出码为 3）。"""
    items = []
    dimensions = persona_data.get("dimensions") if isinstance(persona_data, dict) else {}
    dimensions = dimensions if isinstance(dimensions, dict) else {}
    report = persona_mod.coverage(dimensions)
    chars = count_chars(prompt)

    if limit > 0 and chars > limit:
        items.append({
            "code": "over_budget",
            "level": "warn",
            "message": "prompt is %d chars, over budget %d by %d (try --fit to compact)" % (chars, limit, chars - limit),
        })
    if not report["filled"]:
        items.append({"code": "empty_profile", "level": "warn", "message": "profile has no filled dimensions"})
    elif report["missing"]:
        items.append({
            "code": "missing_dimensions",
            "level": "info",
            "message": "%d of %d dimensions are empty: %s" % (len(report["missing"]), report["total"], "、".join(report["missing"])),
        })

    long_ones = [(label, len(str(value).strip())) for label, value in dimensions.items() if len(str(value).strip()) > LONG_ANSWER]
    if long_ones:
        items.append({
            "code": "long_answers",
            "level": "info",
            "message": "%d answers are longer than %d chars: %s" % (
                len(long_ones), LONG_ANSWER, ", ".join("%s (%d)" % pair for pair in long_ones)),
        })

    seen = {}
    for label, value in dimensions.items():
        key = str(value).strip().casefold()
        if key:
            seen.setdefault(key, []).append(label)
    duplicates = [labels for labels in seen.values() if len(labels) > 1]
    if duplicates:
        items.append({
            "code": "duplicate_answers",
            "level": "warn",
            "message": "the same answer is used in %d places: %s" % (
                len(duplicates), "; ".join(" / ".join(labels) for labels in duplicates)),
        })

    entries = memory_mod.clean_entries(memories or [])
    if entries:
        shown = len(memory_mod.prompt_items(entries))
        if shown < len(entries):
            items.append({
                "code": "memory_truncated",
                "level": "info",
                "message": "%d of %d memories reach the prompt (limit %d per prompt); pin the important ones" % (
                    shown, len(entries), memory_mod.PROMPT_LIMIT),
            })
    if include_note and str(note or "").strip():
        items.append({
            "code": "note_included",
            "level": "info",
            "message": "private note is injected (%d chars)" % len(str(note).strip()),
        })
    return items