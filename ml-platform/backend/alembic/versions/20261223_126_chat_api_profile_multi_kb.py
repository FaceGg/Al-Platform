# -*- coding: utf-8 -*-
"""对话 API 升级（迁移 _126，2026-12-23）：platform_apis 加 llm_profile_id 与 kb_ids。

- llm_profile_id：对话 API 绑定的大模型档案（空=平台默认解析链），
  FK llm_profiles.id ON DELETE SET NULL——档案删除后 API 自动回落缺省；
- kb_ids：联合发布的知识库 id 列表（JSON）。单库条目=[source_id]（行为与
  迁移前完全一致）；多库条目 source_id 为空（规避 (source_kind, source_id,
  version) 唯一约束的组合间冲突），列表由本列承载。

全部为加列，不动数据。SQLite batch；PG 原生 ALTER。
"""
import sqlalchemy as sa
from alembic import op

revision = "20261223_126"
down_revision = "20261223_125"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("platform_apis") as batch:
        batch.add_column(sa.Column("llm_profile_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("kb_ids", sa.JSON(), nullable=True))
        batch.create_foreign_key(
            "fk_platform_apis_llm_profile_id_llm_profiles",
            "llm_profiles",
            ["llm_profile_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("platform_apis") as batch:
        batch.drop_constraint("fk_platform_apis_llm_profile_id_llm_profiles", type_="foreignkey")
        batch.drop_column("kb_ids")
        batch.drop_column("llm_profile_id")
