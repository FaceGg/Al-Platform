# -*- coding: utf-8 -*-
"""标签列枚举值显示映射（label_columns.enum_mappings）。

「标签映射」功能：管理员可为每个枚举值建议一个更易识别的显示文本
（如 0 → 合格），标注员门户显示映射文本方便标注；标签数据保存/训练
用的仍是枚举值本身，映射不参与训练。null = 未启用映射（旧行为不变）。
"""
from alembic import op
import sqlalchemy as sa

revision = "20261202_119"
down_revision = "20261126_118"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "label_columns",
        sa.Column("enum_mappings", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    # SQLite 不支持裸 DROP COLUMN，统一走 batch（PostgreSQL 上等价 ALTER）
    with op.batch_alter_table("label_columns") as batch:
        batch.drop_column("enum_mappings")
