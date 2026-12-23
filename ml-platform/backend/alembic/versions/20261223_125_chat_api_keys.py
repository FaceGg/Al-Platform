# -*- coding: utf-8 -*-
"""问答 API 访问令牌（迁移 _125，2026-12-23）：inference_api_keys 扩第三型 kb_id。

- inference_api_keys 加 kb_id（对话 API 令牌 chat.invoke 的归属，外键
  knowledge_bases.id ON DELETE CASCADE）与索引 ix_inference_api_keys_kb_id；
- 归属互斥 CHECK 从「两型恰好一个」扩为「三型恰好一个」（CASE 写法兼容
  PG 与 SQLite）；既有部署级/项目级 Key 的 kb_id 全部为空，CHECK 天然满足。

全部为加列/换约束，不动数据。SQLite batch；PG 原生 ALTER。
"""
import sqlalchemy as sa
from alembic import op

revision = "20261223_125"
down_revision = "20261216_124"
branch_labels = None
depends_on = None

OLD_CHECK = (
    "(deployment_id IS NOT NULL) <> (project_id IS NOT NULL)"
)
NEW_CHECK = (
    "(CASE WHEN deployment_id IS NOT NULL THEN 1 ELSE 0 END"
    " + CASE WHEN project_id IS NOT NULL THEN 1 ELSE 0 END"
    " + CASE WHEN kb_id IS NOT NULL THEN 1 ELSE 0 END) = 1"
)


def upgrade() -> None:
    with op.batch_alter_table("inference_api_keys") as batch:
        batch.add_column(sa.Column("kb_id", sa.Uuid(), nullable=True))
        batch.create_index("ix_inference_api_keys_kb_id", ["kb_id"])
        # 显式命名 FK（同 _112 口径：匿名 FK 在降级的 batch 重建时无法按名处理）
        batch.create_foreign_key(
            "fk_inference_api_keys_kb_id_knowledge_bases",
            "knowledge_bases",
            ["kb_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch.drop_constraint("ck_inference_api_keys_owner_exclusive", type_="check")
        batch.create_check_constraint(
            "ck_inference_api_keys_owner_exclusive", NEW_CHECK,
        )


def downgrade() -> None:
    with op.batch_alter_table("inference_api_keys") as batch:
        batch.drop_constraint("ck_inference_api_keys_owner_exclusive", type_="check")
        batch.create_check_constraint(
            "ck_inference_api_keys_owner_exclusive", OLD_CHECK,
        )
        batch.drop_constraint("fk_inference_api_keys_kb_id_knowledge_bases", type_="foreignkey")
        batch.drop_index("ix_inference_api_keys_kb_id")
        batch.drop_column("kb_id")
