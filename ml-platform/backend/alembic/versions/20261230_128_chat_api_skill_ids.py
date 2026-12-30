# -*- coding: utf-8 -*-
"""对话 API 技能绑定（迁移 _128，2026-12-30）：platform_apis 加 skill_ids。

skill_ids JSON（可空）：对话 API 发布条目绑定的技能 id 列表（≤5，发布弹窗
勾选）——invoke 时按运行时契约把技能文档注入 system（与 AI 对话注入同源）。
空 = 不带技能（行为与既往完全一致）。

加列，不动数据。SQLite batch；PG 原生 ALTER。
"""
import sqlalchemy as sa
from alembic import op

revision = "20261230_128"
down_revision = "20261224_127"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("platform_apis") as batch:
        batch.add_column(sa.Column("skill_ids", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("platform_apis") as batch:
        batch.drop_column("skill_ids")
