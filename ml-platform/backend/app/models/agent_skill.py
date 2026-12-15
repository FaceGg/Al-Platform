# -*- coding: utf-8 -*-
"""智能体技能管理（2026-12-14 用户需求）。

「智能体中心 / 已安装技能」页的数据模型：技能仓库（如 2026K-04 工业技能库）、
已安装技能、按用户的技能收藏三表。技能本体 = SKILL.md + 附加文件
（references/、scripts/），全部以 UTF-8 文本落库（files JSON 映射
path → content），体积上限由 API 层约束（单文件 ≤512KB、总量 ≤8MB、
文件数 ≤200）。

授权口径与公告管理一致：读 = 登录用户，写 = 系统管理员（get_current_admin）；
收藏是个人数据，登录用户可改自己的。本批只做管理面，不接智能体运行链
（S1–S4 运行时集成留作后续）。
"""

import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class AgentSkillRepository(Base):
    """技能仓库：技能目录（catalog）的载体，从仓库注册/更新的来源。"""

    __tablename__ = "agent_skill_repositories"
    __table_args__ = (
        # 名称与迁移中的约束名一致（alembic check 零漂移口径）
        UniqueConstraint("name", name="uq_agent_skill_repositories_name"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(128), nullable=False)
    description = Column(Text, nullable=False, default="")
    provider = Column(String(128), nullable=False, default="")
    # 目录条目：[{name, description, version, safety_level, category, tags,
    #            author, provider, seed_version, skill_md, files}]
    catalog = Column(JSON, nullable=False, default=list)
    # 已播种的目录版本：播种只补装「版本号大于本值」的新条目——用户卸载过的
    # 条目不会被重新装回（卸载必须粘住）。
    seeded_version = Column(Integer, nullable=False, default=0, server_default="0")
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class AgentSkill(Base):
    """已安装技能：SKILL.md 全文 + 附加文件（path → content）。"""

    __tablename__ = "agent_skills"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('created','repo','upload')",
            name="ck_agent_skills_source_type",
        ),
        Index("ix_agent_skills_name", "name", unique=True),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    repo_id = Column(
        UUID(as_uuid=True),
        ForeignKey("agent_skill_repositories.id", ondelete="SET NULL"),
        nullable=True,
    )
    # 技能名（kebab-case slug），即 SKILL.md frontmatter 的 name，全库唯一
    # （规范校验的「名称冲突与遮蔽检查」依赖唯一约束兜底）。
    name = Column(String(128), nullable=False)
    description = Column(Text, nullable=False, default="")
    author = Column(String(128), nullable=False, default="")
    provider = Column(String(128), nullable=False, default="")
    tags = Column(JSON, nullable=False, default=list)
    version = Column(String(32), nullable=False, default="v1.0.0")
    # 安全分级：L1-辅助 / L2-平台治理 / L3-写操作（人工确认）/ L4-高危域
    safety_level = Column(String(32), nullable=False, default="L1-辅助")
    category = Column(String(64), nullable=False, default="通用")
    # 来源：created=手动新建 / repo=仓库注册 / upload=本地上传
    source_type = Column(String(32), nullable=False, default="created")
    # 来源细节展示文本（如「本地 · 直接上传」「仓库 · 2026K-04 工业技能库」）
    source_detail = Column(String(128), nullable=False, default="")
    skill_md = Column(Text, nullable=False, default="")
    files = Column(JSON, nullable=False, default=dict)
    enabled = Column(Boolean, nullable=False, default=True)
    # 运行时使用统计（2026-12-15 运行时接入）：智能体任务/AI 对话每次实际
    # 注入 +1；last_used_at 为 naive UTC（与 model_registry.last_used_at 同口径）
    use_count = Column(Integer, nullable=False, default=0, server_default="0")
    last_used_at = Column(DateTime, nullable=True)
    created_by = Column(String(128), nullable=False, default="")
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class AgentSkillFavorite(Base):
    """按用户的技能收藏（★）：个人数据，登录用户可增删自己的收藏行。"""

    __tablename__ = "agent_skill_favorites"

    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    skill_id = Column(
        UUID(as_uuid=True),
        ForeignKey("agent_skills.id", ondelete="CASCADE"),
        primary_key=True,
    )
    created_at = Column(DateTime, nullable=False, server_default=func.now())
