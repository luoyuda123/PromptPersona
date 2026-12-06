"""长期记忆：画像之外的、可以不断累积的事实与偏好。

设计约束：
- 每条记忆是一个纯文本片段，配一个可选标签；不存任何密钥与模型配置。
- 同一段文字只保留一条（忽略大小写与多余空白），避免反复添加造成提示词膨胀。
- 置顶条目在提示词里优先出现；整体条数有上限，超出的按时间淘汰最旧的。
"""

from __future__ import annotations

import datetime
import hashlib

MAX_ENTRIES = 200
MAX_TEXT = 240
MAX_TAG = 16
PROMPT_LIMIT = 40

# 界面上给出的标签候选；也允许自由填写
TAGS = ["", "身份", "偏好", "项目", "忌讳"]


def _now() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def normalize_text(text) -> str:
    """压掉换行与连续空白，截断到上限；空文本返回空串。"""
    cleaned = " ".join(str(text or "").split())
    return cleaned[:MAX_TEXT]


def _entry_id(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]


def make_entry(text, tag: str = "", pinned: bool = False, created_at: str = "") -> dict:
    clean = normalize_text(text)
    if not clean:
        raise ValueError("memory_empty")
    return {
        "id": _entry_id(clean),
        "text": clean,
        "tag": str(tag or "").strip()[:MAX_TAG],
        "pinned": bool(pinned),
        "created_at": created_at or _now(),
    }


def clean_entries(items) -> list:
    """把磁盘上的任意结构收敛成合法条目列表：丢坏数据、去重、限长。"""
    result = []
    seen = set()
    for item in items if isinstance(items, list) else []:
        if isinstance(item, str):
            item = {"text": item}
        if not isinstance(item, dict):
            continue
        text = normalize_text(item.get("text"))
        if not text:
            continue
        key = text.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append({
            "id": str(item.get("id") or _entry_id(text)),
            "text": text,
            "tag": str(item.get("tag") or "").strip()[:MAX_TAG],
            "pinned": bool(item.get("pinned")),
            "created_at": str(item.get("created_at") or _now()),
        })
    return cap(result)


def cap(entries: list, limit: int = MAX_ENTRIES) -> list:
    """超出上限时优先保留置顶条目，其余保留较新的。"""
    limit = max(1, int(limit))
    if len(entries) <= limit:
        return entries
    pinned = [item for item in entries if item.get("pinned")]
    rest = [item for item in entries if not item.get("pinned")]
    room = max(0, limit - len(pinned))
    return pinned[:limit] + rest[-room:] if room else pinned[:limit]


def find(entries: list, entry_id: str):
    for item in entries:
        if item.get("id") == entry_id:
            return item
    return None


def add(entries: list, text, tag: str = "", pinned: bool = False):
    """添加一条记忆；重复文本直接返回已有条目。返回 (entries, entry, added)。"""
    entry = make_entry(text, tag, pinned)
    for item in entries:
        if item.get("text", "").casefold() == entry["text"].casefold():
            return list(entries), item, False
    updated = cap(list(entries) + [entry])
    return updated, entry, True


def remove(entries: list, entry_id: str):
    """删除指定 id 的条目，返回 (entries, 是否删除成功)。"""
    kept = [item for item in entries if item.get("id") != entry_id]
    return kept, len(kept) != len(entries)


def set_pinned(entries: list, entry_id: str, pinned: bool):
    updated = []
    changed = False
    for item in entries:
        if item.get("id") == entry_id:
            item = dict(item, pinned=bool(pinned))
            changed = True
        updated.append(item)
    return updated, changed


def ordered(entries: list) -> list:
    """置顶在前，其余按创建时间从新到旧。"""
    pinned = [item for item in entries if item.get("pinned")]
    rest = [item for item in entries if not item.get("pinned")]
    pinned.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
    rest.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
    return pinned + rest


def prompt_items(entries: list, limit: int = PROMPT_LIMIT) -> list:
    """提示词里要写进去的条目，置顶优先，超出上限的部分丢弃。"""
    return ordered(entries)[: max(1, int(limit))]


def merge(entries: list, incoming) -> tuple:
    """把画像包里的记忆并进来，返回 (entries, 新增条数)。"""
    added = 0
    current = list(entries)
    for item in incoming if isinstance(incoming, list) else []:
        if isinstance(item, str):
            text, tag, pinned = item, "", False
        elif isinstance(item, dict):
            text, tag, pinned = item.get("text", ""), item.get("tag", ""), bool(item.get("pinned"))
        else:
            continue
        try:
            current, _entry, created = add(current, text, tag, pinned)
        except ValueError:
            continue
        added += 1 if created else 0
    return current, added


def stats(entries: list) -> dict:
    return {
        "count": len(entries),
        "pinned": sum(1 for item in entries if item.get("pinned")),
    }


def export_items(entries: list) -> list:
    """导出到画像包的结构：只留文本、标签与置顶标记。"""
    return [
        {"text": item.get("text", ""), "tag": item.get("tag", ""), "pinned": bool(item.get("pinned"))}
        for item in ordered(entries)
    ]
