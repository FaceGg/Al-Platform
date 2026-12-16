# -*- coding: utf-8 -*-
"""自建技能仓库四期追改（迁移 _124）：内置仓库改名「平台内置技能库」。

- agent_skill_repositories：内置仓库名 2026K-04 工业技能库 → 平台内置技能库
  （播种逻辑按名查找，改名随迁移一次性完成，避免播种撞唯一键后接管自建仓库）；
- agent_skills.source_detail：已安装技能的来源标注「仓库 · 2026K-04 工业技能库」
  同步改为「仓库 · 平台内置技能库」。
downgrade 双向回退（改回旧名）。自建仓库名称不受影响。
"""
import sqlalchemy as sa
from alembic import op

revision = "20261216_124"
down_revision = "20261214_123"
branch_labels = None
depends_on = None

OLD_NAME = "2026K-04 工业技能库"
NEW_NAME = "平台内置技能库"


def upgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE agent_skill_repositories SET name = :new_name "
            "WHERE name = :old_name"
        ).bindparams(new_name=NEW_NAME, old_name=OLD_NAME)
    )
    op.execute(
        sa.text(
            "UPDATE agent_skills SET source_detail = :new_detail "
            "WHERE source_detail = :old_detail"
        ).bindparams(
            new_detail=f"仓库 · {NEW_NAME}",
            old_detail=f"仓库 · {OLD_NAME}",
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE agent_skills SET source_detail = :old_detail "
            "WHERE source_detail = :new_detail"
        ).bindparams(
            new_detail=f"仓库 · {NEW_NAME}",
            old_detail=f"仓库 · {OLD_NAME}",
        )
    )
    op.execute(
        sa.text(
            "UPDATE agent_skill_repositories SET name = :old_name "
            "WHERE name = :new_name"
        ).bindparams(new_name=NEW_NAME, old_name=OLD_NAME)
    )
