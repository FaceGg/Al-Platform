# -*- coding: utf-8 -*-
"""智能体技能管理 API（智能体中心 / 已安装技能，2026-12-14 用户需求）。

管理面端点组：列表/搜索、新建、上传（多文件带相对路径）、从仓库注册、
文件树/文件内容读写（在线编辑）、规范校验（SKILL.md v1）、批量导出、
卸载、依赖编排（frontmatter dependencies 解析成图 + 缺失检测）。

授权口径与公告管理一致（模块 docstring 见 app/models/agent_skill.py）：
读 = 登录用户（get_current_user），写 = 系统管理员（get_current_admin）。
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.agent_skills_seed import ensure_default_repository
from app.api.auth import get_current_user
from app.api.users import get_current_admin
from app.database import get_db
from app.models.agent_skill import AgentSkill, AgentSkillRepository
from app.models.user import User

router = APIRouter(prefix="/api/agent-skills", tags=["agent-skills"])

# 体积上限：单文件 512KB / 单技能总量 8MB / 文件数 200（含 SKILL.md）
MAX_FILE_BYTES = 512 * 1024
MAX_TOTAL_BYTES = 8 * 1024 * 1024
MAX_FILES = 200

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,127}$")
SEMVER_RE = re.compile(r"^v?\d+\.\d+\.\d+$")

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


# ---------------------------------------------------------------------------
# frontmatter 解析（无 pyyaml 依赖：标量 + block list + inline list）
# ---------------------------------------------------------------------------

def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """解析 SKILL.md 头部 frontmatter。返回 (meta, body)；无 frontmatter 时
    返回 ({}, 原文)。支持标量、`- item` block list 与 `[a, b]` inline list。"""
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    end = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end = idx
            break
    if end is None:
        return {}, text
    meta: dict[str, Any] = {}
    current_key: str | None = None
    for line in lines[1:end]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("- ") and current_key is not None:
            existing = meta.setdefault(current_key, [])
            if not isinstance(existing, list):
                continue
            existing.append(stripped[2:].strip().strip("'\""))
            continue
        if ":" not in stripped:
            continue
        key, _, raw_value = stripped.partition(":")
        key = key.strip()
        raw_value = raw_value.strip()
        if raw_value.startswith("[") and raw_value.endswith("]"):
            items = [item.strip().strip("'\"") for item in raw_value[1:-1].split(",")]
            meta[key] = [item for item in items if item]
            current_key = key
        elif raw_value == "":
            meta[key] = []
            current_key = key
        else:
            meta[key] = raw_value.strip("'\"")
            current_key = key
    body = "\n".join(lines[end + 1:]).lstrip("\n")
    return meta, body


def _frontmatter_block(text: str) -> str:
    if not text.startswith("---"):
        return ""
    lines = text.splitlines()
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            return "\n".join(lines[: idx + 1])
    return ""


def default_skill_md(name: str, description: str, version: str, safety_level: str, category: str) -> str:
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
        if fm_name and not NAME_RE.match(fm_name):
            add("error", "NAME_NOT_KEBAB", f"名称 {fm_name!r} 不符合 kebab-case 规范（小写字母/数字/连字符）")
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
        add("warning", "FRONTMATTER_TOO_LONG", f"frontmatter 超出 Token 预算（{len(fm_block)} > 1024 字符），超长标准表须拆分至 references/")

    scan_text = f"{meta.get('description', '')}\n{body[:2000]}" if meta else body[:2000]
    lowered = scan_text.lower()
    for pattern in INJECTION_PATTERNS:
        if pattern in lowered:
            add("warning", "INJECTION_RISK", f"描述/正文命中提示注入话术（{pattern!r}），请人工复核表述")
            break

    if safety_level.startswith(("L3", "L4")) and "人工确认" not in body:
        add("warning", "SAFETY_GATE", "L3/L4 写操作技能须在正文中声明人工确认门禁")

    has_attached = any(p.startswith(("references/", "scripts/")) for p in file_names)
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


def _out(skill: AgentSkill, *, full: bool = False) -> dict[str, Any]:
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


def _get_skill(db: Session, skill_id: str) -> AgentSkill:
    try:
        skill_uuid = uuid.UUID(str(skill_id))
    except (TypeError, ValueError, AttributeError):
        raise HTTPException(status_code=404, detail="SKILL_NOT_FOUND")
    skill = db.query(AgentSkill).filter(AgentSkill.id == skill_uuid).first()
    if skill is None:
        raise HTTPException(status_code=404, detail="SKILL_NOT_FOUND")
    return skill


def _clean_path(raw: str) -> str:
    path = str(raw or "").replace("\\", "/").strip().lstrip("/")
    segments = [seg for seg in path.split("/") if seg not in ("", ".")]
    if any(seg == ".." for seg in segments):
        raise HTTPException(status_code=422, detail="PATH_INVALID")
    path = "/".join(segments)
    if not path:
        raise HTTPException(status_code=422, detail="PATH_INVALID")
    return path


def _check_capacity_dict(files: dict[str, str], incoming: list[tuple[str, str]]) -> None:
    """容量校验：只读入参 dict，不做任何写操作（供上传/新建文件前置校验）。"""
    existing_total = sum(len(value.encode("utf-8")) for value in files.values())
    incoming_total = 0
    for _path, content in incoming:
        size = len(content.encode("utf-8"))
        if size > MAX_FILE_BYTES:
            raise HTTPException(status_code=422, detail="FILE_TOO_LARGE")
        incoming_total += size
    replaced = {path for path, _ in incoming if path in files}
    if len(files) - len(replaced) + len(incoming) > MAX_FILES:
        raise HTTPException(status_code=422, detail="TOO_MANY_FILES")
    replaced_bytes = sum(len(files[path].encode("utf-8")) for path in replaced)
    if existing_total - replaced_bytes + incoming_total > MAX_TOTAL_BYTES:
        raise HTTPException(status_code=422, detail="TOTAL_TOO_LARGE")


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
    skill_md: str = Field(default="", max_length=200_000)


class SkillUpdate(BaseModel):
    description: str | None = Field(default=None, max_length=2000)
    version: str | None = Field(default=None, max_length=32)
    safety_level: str | None = Field(default=None, max_length=32)
    category: str | None = Field(default=None, max_length=64)
    tags: list[str] | None = None
    author: str | None = Field(default=None, max_length=128)
    provider: str | None = Field(default=None, max_length=128)
    skill_md: str | None = Field(default=None, max_length=200_000)
    enabled: bool | None = None


class FileSave(BaseModel):
    path: str = Field(min_length=1, max_length=256)
    content: str = Field(max_length=MAX_FILE_BYTES)


class BatchExportRequest(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=200)


class InstallFromRepoRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)


# ---------------------------------------------------------------------------
# 端点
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
        raise HTTPException(status_code=404, detail="REPOSITORY_NOT_FOUND")
    repo = db.query(AgentSkillRepository).filter(AgentSkillRepository.id == repo_uuid).first()
    if repo is None:
        raise HTTPException(status_code=404, detail="REPOSITORY_NOT_FOUND")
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
    _user: User = Depends(get_current_user),
):
    ensure_default_repository(db)
    query = db.query(AgentSkill)
    keyword = (q or "").strip().lower()
    items = query.order_by(AgentSkill.name).all()
    if keyword:
        def _match(skill: AgentSkill) -> bool:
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
            return keyword in hay

        items = [skill for skill in items if _match(skill)]
    return [_out(skill) for skill in items]


@router.post("", status_code=201)
def create_skill(
    payload: SkillCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    name = payload.name.strip()
    if not name or any(sep in name for sep in ("/", "\\")):
        raise HTTPException(status_code=422, detail="NAME_INVALID")
    if db.query(AgentSkill).filter(AgentSkill.name == name).first() is not None:
        raise HTTPException(status_code=409, detail="NAME_CONFLICT")
    skill_md = payload.skill_md.strip() or default_skill_md(
        name, payload.description.strip(), payload.version, payload.safety_level, payload.category
    )
    skill = AgentSkill(
        name=name,
        description=payload.description.strip(),
        author=payload.author.strip(),
        provider=payload.provider.strip(),
        tags=list(payload.tags),
        version=payload.version.strip() or "v1.0.0",
        safety_level=payload.safety_level,
        category=payload.category,
        source_type="created",
        source_detail="手动新建",
        skill_md=skill_md,
        files={},
        created_by=admin.username,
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

    目标技能不存在则创建（source_type=upload）；存在则合并文件（SKILL.md
    覆盖 skill_md 列）。名称沿用既有技能时版本/描述保持不变。
    """
    name = name.strip()
    if not name or any(sep in name for sep in ("/", "\\")):
        raise HTTPException(status_code=422, detail="NAME_INVALID")
    if len(files) != len(paths) or not files:
        raise HTTPException(status_code=422, detail="UPLOAD_MISMATCH")
    if len(files) > MAX_FILES:
        raise HTTPException(status_code=422, detail="TOO_MANY_FILES")

    incoming: list[tuple[str, str]] = []
    total = 0
    for upload, raw_path in zip(files, paths):
        path = _clean_path(raw_path)
        raw = upload.file.read()
        if len(raw) > MAX_FILE_BYTES:
            raise HTTPException(status_code=422, detail="FILE_TOO_LARGE")
        total += len(raw)
        if total > MAX_TOTAL_BYTES:
            raise HTTPException(status_code=422, detail="TOTAL_TOO_LARGE")
        try:
            content = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(status_code=422, detail="FILE_NOT_UTF8")
        incoming.append((path, content))

    # 全部校验通过后才落任何写操作（失败不留半截会话状态）
    skill = db.query(AgentSkill).filter(AgentSkill.name == name).first()
    skill_md_override = None
    rest: list[tuple[str, str]] = []
    for path, content in incoming:
        if path == "SKILL.md":
            skill_md_override = content
        else:
            rest.append((path, content))
    existing_files = dict(skill.files or {}) if skill else {}
    _check_capacity_dict(existing_files, rest)
    if skill is None:
        skill = AgentSkill(
            name=name,
            description=description.strip() or f"本地上传技能 {name}",
            source_type="upload",
            source_detail="本地 · 直接上传",
            files={},
            created_by=admin.username,
        )
        db.add(skill)
    else:
        skill.files = dict(existing_files)
    merged = skill.files or {}
    for path, content in rest:
        merged[path] = content
    skill.files = merged
    if skill_md_override is not None:
        skill.skill_md = skill_md_override
    db.commit()
    db.refresh(skill)
    return _out(skill, full=True)


@router.post("/batch-export")
def batch_export(
    payload: BatchExportRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    skills: list[dict[str, Any]] = []
    for raw_id in payload.ids:
        skill = _get_skill(db, raw_id)
        skills.append(_out(skill, full=True))
    return {
        "format": "agent-skills-bundle",
        "format_version": 1,
        "exported_at": _now_iso(),
        "skills": skills,
    }


@router.post("/repositories/{repo_id}/install", status_code=201)
def install_from_repository(
    repo_id: str,
    payload: InstallFromRepoRequest,
    db: Session = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    try:
        repo_uuid = uuid.UUID(str(repo_id))
    except (TypeError, ValueError, AttributeError):
        raise HTTPException(status_code=404, detail="REPOSITORY_NOT_FOUND")
    repo = db.query(AgentSkillRepository).filter(AgentSkillRepository.id == repo_uuid).first()
    if repo is None:
        raise HTTPException(status_code=404, detail="REPOSITORY_NOT_FOUND")
    entry = next(
        (item for item in (repo.catalog or []) if item.get("name") == payload.name.strip()),
        None,
    )
    if entry is None:
        raise HTTPException(status_code=404, detail="CATALOG_ENTRY_NOT_FOUND")

    skill = db.query(AgentSkill).filter(AgentSkill.name == entry["name"]).first()
    if skill is None:
        skill = AgentSkill(
            repo_id=repo.id,
            name=entry["name"],
            description=entry.get("description", ""),
            author=entry.get("author", ""),
            provider=entry.get("provider", ""),
            tags=list(entry.get("tags", [])),
            version=entry.get("version", "v1.0.0"),
            safety_level=entry.get("safety_level", "L1-辅助"),
            category=entry.get("category", "通用"),
            source_type="repo",
            source_detail=f"仓库 · {repo.name}",
            skill_md=entry.get("skill_md", ""),
            files=dict(entry.get("files", {})),
            created_by=_admin.username,
        )
        db.add(skill)
    else:
        # 幂等升级：按仓库条目原地更新（版本号/内容对齐仓库）
        skill.repo_id = repo.id
        skill.version = entry.get("version", skill.version)
        skill.skill_md = entry.get("skill_md", skill.skill_md)
        skill.files = dict(entry.get("files", {}))
        skill.description = entry.get("description", skill.description)
        skill.safety_level = entry.get("safety_level", skill.safety_level)
        skill.category = entry.get("category", skill.category)
        skill.tags = list(entry.get("tags", []))
    db.commit()
    db.refresh(skill)
    return _out(skill, full=True)


@router.get("/dependencies")
def dependency_graph(
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    skills = db.query(AgentSkill).order_by(AgentSkill.name).all()
    installed = {skill.name for skill in skills}
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    for skill in skills:
        meta, _ = parse_frontmatter(skill.skill_md)
        raw_deps = meta.get("dependencies")
        deps = [str(d).strip() for d in raw_deps] if isinstance(raw_deps, list) else []
        nodes.append(
            {
                "name": skill.name,
                "version": skill.version,
                "category": skill.category,
                "dependencies": deps,
            }
        )
        for dep in deps:
            edges.append({"from": skill.name, "to": dep, "missing": dep not in installed})

    # 环检测（DFS 三色标记）
    WHITE, GRAY, BLACK = 0, 1, 2
    color = {node["name"]: WHITE for node in nodes}
    adj = {node["name"]: [e["to"] for e in edges if e["from"] == node["name"]] for node in nodes}
    cycles: list[list[str]] = []
    for start in sorted(adj):
        if color[start] != WHITE:
            continue
        stack: list[str] = []
        def _visit(node: str) -> None:
            color[node] = GRAY
            stack.append(node)
            for nxt in adj.get(node, []):
                if nxt not in color or color.get(nxt, BLACK) == BLACK:
                    continue
                if color[nxt] == GRAY:
                    cycle = stack[stack.index(nxt):] + [nxt]
                    cycles.append(cycle)
                    continue
                _visit(nxt)
            stack.pop()
            color[node] = BLACK
        _visit(start)

    return {
        "nodes": nodes,
        "edges": edges,
        "missing": sorted({edge["to"] for edge in edges if edge["missing"]}),
        "cycles": cycles,
    }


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
        raise HTTPException(status_code=404, detail="FILE_NOT_FOUND")
    return {"path": clean, "content": content}


@router.put("/{skill_id}/file")
def save_skill_file(
    skill_id: str,
    payload: FileSave,
    db: Session = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    """在线编辑保存：SKILL.md 写回 skill_md 列，其余写回 files 映射。"""
    skill = _get_skill(db, skill_id)
    clean = _clean_path(payload.path)
    if len(payload.content.encode("utf-8")) > MAX_FILE_BYTES:
        raise HTTPException(status_code=422, detail="FILE_TOO_LARGE")
    if clean == "SKILL.md":
        skill.skill_md = payload.content
    else:
        files = dict(skill.files or {})
        if clean not in files:
            _check_capacity_dict(files, [(clean, payload.content)])
        files[clean] = payload.content
        skill.files = files
    db.commit()
    db.refresh(skill)
    return _out(skill)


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
        skill.safety_level = payload.safety_level
    if payload.category is not None and payload.category.strip():
        skill.category = payload.category
    if payload.tags is not None:
        skill.tags = list(payload.tags)
    if payload.author is not None:
        skill.author = payload.author.strip()
    if payload.provider is not None:
        skill.provider = payload.provider.strip()
    if payload.skill_md is not None:
        skill.skill_md = payload.skill_md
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
    db.delete(skill)
    db.commit()
    return None
