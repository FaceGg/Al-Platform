# -*- coding: utf-8 -*-
"""已安装技能运行时接入（迁移 _123）：使用统计两列。

- agent_skills.use_count：Integer 非空，server_default 0——智能体任务 / AI
  对话每次实际注入 +1（skill_runtime.mark_skills_used）；
- agent_skills.last_used_at：DateTime 可空，naive UTC（与
  model_registry.last_used_at 同口径）。
不动既有技能数据；SQLite batch；PG 原生 ALTER。
"""
import sqlalchemy as sa
from alembic import op

revision = "20261214_123"
down_revision = "20261214_122"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("agent_skills") as batch:
        batch.add_column(
            sa.Column("use_count", sa.Integer(), nullable=False, server_default="0")
        )
        batch.add_column(sa.Column("last_used_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("agent_skills") as batch:
        batch.drop_column("last_used_at")
        batch.drop_column("use_count")
