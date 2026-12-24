# -*- coding: utf-8 -*-
"""对话 API 生成参数（迁移 _127，2026-12-24）：platform_apis 加 gen_params。

gen_params JSON（可空）：对话 API 的生成参数配置——thinking_level（思考档位，
推理型模型选关闭可显著提速）/temperature/max_tokens；空 = 全跟随绑定档案与
全局缺省。发布弹窗可配，invoke 按优先级应用（请求 > 条目 > 档案 > 缺省）。

加列，不动数据。SQLite batch；PG 原生 ALTER。
"""
import sqlalchemy as sa
from alembic import op

revision = "20261224_127"
down_revision = "20261223_126"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("platform_apis") as batch:
        batch.add_column(sa.Column("gen_params", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("platform_apis") as batch:
        batch.drop_column("gen_params")
