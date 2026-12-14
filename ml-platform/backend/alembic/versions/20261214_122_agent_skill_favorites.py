# -*- coding: utf-8 -*-
"""智能体技能管理二期（迁移 _122）：按用户收藏表 + 仓库种子版本列。

- agent_skill_favorites：用户 × 技能 复合主键，外键级联删除（卸载技能或
  删除用户时收藏行自动清理）；
- agent_skill_repositories.seeded_version：记录已播种的目录版本——播种只补装
  「版本号大于本值」的新条目，用户卸载过的条目不会被重新装回。存量仓库由
  _121 期代码整目录播种，升级时回填为 1。
不动既有技能数据。SQLite batch；PG 原生。
"""
import sqlalchemy as sa
from alembic import op

revision = "20261214_122"
down_revision = "20261214_121"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "agent_skill_repositories",
        sa.Column("seeded_version", sa.Integer(), nullable=False, server_default="0"),
    )
    op.execute("UPDATE agent_skill_repositories SET seeded_version = 1")
    op.create_table(
        "agent_skill_favorites",
        sa.Column(
            "user_id", sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True, nullable=False,
        ),
        sa.Column(
            "skill_id", sa.Uuid(),
            sa.ForeignKey("agent_skills.id", ondelete="CASCADE"),
            primary_key=True, nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("agent_skill_favorites")
    with op.batch_alter_table("agent_skill_repositories") as batch:
        batch.drop_column("seeded_version")
