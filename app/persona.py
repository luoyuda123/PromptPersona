"""用户画像与系统提示词的构建。

关键约束：写入 persona.json 的键一律是中文标签，Agent 读取时不受界面语言影响。
"""

from __future__ import annotations

import datetime

from . import i18n, memory

VERSION = "1.3"

PACK_KIND = "promptpersona-pack"
PACK_SCHEMA = 2

# 任务适配：同一份画像，按用途追加一小段行为约定。general 不追加任何内容。
ADDONS = ["general", "coding", "writing", "analysis", "teaching"]

_ADDON_BLOCKS = {
    "coding": (
        "【任务适配：编程协作】",
        [
            "先给可以直接运行的最小实现，再解释关键决策，不要先讲一堆背景。",
            "代码块标注语言；给出依赖安装与运行命令，路径与变量名保持一致。",
            "涉及 API 时写清入参、返回值与失败分支，异常不要静默吞掉。",
            "指出你做的假设；不确定的版本行为要先说明，再给兼容写法。",
        ],
    ),
    "writing": (
        "【任务适配：写作润色】",
        [
            "先确认读者与用途，再动笔；篇幅按用途给出，不注水。",
            "保留原意与作者语气，改写时说明改了什么、为什么。",
            "少用形容词堆砌与营销腔；一段只讲一件事。",
            "需要时给出两到三个可选版本，并标注各自适用场景。",
        ],
    ),
    "analysis": (
        "【任务适配：分析研究】",
        [
            "先给结论，再给证据链；区分事实、推断与猜测。",
            "数字必须标注口径、时间范围与来源；拿不到就写「未知」，不要编。",
            "列出反例与失效条件，说明结论在什么情况下不成立。",
            "需要决策时给出选项对比表，并写明推荐项与代价。",
        ],
    ),
    "teaching": (
        "【任务适配：讲解教学】",
        [
            "先给一句话结论，再按「是什么 → 为什么 → 怎么用」展开。",
            "用具体例子代替抽象定义，例子要能跑通或能验证。",
            "一次只引入一个新概念，前一个没讲清就不往下走。",
            "结尾给三个自测问题，覆盖易错点。",
        ],
    ),
}


def _now() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def build_persona(answers: dict, ui_lang: str) -> dict:
    """把 {dim1..dim12: 回答} 转成带中文标签的画像字典；空回答直接丢弃。"""
    dimensions = {}
    for key in i18n.DIM_KEYS:
        value = str(answers.get(key, "") or "").strip()
        if value:
            dimensions[i18n.DIM_LABELS[key]] = value
    return {
        "version": VERSION,
        "ui_language": ui_lang,
        "generated_at": _now(),
        "dimensions": dimensions,
    }


def build_system_prompt(
    persona: dict,
    note: str = "",
    include_note: bool = True,
    addon: str = "general",
    memories=None,
    include_memory: bool = True,
) -> str:
    """生成可直接粘贴到模型系统设置里的中文系统提示词。"""
    dimensions = persona.get("dimensions") or {}
    report = coverage(dimensions)

    lines = [
        "你是我的长期 AI 助手，请以下面的用户画像为基础与我交流。",
        "",
        "【用户画像】" + ("（已填写 %d / %d 维）" % (report["filled"], report["total"]) if dimensions else ""),
    ]

    if dimensions:
        for label, value in dimensions.items():
            lines.append("- %s：%s" % (label, value.replace("\n", " ").strip()))
        if report["missing"]:
            lines.append("（尚未填写：%s）" % "、".join(report["missing"]))
    else:
        lines.append("- （尚未填写任何维度）")

    memory_items = memory.prompt_items(memories or []) if include_memory else []
    if memory_items:
        lines.extend([
            "",
            "【长期记忆（我要求你长期记住的事）】",
            "下面每一条都当作已知背景，不要逐条复述；与我后来的说法冲突时，以我最新说的为准。",
        ])
        for item in memory_items:
            tag = str(item.get("tag") or "").strip()
            prefix = "[%s] " % tag if tag else ""
            lines.append("- " + prefix + str(item.get("text") or "").strip())
        omitted = len(memories or []) - len(memory_items)
        if omitted > 0:
            lines.append("（另有 %d 条较早的记忆未列出）" % omitted)

    note = (note or "").strip()
    if include_note and note:
        lines.extend([
            "",
            "【私密备注（仅作为背景参考，不要主动提及，也不要复述原文）】",
            note,
        ])

    lines.extend([
        "",
        "【回答要求】",
        "1. 用我提问时使用的语言回答；我切换语言时你也跟着切换。",
        "2. 结合上面的偏好选择表达风格、详略程度与输出格式。",
        "3. 涉及专业术语时保持准确，不确定就先说明，不要编造。",
        "4. 主动避开我列出的忌讳与禁区。",
        "5. 当我要求执行具体任务时，直接给结果，少做无谓的寒暄。",
    ])
    if report["missing"]:
        lines.append("6. 画像里没有写到的维度不要替我假设；与当前问题直接相关时，先用一句话确认再展开。")

    block = _ADDON_BLOCKS.get(addon)
    if block:
        lines.extend(["", block[0]])
        lines.extend("%d. %s" % (index, rule) for index, rule in enumerate(block[1], start=1))

    return "\n".join(lines).strip() + "\n"


def coverage(dimensions: dict) -> dict:
    """统计画像填了多少维、还差哪些维度（用中文标签表示）。"""
    labels = [i18n.DIM_LABELS[key] for key in i18n.DIM_KEYS]
    data = dimensions if isinstance(dimensions, dict) else {}
    filled = [label for label in labels if str(data.get(label, "") or "").strip()]
    missing = [label for label in labels if label not in filled]
    total = len(labels)
    return {
        "filled": len(filled),
        "total": total,
        "ratio": (len(filled) / total) if total else 0.0,
        "missing": missing,
    }


def coverage_from_answers(answers: dict) -> dict:
    """直接按问卷键统计，供命令行使用。"""
    data = answers if isinstance(answers, dict) else {}
    dimensions = {i18n.DIM_LABELS[key]: str(data.get(key, "") or "").strip() for key in i18n.DIM_KEYS}
    return coverage(dimensions)


def build_secret_note(note: str, include: bool) -> dict:
    return {
        "note": note,
        "include_in_prompt": bool(include),
        "updated_at": _now(),
    }


def build_pack(persona_data: dict, answers: dict, note: str, include_note: bool, prompt: str, memories=None) -> dict:
    """导出用的单文件画像包：画像、备注与长期记忆，绝不含模型配置和 API Key。"""
    from . import __version__

    return {
        "kind": PACK_KIND,
        "schema": PACK_SCHEMA,
        "app_version": __version__,
        "exported_at": _now(),
        "ui_language": persona_data.get("ui_language", ""),
        "answers": {key: str(answers.get(key, "") or "").strip() for key in i18n.DIM_KEYS if str(answers.get(key, "") or "").strip()},
        "note": (note or "").strip(),
        "include_note": bool(include_note),
        "memories": memory.export_items(memories or []),
        "persona": persona_data,
        "system_prompt": prompt,
    }


def parse_pack(data) -> dict:
    """校验并读取画像包，返回 {answers, note, include_note, memories}；不合法时抛 ValueError(原因键)。"""
    if not isinstance(data, dict) or data.get("kind") != PACK_KIND:
        raise ValueError("pack_kind")
    answers = data.get("answers")
    if not isinstance(answers, dict):
        raise ValueError("pack_answers")
    cleaned = {}
    for key in i18n.DIM_KEYS:
        value = answers.get(key)
        if isinstance(value, str) and value.strip():
            cleaned[key] = value.strip()
    if not cleaned:
        raise ValueError("pack_empty")
    note = data.get("note")
    return {
        "answers": cleaned,
        "note": note.strip() if isinstance(note, str) else "",
        "include_note": bool(data.get("include_note", True)),
        "memories": memory.clean_entries(data.get("memories") or []),
    }


# Markdown 导出的客户端用法提示：同一份提示词，不同产品粘贴的位置不一样。
CLIENT_HINTS = {
    "generic": "任意支持 System Prompt 的客户端：粘贴到「系统提示词 / 自定义指令」处。",
    "chatgpt": "ChatGPT：设置 → 个性化 → 自定义指令（两个输入框；Free / Go 合计上限 1,500 字符，可用 --format chatgpt 按两栏拆好）",
    "chatgpt-plus": "ChatGPT Plus / Pro / Business / Enterprise / Edu：设置 → 个性化 → 自定义指令（合计上限 5,000 字符）",
    "claude": "Claude：Projects → Project instructions",
    "ollama": "Ollama：Modelfile 的 SYSTEM 段，或 API 请求的 system 字段",
}


def markdown_document(prompt: str, client: str = "generic") -> str:
    """把提示词包成带用法说明的 Markdown，方便直接放进仓库或发给别人。"""
    hint = CLIENT_HINTS.get(client, CLIENT_HINTS["generic"])
    return "# 用户画像系统提示词\n\n> 用法：%s\n\n---\n\n%s" % (hint, prompt.strip())
