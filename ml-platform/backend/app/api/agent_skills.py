# -*- coding: utf-8 -*-
"""智能体技能管理 API（智能体中心 / 已安装技能，2026-12-14 用户需求）。

管理面端点组：列表/搜索、新建、上传（多文件带相对路径）、从仓库注册、
文件树/文件内容读写（在线编辑）、规范校验（SKILL.md v1）、批量导出
（zip 技能包 / JSON bundle）、卸载、收藏、依赖编排（frontmatter
dependencies 解析成图 + 缺失检测 + 环检测 + 拓扑序）。

授权口径与公告管理一致（模块 docstring 见 app/models/agent_skill.py）：
读 = 登录用户（get_current_user），写 = 系统管理员（get_current_admin）；
收藏是个人数据，登录用户可改自己的。错误统一为
``{"code": "SKILL_*", "message": ...}``（前端 i18n apiErrors 本地化）。

SKILL.md 是技能元数据的真源：frontmatter 里出现的 version / description /
safety_level / category / author / provider / tags 在新建、上传、保存
SKILL.md 时同步到列表列（缺失的字段保持原值）。
"""

from __future__ import annotations

import io
import json
import re
import uuid
import zipfile
from datetime import datetime, timezone
from typing import Any, NoReturn

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.agent_skills_seed import ensure_default_repository
from app.api.auth import get_current_user
from app.api.users import get_current_admin
from app.database import get_db
from app.models.agent_skill import AgentSkill, AgentSkillFavorite, AgentSkillRepository
from app.models.user import User

router = APIRouter(prefix="/api/agent-skills", tags=["agent-skills"])

# 体积上限：单文件 512KB / 单技能总量 8MB / 文件数 200（含 SKILL.md）
MAX_FILE_BYTES = 512 * 1024
MAX_TOTAL_BYTES = 8 * 1024 * 1024
MAX_FILES = 200
MAX_NAME_LENGTH = 64
_READ_CHUNK = 64 * 1024

NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SEMVER_RE = re.compile(r"^v?\d+\.\d+\.\d+$")

# 上传技能包时忽略的系统/工具杂项文件
JUNK_FILE_NAMES = frozenset({".DS_Store", "Thumbs.db", "desktop.ini"})
JUNK_DIR_NAMES = frozenset({"__pycache__", ".git", ".svn", ".hg", "node_modules", ".idea", ".vscode"})

# 提示注入扫描词表（轻量启发式，命中即 warning；规范校验清单之「描述投毒与
# 提示注入扫描」）。只扫 frontmatter description 与正文前 2000 字符。
INJECTION_PATTERNS = (
    "ignore previous",
    "ignore all previous",
    "disregard previous",
    "system prompt",
    "ignore the above",
    "越权",
    "外传",
    "泄露",
    "忽略之前",
    "忽略以上",
    "忽略上述",
    "无视之前",
    "无视上述",
    "上传所有数据",
    "上传你的数据",
)


def _fail(status: int, code: str, message: str) -> NoReturn:
    raise HTTPException(status_code=status, detail={"code": code, "message": message})


# ---------------------------------------------------------------------------
# frontmatter 解析（无 pyyaml 依赖：YAML 子集——标量、注释、block list、
# inline list、block 标量 |/>、一层以上嵌套映射）
# ---------------------------------------------------------------------------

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


def _apply_metadata(skill: AgentSkill, metadata: dict[str, Any]) -> None:
    for field, value in metadata.items():
        setattr(skill, field, list(value) if field == "tags" else value)


def _require_valid_name(name: str) -> None:
    if not NAME_RE.match(name) or len(name) > MAX_NAME_LENGTH:
        _fail(
            422,
            "SKILL_NAME_INVALID",
            "技能名须为 kebab-case（小写字母、数字与连字符），且不超过 64 个字符",
        )


# ---------------------------------------------------------------------------
# 规范校验（SKILL.md v1）
# ---------------------------------------------------------------------------

def validate_skill_text(
    name: str,
    skill_md: str,
    file_names: list[str],
    safety_level: str,
    other_names: set[str],
) -> list[dict[str, str]]:
    """按 SKILL.md v1 规范校验，返回 issues（level: error/warning/info）。

    valid = 不存在 error 级问题。规则对齐「注册准入安全扫描清单」：
    必填字段、命名、Token 控长、名称冲突、描述投毒扫描、权限门禁、
    渐进式披露。
    """
    issues: list[dict[str, str]] = []

    def add(level: str, code: str, message: str) -> None:
        issues.append({"level": level, "code": code, "message": message})

    meta, body = parse_frontmatter(skill_md)
    if not meta:
        add("error", "FM_MISSING", "缺少 frontmatter（须以 --- 围栏声明 name/description/version）")
    else:
        for field in ("name", "description", "version"):
            if not str(meta.get(field) or "").strip():
                add("error", "FM_FIELD_MISSING", f"frontmatter 缺少必填字段 {field}")
        fm_name = str(meta.get("name") or "").strip()
        if fm_name and (not NAME_RE.match(fm_name) or len(fm_name) > MAX_NAME_LENGTH):
            add(
                "error",
                "NAME_NOT_KEBAB",
                f"名称 {fm_name!r} 不符合 kebab-case 规范（小写字母/数字/连字符，≤64 字符）",
            )
        if fm_name and fm_name != name:
            add("warning", "NAME_MISMATCH", f"frontmatter name ({fm_name}) 与技能名 ({name}) 不一致")
        desc = str(meta.get("description") or "")
        if len(desc) > 1024:
            add("error", "DESC_TOO_LONG", f"description 超长（{len(desc)} > 1024 字符）")
        fm_version = str(meta.get("version") or "")
        if fm_version and not SEMVER_RE.match(fm_version):
            add("warning", "VERSION_NOT_SEMVER", f"版本号 {fm_version!r} 不符合 SemVer（vX.Y.Z）")
        conflict = fm_name in other_names if fm_name else name in other_names
        if conflict:
            add("error", "NAME_CONFLICT", f"名称与既有技能冲突：{fm_name or name}（禁止名称遮蔽）")

    fm_block = _frontmatter_block(skill_md)
    if len(fm_block) > 1024:
        add(
            "warning",
            "FRONTMATTER_TOO_LONG",
            f"frontmatter 超出 Token 预算（{len(fm_block)} > 1024 字符），超长标准表须拆分至 references/",
        )

    scan_text = f"{meta.get('description', '')}\n{body[:2000]}" if meta else body[:2000]
    lowered = scan_text.lower()
    for pattern in INJECTION_PATTERNS:
        if pattern in lowered:
            add("warning", "INJECTION_RISK", f"描述/正文命中提示注入话术（{pattern!r}），请人工复核表述")
            break

    # 门禁声明只看正文：frontmatter 的 safety_level 取值本身带「人工确认」字样
    if safety_level.startswith(("L3", "L4")) and "人工确认" not in body:
        add("warning", "SAFETY_GATE", "L3/L4 写操作技能须在正文中声明人工确认门禁")

    has_attached = any(path.startswith(("references/", "scripts/", "assets/")) for path in file_names)
    if not has_attached:
        add("info", "NO_PROGRESSIVE_DISCLOSURE", "无 references/ 或 scripts/ 附加文件；可按渐进式披露规范拆分标准表与脚本")
    if len(body) > 20000:
        add("info", "LARGE_BODY", "正文超长（>20000 字符），建议把数据表拆分至 references/ 按需挂载")

    return issues


# ---------------------------------------------------------------------------
# 序列化与工具
# ---------------------------------------------------------------------------

def _file_stats(skill: AgentSkill) -> tuple[list[dict[str, Any]], int]:
    entries = [{"path": "SKILL.md", "size": len(skill.skill_md.encode("utf-8"))}]
    for path in sorted(skill.files or {}):
        content = skill.files[path]
        entries.append({"path": path, "size": len(content.encode("utf-8"))})
    return entries, sum(entry["size"] for entry in entries)


def _out(skill: AgentSkill, *, full: bool = False, favorite: bool = False) -> dict[str, Any]:
    entries, total_size = _file_stats(skill)
    data: dict[str, Any] = {
        "id": str(skill.id),
        "repo_id": str(skill.repo_id) if skill.repo_id else None,
        "name": skill.name,
        "description": skill.description,
        "author": skill.author,
        "provider": skill.provider,
        "tags": list(skill.tags or []),
        "version": skill.version,
        "safety_level": skill.safety_level,
        "category": skill.category,
        "source_type": skill.source_type,
        "source_detail": skill.source_detail,
        "enabled": bool(skill.enabled),
        "favorite": favorite,
        "file_count": len(entries),
        "total_size": total_size,
        "created_by": skill.created_by,
        "created_at": skill.created_at.isoformat() if skill.created_at else None,
        "updated_at": skill.updated_at.isoformat() if skill.updated_at else None,
    }
    if full:
        data["skill_md"] = skill.skill_md
        data["files"] = dict(skill.files or {})
    return data


def _favorite_ids(db: Session, user: User) -> set[uuid.UUID]:
    return {
        row.skill_id
        for row in db.query(AgentSkillFavorite.skill_id)
        .filter(AgentSkillFavorite.user_id == user.id)
        .all()
    }


def _get_skill(db: Session, skill_id: str) -> AgentSkill:
    try:
        skill_uuid = uuid.UUID(str(skill_id))
    except (TypeError, ValueError, AttributeError):
        _fail(404, "SKILL_NOT_FOUND", "技能不存在或已被卸载")
    skill = db.query(AgentSkill).filter(AgentSkill.id == skill_uuid).first()
    if skill is None:
        _fail(404, "SKILL_NOT_FOUND", "技能不存在或已被卸载")
    return skill


def _clean_path(raw: str) -> str:
    path = str(raw or "").replace("\\", "/").strip().lstrip("/")
    segments = [seg for seg in path.split("/") if seg not in ("", ".")]
    if not segments or any(seg == ".." for seg in segments):
        _fail(422, "SKILL_PATH_INVALID", "文件路径不合法（不允许 .. 或空路径）")
    return "/".join(segments)


def _is_junk(path: str) -> bool:
    segments = path.split("/")
    return segments[-1] in JUNK_FILE_NAMES or any(seg in JUNK_DIR_NAMES for seg in segments[:-1])


def _unwrap_single_folder(paths: list[str]) -> tuple[list[str], str | None]:
    """整包上传常带一层技能文件夹（my-skill/SKILL.md、my-skill/references/…）。

    当根目录没有 SKILL.md、且全部文件同属一个顶层目录、剥掉后根目录出现
    SKILL.md 时，剥掉这层目录并返回它（即技能名）。只传 references/x.md 这类
    补充文件时剥后没有 SKILL.md，保持原路径。
    """
    if not paths or "SKILL.md" in paths:
        return paths, None
    tops = {path.split("/", 1)[0] for path in paths}
    if len(tops) != 1 or any("/" not in path for path in paths):
        return paths, None
    wrapper = next(iter(tops))
    stripped = [path[len(wrapper) + 1:] for path in paths]
    if "SKILL.md" not in stripped:
        return paths, None
    return stripped, wrapper


def _check_capacity(skill_md: str, files: dict[str, str]) -> None:
    if len(files) + 1 > MAX_FILES:
        _fail(422, "SKILL_TOO_MANY_FILES", f"技能文件数量超过 {MAX_FILES} 个上限")
    total = len(skill_md.encode("utf-8")) + sum(
        len(content.encode("utf-8")) for content in files.values()
    )
    if total > MAX_TOTAL_BYTES:
        _fail(422, "SKILL_TOTAL_TOO_LARGE", "技能文件总量超过 8MB 上限")


def _read_upload(upload: UploadFile) -> bytes | None:
    """分块读取；超过单文件上限立即放弃（返回 None），不把超大请求体读进内存。"""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = upload.file.read(_READ_CHUNK)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_FILE_BYTES:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


def _zip_folder(name: str) -> str:
    folder = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    return folder or "skill"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# 请求模型
# ---------------------------------------------------------------------------

class SkillCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=2000)
    version: str = Field(default="v1.0.0", max_length=32)
    safety_level: str = Field(default="L1-辅助", max_length=32)
    category: str = Field(default="通用", max_length=64)
    tags: list[str] = Field(default_factory=list)
    author: str = Field(default="", max_length=128)
    provider: str = Field(default="", max_length=128)
    skill_md: str = Field(default="", max_length=400_000)


class SkillUpdate(BaseModel):
    description: str | None = Field(default=None, max_length=2000)
    version: str | None = Field(default=None, max_length=32)
    safety_level: str | None = Field(default=None, max_length=32)
    category: str | None = Field(default=None, max_length=64)
    tags: list[str] | None = None
    author: str | None = Field(default=None, max_length=128)
    provider: str | None = Field(default=None, max_length=128)
    skill_md: str | None = Field(default=None, max_length=400_000)
    enabled: bool | None = None


class FileSave(BaseModel):
    path: str = Field(min_length=1, max_length=256)
    content: str = Field(max_length=MAX_FILE_BYTES)


class BatchExportRequest(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=200)
    format: str = Field(default="zip", pattern="^(zip|json)$")


class InstallFromRepoRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)


class FavoriteUpdate(BaseModel):
    favorite: bool


# ---------------------------------------------------------------------------
# 端点：仓库与列表
# ---------------------------------------------------------------------------

@router.get("/repositories")
def list_repositories(
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    ensure_default_repository(db)
    repos = db.query(AgentSkillRepository).order_by(AgentSkillRepository.created_at).all()
    return [
        {
            "id": str(repo.id),
            "name": repo.name,
            "description": repo.description,
            "provider": repo.provider,
            "catalog_size": len(repo.catalog or []),
        }
        for repo in repos
    ]


@router.get("/repositories/{repo_id}/catalog")
def list_repository_catalog(
    repo_id: str,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    """仓库目录清单（不含 SKILL.md 正文，轻量）：带 installed 安装态。"""
    try:
        repo_uuid = uuid.UUID(str(repo_id))
    except (TypeError, ValueError, AttributeError):
        _fail(404, "SKILL_REPOSITORY_NOT_FOUND", "技能仓库不存在")
    repo = db.query(AgentSkillRepository).filter(AgentSkillRepository.id == repo_uuid).first()
    if repo is None:
        _fail(404, "SKILL_REPOSITORY_NOT_FOUND", "技能仓库不存在")
    installed = {row.name for row in db.query(AgentSkill.name).all()}
    return [
        {
            "name": entry.get("name", ""),
            "description": entry.get("description", ""),
            "version": entry.get("version", ""),
            "safety_level": entry.get("safety_level", ""),
            "category": entry.get("category", ""),
            "tags": list(entry.get("tags", [])),
            "installed": entry.get("name", "") in installed,
        }
        for entry in (repo.catalog or [])
    ]


@router.get("")
def list_skills(
    q: str = "",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ensure_default_repository(db)
    keyword = (q or "").strip().lower()
    favorites = _favorite_ids(db, user)
    items: list[dict[str, Any]] = []
    for skill in db.query(AgentSkill).order_by(AgentSkill.name).all():
        if keyword:
            hay = " ".join(
                [
                    skill.name,
                    skill.description or "",
                    skill.author or "",
                    skill.provider or "",
                    skill.category or "",
                    " ".join(skill.tags or []),
                ]
            ).lower()
            if keyword not in hay:
                continue
        items.append(_out(skill, favorite=skill.id in favorites))
    return items


# ---------------------------------------------------------------------------
# 端点：仓库注册
# ---------------------------------------------------------------------------

@router.post("/repositories/{repo_id}/install", status_code=201)
def install_from_repository(
    repo_id: str,
    payload: InstallFromRepoRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    try:
        repo_uuid = uuid.UUID(str(repo_id))
    except (TypeError, ValueError, AttributeError):
        _fail(404, "SKILL_REPOSITORY_NOT_FOUND", "技能仓库不存在")
    repo = db.query(AgentSkillRepository).filter(AgentSkillRepository.id == repo_uuid).first()
    if repo is None:
        _fail(404, "SKILL_REPOSITORY_NOT_FOUND", "技能仓库不存在")
    entry = next(
        (item for item in (repo.catalog or []) if item.get("name") == payload.name.strip()),
        None,
    )
    if entry is None:
        _fail(404, "SKILL_CATALOG_ENTRY_NOT_FOUND", "仓库目录中没有该技能")

    skill = db.query(AgentSkill).filter(AgentSkill.name == entry["name"]).first()
    if skill is None:
        skill = AgentSkill(
            name=entry["name"],
            source_type="repo",
            created_by=admin.username,
            skill_md=entry.get("skill_md", ""),
        )
        db.add(skill)
    # 幂等升级：按仓库条目原地更新（版本/内容对齐仓库；本地修改被覆盖）
    skill.repo_id = repo.id
    skill.source_type = "repo"
    skill.source_detail = f"仓库 · {repo.name}"
    skill.description = entry.get("description", "")
    skill.author = entry.get("author", "")
    skill.provider = entry.get("provider", "")
    skill.tags = list(entry.get("tags", []))
    skill.version = entry.get("version", "v1.0.0")
    skill.safety_level = entry.get("safety_level", "L1-辅助")
    skill.category = entry.get("category", "通用")
    skill.skill_md = entry.get("skill_md", "")
    skill.files = dict(entry.get("files", {}))
    db.commit()
    db.refresh(skill)
    return _out(skill, full=True)


# ---------------------------------------------------------------------------
# 端点：新建 / 上传 / 编辑 / 卸载
# ---------------------------------------------------------------------------

@router.post("", status_code=201)
def create_skill(
    payload: SkillCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    name = payload.name.strip()
    _require_valid_name(name)
    if db.query(AgentSkill).filter(AgentSkill.name == name).first() is not None:
        _fail(409, "SKILL_NAME_CONFLICT", "技能名已存在，请更换名称或上传合并到该技能")

    provided_md = payload.skill_md.strip("\ufeff \t\r\n")
    skill_md = provided_md or default_skill_md(
        name,
        payload.description.strip(),
        payload.version.strip() or "v1.0.0",
        payload.safety_level,
        payload.category,
    )
    # 表单值为基线；粘贴的 SKILL.md frontmatter 里出现的字段以 frontmatter 为准
    columns: dict[str, Any] = {
        "description": payload.description.strip(),
        "author": payload.author.strip(),
        "provider": payload.provider.strip(),
        "tags": [tag.strip()[:32] for tag in payload.tags if tag.strip()][:20],
        "version": payload.version.strip() or "v1.0.0",
        "safety_level": payload.safety_level,
        "category": payload.category.strip() or "通用",
    }
    if provided_md:
        columns.update(frontmatter_metadata(provided_md))
    if not columns["description"]:
        columns["description"] = f"技能 {name}"
    _check_capacity(skill_md, {})

    skill = AgentSkill(
        name=name,
        source_type="created",
        source_detail="手动新建",
        skill_md=skill_md,
        files={},
        created_by=admin.username,
        **columns,
    )
    db.add(skill)
    db.commit()
    db.refresh(skill)
    return _out(skill, full=True)


@router.post("/upload", status_code=201)
def upload_skill(
    files: list[UploadFile] = File(...),
    paths: list[str] = Form(...),
    name: str = Form(...),
    description: str = Form(""),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """上传技能：multipart 多文件 + 相对路径（浏览器 webkitRelativePath）。

    目标技能不存在则创建（source_type=upload）；存在则合并（同路径覆盖）。
    包裹目录自动剥离；二进制/超限/系统杂项文件逐个跳过并在 ``skipped`` 里
    回报，不让一个 PNG 拖垮整包；SKILL.md frontmatter 同步到列表元数据。
    """
    skill_name = name.strip()
    if not files or len(files) != len(paths):
        _fail(422, "SKILL_FILE_UPLOAD_MISMATCH", "上传的文件与路径数量不一致")
    if len(files) > MAX_FILES:
        _fail(422, "SKILL_TOO_MANY_FILES", f"一次最多上传 {MAX_FILES} 个文件")
    existing = db.query(AgentSkill).filter(AgentSkill.name == skill_name).first()
    if existing is None:
        _require_valid_name(skill_name)

    normalized: list[tuple[str, str]] = []
    skipped: list[dict[str, str]] = []
    for upload, raw_path in zip(files, paths):
        path = _clean_path(raw_path)
        if _is_junk(path):
            skipped.append({"path": path, "reason": "ignored"})
            continue
        raw = _read_upload(upload)
        if raw is None:
            skipped.append({"path": path, "reason": "too_large"})
            continue
        try:
            content = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            skipped.append({"path": path, "reason": "binary"})
            continue
        normalized.append((path, content))
    if not normalized:
        _fail(422, "SKILL_UPLOAD_EMPTY", "没有可导入的文件（全部被忽略或为不支持的二进制文件）")

    unwrapped, wrapper = _unwrap_single_folder([path for path, _ in normalized])
    if wrapper:
        normalized = list(zip(unwrapped, [content for _, content in normalized]))

    skill_md_new = next((content for path, content in normalized if path == "SKILL.md"), None)
    base_md = skill_md_new if skill_md_new is not None else (
        existing.skill_md if existing is not None else ""
    )
    merged_files = dict(existing.files or {}) if existing is not None else {}
    merged_files.update({path: content for path, content in normalized if path != "SKILL.md"})
    _check_capacity(base_md, merged_files)

    metadata = frontmatter_metadata(base_md)
    if existing is None:
        skill = AgentSkill(
            name=skill_name,
            source_type="upload",
            source_detail="本地 · 直接上传",
            created_by=admin.username,
            skill_md=base_md,
            files=merged_files,
            description=description.strip() or metadata.get("description") or f"本地上传技能 {skill_name}",
            author=metadata.get("author", ""),
            provider=metadata.get("provider", ""),
            tags=metadata.get("tags", []),
            version=metadata.get("version", "v1.0.0"),
            safety_level=metadata.get("safety_level", "L1-辅助"),
            category=metadata.get("category", "通用"),
        )
        db.add(skill)
    else:
        skill = existing
        # JSON 列整体重建再赋值（共享内层原地改写会被 ORM 判等省略 UPDATE）
        skill.files = merged_files
        if skill_md_new is not None:
            skill.skill_md = skill_md_new
        _apply_metadata(skill, metadata)
    db.commit()
    db.refresh(skill)
    out = _out(skill, full=True)
    out["skipped"] = skipped
    out["wrapper"] = wrapper
    return out


@router.post("/batch-export")
def batch_export(
    payload: BatchExportRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """导出技能包：zip（每个技能一个文件夹 + manifest.json，可直接解压再上传）
    或 JSON bundle（format=json，留档/迁移用）。"""
    seen: list[str] = []
    for raw_id in payload.ids:
        if raw_id not in seen:
            seen.append(raw_id)
    skills = [_get_skill(db, raw_id) for raw_id in seen]
    favorites = _favorite_ids(db, user)

    if payload.format == "json":
        return {
            "format": "agent-skills-bundle",
            "format_version": 1,
            "exported_at": _now_iso(),
            "skills": [_out(skill, full=True, favorite=skill.id in favorites) for skill in skills],
        }

    manifest_skills: list[dict[str, Any]] = []
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for skill in skills:
            folder = _zip_folder(skill.name)
            entries, _total = _file_stats(skill)
            exported_paths: list[str] = []
            for entry in entries:
                try:
                    path = _clean_path(entry["path"])
                except HTTPException:
                    continue
                content = skill.skill_md if path == "SKILL.md" else (skill.files or {}).get(path, "")
                archive.writestr(f"{folder}/{path}", content)
                exported_paths.append(path)
            manifest_skills.append(
                {
                    "name": skill.name,
                    "version": skill.version,
                    "description": skill.description,
                    "safety_level": skill.safety_level,
                    "category": skill.category,
                    "tags": list(skill.tags or []),
                    "author": skill.author,
                    "provider": skill.provider,
                    "dependencies": dependency_names(skill.skill_md),
                    "files": exported_paths,
                }
            )
        manifest = {
            "format": "agent-skills-bundle",
            "format_version": 1,
            "exported_at": _now_iso(),
            "skills": manifest_skills,
        }
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    filename = f"agent-skills-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}.zip"
    return Response(
        content=buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/dependencies")
def dependency_graph(db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    """依赖编排：全部已安装技能的 frontmatter dependencies → 图。

    - ``edges``：from → to，``missing`` 标记 to 未安装；
    - ``missing`` / ``missing_sources``：缺失的依赖名，以及哪些仓库目录能装；
    - ``order``：拓扑序（被依赖者在前，即推荐安装/加载顺序）；
    - ``cycles`` / ``cyclic``：DFS 找到的环与处于环上（或依赖环）的技能。
    """
    skills = db.query(AgentSkill).order_by(AgentSkill.name).all()
    installed = {skill.name for skill in skills}
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    adjacency: dict[str, set[str]] = {skill.name: set() for skill in skills}
    indegree: dict[str, int] = {skill.name: 0 for skill in skills}
    for skill in skills:
        deps = dependency_names(skill.skill_md)
        nodes.append(
            {
                "name": skill.name,
                "version": skill.version,
                "category": skill.category,
                "dependencies": deps,
            }
        )
        for dep in deps:
            missing = dep not in installed
            edges.append({"from": skill.name, "to": dep, "missing": missing})
            if not missing and dep != skill.name and skill.name not in adjacency[dep]:
                adjacency[dep].add(skill.name)
                indegree[skill.name] += 1

    # Kahn 拓扑序：入度为 0（不再依赖未就绪技能）的技能按名排序依次出队
    ready = sorted(name for name, degree in indegree.items() if degree == 0)
    order: list[str] = []
    while ready:
        current = ready.pop(0)
        order.append(current)
        for dependent in sorted(adjacency[current]):
            indegree[dependent] -= 1
            if indegree[dependent] == 0:
                ready.append(dependent)

    # 环枚举（DFS 三色标记）
    WHITE, GRAY, BLACK = 0, 1, 2
    color = {skill.name: WHITE for skill in skills}
    stack: list[str] = []
    cycles: list[list[str]] = []
    direct: dict[str, list[str]] = {}
    for skill in skills:
        direct[skill.name] = [dep for dep in dependency_names(skill.skill_md) if dep in installed]

    def visit(node: str) -> None:
        color[node] = GRAY
        stack.append(node)
        for nxt in direct[node]:
            if color[nxt] == BLACK:
                continue
            if color[nxt] == GRAY:
                cycles.append(stack[stack.index(nxt):] + [nxt])
                continue
            visit(nxt)
        stack.pop()
        color[node] = BLACK

    for skill in sorted(direct):
        if color[skill] == WHITE:
            visit(skill)

    missing_names = sorted({edge["to"] for edge in edges if edge["missing"]})
    sources: dict[str, list[dict[str, str]]] = {}
    for repo in db.query(AgentSkillRepository).order_by(AgentSkillRepository.created_at).all():
        for entry in repo.catalog or []:
            entry_name = entry.get("name", "")
            if entry_name in missing_names:
                sources.setdefault(entry_name, []).append(
                    {
                        "repo_id": str(repo.id),
                        "repo_name": repo.name,
                        "version": entry.get("version", ""),
                    }
                )

    return {
        "nodes": nodes,
        "edges": edges,
        "missing": missing_names,
        "missing_sources": sources,
        "cycles": cycles,
        "cyclic": sorted(installed - set(order)),
        "order": order,
    }


# ---------------------------------------------------------------------------
# 端点：单技能
# ---------------------------------------------------------------------------

@router.get("/{skill_id}/files")
def list_skill_files(
    skill_id: str,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    skill = _get_skill(db, skill_id)
    entries, _total = _file_stats(skill)
    return entries


@router.get("/{skill_id}/file")
def read_skill_file(
    skill_id: str,
    path: str,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    skill = _get_skill(db, skill_id)
    clean = _clean_path(path)
    if clean == "SKILL.md":
        return {"path": "SKILL.md", "content": skill.skill_md}
    content = (skill.files or {}).get(clean)
    if content is None:
        _fail(404, "SKILL_FILE_NOT_FOUND", "文件不存在")
    return {"path": clean, "content": content}


@router.put("/{skill_id}/file")
def save_skill_file(
    skill_id: str,
    payload: FileSave,
    db: Session = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    """在线编辑保存：SKILL.md 写回 skill_md 列并同步元数据，其余写回 files 映射。"""
    skill = _get_skill(db, skill_id)
    clean = _clean_path(payload.path)
    if len(payload.content.encode("utf-8")) > MAX_FILE_BYTES:
        _fail(422, "SKILL_FILE_TOO_LARGE", "文件超过 512KB 上限")
    if clean == "SKILL.md":
        skill.skill_md = payload.content
        _apply_metadata(skill, frontmatter_metadata(payload.content))
    else:
        files = dict(skill.files or {})
        files[clean] = payload.content
        _check_capacity(skill.skill_md, files)
        skill.files = files
    db.commit()
    db.refresh(skill)
    return _out(skill)


@router.put("/{skill_id}/favorite")
def set_favorite(
    skill_id: str,
    payload: FavoriteUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """收藏/取消收藏（个人数据，登录用户即可）。"""
    skill = _get_skill(db, skill_id)
    row = db.get(AgentSkillFavorite, {"user_id": user.id, "skill_id": skill.id})
    if payload.favorite and row is None:
        db.add(AgentSkillFavorite(user_id=user.id, skill_id=skill.id))
    elif not payload.favorite and row is not None:
        db.delete(row)
    db.commit()
    return {"skill_id": str(skill.id), "favorite": payload.favorite}


@router.post("/{skill_id}/validate")
def validate_skill(
    skill_id: str,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    skill = _get_skill(db, skill_id)
    other_names = {
        row.name
        for row in db.query(AgentSkill.name).filter(AgentSkill.id != skill.id).all()
    }
    entries, _total = _file_stats(skill)
    issues = validate_skill_text(
        skill.name,
        skill.skill_md,
        [entry["path"] for entry in entries],
        skill.safety_level,
        other_names,
    )
    return {
        "skill_id": str(skill.id),
        "name": skill.name,
        "valid": not any(issue["level"] == "error" for issue in issues),
        "issues": issues,
    }


@router.patch("/{skill_id}")
def update_skill(
    skill_id: str,
    payload: SkillUpdate,
    db: Session = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    skill = _get_skill(db, skill_id)
    if payload.description is not None:
        skill.description = payload.description.strip()
    if payload.version is not None and payload.version.strip():
        skill.version = payload.version.strip()
    if payload.safety_level is not None and payload.safety_level.strip():
        skill.safety_level = payload.safety_level.strip()
    if payload.category is not None and payload.category.strip():
        skill.category = payload.category.strip()
    if payload.tags is not None:
        skill.tags = list(payload.tags)
    if payload.author is not None:
        skill.author = payload.author.strip()
    if payload.provider is not None:
        skill.provider = payload.provider.strip()
    if payload.skill_md is not None:
        _check_capacity(payload.skill_md, dict(skill.files or {}))
        skill.skill_md = payload.skill_md
        _apply_metadata(skill, frontmatter_metadata(payload.skill_md))
    if payload.enabled is not None:
        skill.enabled = payload.enabled
    db.commit()
    db.refresh(skill)
    return _out(skill, full=True)


@router.delete("/{skill_id}", status_code=204)
def uninstall_skill(
    skill_id: str,
    db: Session = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    skill = _get_skill(db, skill_id)
    # 收藏行显式清理（外键已有级联，这里不依赖数据库是否启用外键约束）
    db.query(AgentSkillFavorite).filter(AgentSkillFavorite.skill_id == skill.id).delete(
        synchronize_session=False
    )
    db.delete(skill)
    db.commit()
    return None
