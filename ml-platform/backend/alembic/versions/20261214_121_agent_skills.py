# -*- coding: utf-8 -*-
"""智能体技能管理（智能体中心 / 已安装技能）：仓库与技能两表（迁移 _121）。

技能仓库（agent_skill_repositories）承载技能目录 catalog JSON；已安装技能
（agent_skills）存 SKILL.md 全文与附加文件（files JSON：path → content）。
不动数据。SQLite batch；PG 原生。
"""
import sqlalchemy as sa
from alembic import op

revision = "20261214_121"
down_revision = "20261211_120"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_skill_repositories",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("provider", sa.String(length=128), nullable=False),
        sa.Column("catalog", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("name", name="uq_agent_skill_repositories_name"),
    )
    op.create_table(
        "agent_skills",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "repo_id", sa.Uuid(),
            sa.ForeignKey("agent_skill_repositories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("author", sa.String(length=128), nullable=False),
        sa.Column("provider", sa.String(length=128), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.Column("safety_level", sa.String(length=32), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("source_detail", sa.String(length=128), nullable=False),
        sa.Column("skill_md", sa.Text(), nullable=False),
        sa.Column("files", sa.JSON(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "source_type IN ('created','repo','upload')",
            name="ck_agent_skills_source_type",
        ),
    )
    op.create_index(
        "ix_agent_skills_name", "agent_skills", ["name"], unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_agent_skills_name", table_name="agent_skills")
    op.drop_table("agent_skills")
    op.drop_table("agent_skill_repositories")
