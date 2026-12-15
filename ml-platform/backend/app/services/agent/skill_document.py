# -*- coding: utf-8 -*-
"""SKILL.md 文档解析（纯文本层，API 与运行时共用）。

2026-12-15 运行时接入（实施计划
docs/superpowers/plans/2026-12-15-agent-skill-runtime-integration.md §4.1）：
从 ``app/api/agent_skills.py`` 原样搬入 ``parse_frontmatter`` /
``dependency_names`` / ``frontmatter_metadata`` 及其私有辅助——运行时不该
依赖 API 模块。API 文件改为从这里重新导入，历史导入路径
（``app.api.agent_skills.parse_frontmatter`` 等）保持可用，既有 54 个
接口用例是搬移的回归网。

无 pyyaml 依赖：YAML 子集——标量、注释、block list、inline list、
block 标量 ``|/>``、一层以上嵌套映射。
"""

from __future__ import annotations

import re
from typing import Any

_BLOCK_SCALARS = frozenset({"|", ">", "|-", ">-", "|+", ">+"})
_KEY_RE = re.compile(r"^(?P<key>[^:#]+?)\s*:(?P<rest>.*)$")


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def _strip_comment(value: str) -> str:
    """去掉行尾注释（引号外）；引号值以闭合引号为界。"""
    value = value.strip()
    if value[:1] in ("'", '"'):
        closing = value.find(value[0], 1)
        return value if closing == -1 else value[: closing + 1]
    position = value.find(" #")
    return value[:position].rstrip() if position != -1 else value


def _parse_scalar(raw: str | None) -> Any:
    value = _strip_comment(raw or "")
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        return [_unquote(part) for part in inner.split(",")] if inner else []
    return _unquote(value)


def _line_indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _is_list_item(stripped: str) -> bool:
    return stripped == "-" or stripped.startswith("- ")


def _read_block_scalar(
    lines: list[str], index: int, end: int, parent_indent: int, style: str
) -> tuple[str, int]:
    """读取 | / > 块标量：比父键更缩进（父键顶格时也接受非键值的顶格行）的连续行。"""
    collected: list[str] = []
    while index < end:
        line = lines[index]
        stripped = line.strip()
        if not stripped:
            collected.append("")
            index += 1
            continue
        indent = _line_indent(line)
        if indent <= parent_indent and (indent > 0 or _KEY_RE.match(stripped)):
            break
        collected.append(line)
        index += 1
    while collected and not collected[-1]:
        collected.pop()
    if not collected:
        return "", index
    block_indent = min(_line_indent(item) for item in collected if item)
    text = "\n".join(item[block_indent:] if item else "" for item in collected)
    if style.startswith(">"):
        # 折叠：段内换行并为空格，空行保留为段落分隔
        text = "\n\n".join(" ".join(part.split("\n")) for part in text.split("\n\n"))
    return text.strip(), index


def _parse_block(lines: list[str], index: int, end: int, indent: int) -> tuple[Any, int]:
    """解析 lines[index:end] 中缩进为 indent 的映射或序列；返回 (值, 下一个下标)。"""
    result: Any = None
    while index < end:
        line = lines[index]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            index += 1
            continue
        current = _line_indent(line)
        if current < indent:
            break
        if _is_list_item(stripped):
            if result is None:
                result = []
            if not isinstance(result, list):
                break
            item_raw = stripped[1:].strip()
            if item_raw:
                item_match = _KEY_RE.match(item_raw)
                if item_match:
                    result.append(
                        {item_match.group("key").strip(): _parse_scalar(item_match.group("rest"))}
                    )
                else:
                    result.append(_parse_scalar(item_raw))
            index += 1
            continue
        match = _KEY_RE.match(stripped)
        if not match:
            index += 1
            continue
        if result is None:
            result = {}
        if not isinstance(result, dict):
            break
        key = _unquote(match.group("key"))
        rest = match.group("rest").strip()
        if rest in _BLOCK_SCALARS:
            result[key], index = _read_block_scalar(lines, index + 1, end, current, rest)
            continue
        if rest == "":
            # 空值：看下一个有效行——更缩进（嵌套映射/序列）或同缩进的序列项
            # 归属于本键；否则本键为空
            probe = index + 1
            while probe < end and (not lines[probe].strip() or lines[probe].strip().startswith("#")):
                probe += 1
            value: Any = None
            if probe < end:
                probe_line = lines[probe]
                probe_indent = _line_indent(probe_line)
                if probe_indent > current or (probe_indent == current and _is_list_item(probe_line.strip())):
                    value, index = _parse_block(lines, probe, end, probe_indent)
                    result[key] = value
                    continue
            result[key] = None
        else:
            result[key] = _parse_scalar(rest)
        index += 1
    return result, index


def _split_frontmatter(text: str) -> tuple[list[str], int, int] | None:
    """返回 (行列表, 起始围栏下标, 结束围栏下标)；无 frontmatter 返回 None。"""
    normalized = text.lstrip("\ufeff")
    lines = normalized.splitlines()
    start = 0
    while start < len(lines) and not lines[start].strip():
        start += 1
    if start >= len(lines) or lines[start].strip() != "---":
        return None
    end = next(
        (index for index in range(start + 1, len(lines)) if lines[index].strip() == "---"),
        None,
    )
    if end is None:
        return None
    return lines, start, end


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """解析 SKILL.md 头部 frontmatter。返回 (meta, body)；无 frontmatter 时
    返回 ({}, 去除 BOM 的原文)。"""
    split = _split_frontmatter(text)
    if split is None:
        return {}, text.lstrip("\ufeff")
    lines, start, end = split
    meta, _ = _parse_block(lines, start + 1, end, _line_indent(lines[start]))
    if not isinstance(meta, dict):
        meta = {}
    body = "\n".join(lines[end + 1:]).lstrip("\n")
    return meta, body


def _frontmatter_block(text: str) -> str:
    split = _split_frontmatter(text)
    if split is None:
        return ""
    lines, start, end = split
    return "\n".join(lines[start:end + 1])


def default_skill_md(
    name: str, description: str, version: str, safety_level: str, category: str
) -> str:
    """手动新建技能时的 SKILL.md 起始模板（用户在编辑器里继续完善）。"""
    safe_desc = description.replace("\n", " ")
    return (
        "---\n"
        f"name: {name}\n"
        f"description: {safe_desc}\n"
        f"version: {version}\n"
        f"safety_level: {safety_level}\n"
        f"category: {category}\n"
        "---\n\n"
        f"# {name}\n\n"
        "## 输入规范\n\n"
        "| 字段 | 必填 | 说明 |\n"
        "| --- | --- | --- |\n"
        "| `input` | 是 | 待补充：输入字段与约束 |\n\n"
        "## 方法\n\n"
        "1. 待补充：技能执行方法与步骤。\n"
    )


# ---------------------------------------------------------------------------
# 元数据同步：SKILL.md frontmatter → 列表列
# ---------------------------------------------------------------------------

_META_TEXT_LIMITS = {
    "description": 2000,
    "version": 32,
    "safety_level": 32,
    "category": 64,
    "author": 128,
    "provider": 128,
}


def frontmatter_metadata(skill_md: str) -> dict[str, Any]:
    """从 frontmatter 抽取可同步到列的元数据（缺失字段不出现在结果里）。

    顶层键优先，其次 ``metadata`` 嵌套映射（SKILL.md 规范把扩展信息放这里）。
    """
    meta, _ = parse_frontmatter(skill_md)
    if not meta:
        return {}
    sources: list[dict[str, Any]] = [meta]
    nested = meta.get("metadata")
    if isinstance(nested, dict):
        sources.append(nested)
    data: dict[str, Any] = {}
    for source in sources:
        for field, limit in _META_TEXT_LIMITS.items():
            value = source.get(field)
            if field in data or not isinstance(value, str) or not value.strip():
                continue
            data[field] = value.strip()[:limit]
    for source in sources:
        tags = source.get("tags")
        if "tags" not in data and isinstance(tags, list):
            cleaned = [str(tag).strip()[:32] for tag in tags if str(tag).strip()]
            if cleaned:
                data["tags"] = cleaned[:20]
    return data


def dependency_names(skill_md: str) -> list[str]:
    """frontmatter ``dependencies``（block list / inline list / 逗号串）→ 去重保序的技能名。"""
    meta, _ = parse_frontmatter(skill_md)
    raw = meta.get("dependencies")
    if isinstance(raw, str):
        names = [part.strip() for part in raw.split(",")]
    elif isinstance(raw, list):
        names = [str(item).strip() for item in raw if isinstance(item, str)]
    else:
        names = []
    ordered: list[str] = []
    for name in names:
        if name and name not in ordered:
            ordered.append(name)
    return ordered
