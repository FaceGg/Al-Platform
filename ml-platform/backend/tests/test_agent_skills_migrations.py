# -*- coding: utf-8 -*-
"""智能体技能管理迁移合同（_121 两表 / _122 收藏表 / _123 使用统计两列）。

- 单头线性链；
- fresh upgrade 建出三表，约束/索引/主键/外键与模型一致（alembic check 零漂移）；
- _123：agent_skills 增 use_count（非空默认 0）与 last_used_at（可空）；
  降到 _122 两列移除，既有技能行原样保留；
- 降到 _121：收藏表与 seeded_version 列移除，既有技能行原样保留；再升级时
  seeded_version 回填为 1（_121 期代码整目录播种的口径）；
- 降到技能功能之前：三表全部移除。
本地在 SQLite 上跑；PostgreSQL 的往返由 CI 生产集成作业背书。
"""
import os
import tempfile
import unittest
import uuid
from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.models.agent_skill import AgentSkill, AgentSkillFavorite, AgentSkillRepository
from app.models.user import User

BACKEND_ROOT = Path(__file__).resolve().parents[1]
ALEMBIC_INI = BACKEND_ROOT / "alembic.ini"
PRE_SKILLS_REVISION = "20261211_120"
SKILLS_REVISION = "20261214_121"
FAVORITES_REVISION = "20261214_122"
USAGE_REVISION = "20261214_123"
RENAME_REVISION = "20261216_124"
SKILL_TABLES = ("agent_skill_repositories", "agent_skills", "agent_skill_favorites")
LEGACY_BUILTIN_NAME = "2026K-04 工业技能库"
BUILTIN_NAME = "平台内置技能库"


class TestAgentSkillsMigrations(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.original_database_url = settings.database_url
        self.db_path = os.path.join(self.temporary.name, "agent_skills.db").replace("\\", "/")
        settings.database_url = f"sqlite:///{self.db_path}"
        self.config = Config(str(ALEMBIC_INI))
        self.engine = sa.create_engine(f"sqlite:///{self.db_path}")

    def tearDown(self):
        self.engine.dispose()
        settings.database_url = self.original_database_url
        self.temporary.cleanup()

    def _table_names(self) -> set:
        return set(sa.inspect(self.engine).get_table_names())

    def _column_names(self, table: str) -> set:
        return {column["name"] for column in sa.inspect(self.engine).get_columns(table)}

    def _seed_rows(self) -> None:
        """head 态落一行仓库（已播种 v1）+ 技能 + 收藏。"""
        session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        with session_factory() as db:
            user = User(username=f"skill-mig-{uuid.uuid4().hex[:8]}", password_hash="hash")
            db.add(user)
            db.flush()
            repository = AgentSkillRepository(
                name=f"技能库 {uuid.uuid4().hex[:6]}",
                catalog=[],
                seeded_version=1,
            )
            db.add(repository)
            db.flush()
            skill = AgentSkill(
                repo_id=repository.id,
                name=f"mig-skill-{uuid.uuid4().hex[:8]}",
                description="迁移合同行",
                source_type="repo",
                skill_md="---\nname: x\n---\n",
            )
            db.add(skill)
            db.flush()
            db.add(AgentSkillFavorite(user_id=user.id, skill_id=skill.id))
            db.commit()

    def test_single_head_and_skill_chain(self):
        script = ScriptDirectory.from_config(self.config)
        self.assertEqual(len(script.get_heads()), 1, script.get_heads())
        by_id = {revision.revision: revision for revision in script.walk_revisions()}
        self.assertEqual(by_id[SKILLS_REVISION].down_revision, PRE_SKILLS_REVISION)
        self.assertEqual(by_id[FAVORITES_REVISION].down_revision, SKILLS_REVISION)
        self.assertEqual(by_id[USAGE_REVISION].down_revision, FAVORITES_REVISION)
        self.assertEqual(by_id[RENAME_REVISION].down_revision, USAGE_REVISION)

    def test_rename_builtin_repository_roundtrip(self):
        """_124：内置仓库名与已安装技能来源标注随迁移改名；downgrade 回退旧名。"""
        command.upgrade(self.config, USAGE_REVISION)
        session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        with session_factory() as db:
            repo = AgentSkillRepository(
                name=LEGACY_BUILTIN_NAME,
                description="内置目录",
                provider="中汽智造",
                catalog=[],
                seeded_version=1,
            )
            db.add(repo)
            db.flush()
            skill = AgentSkill(
                name="rename-roundtrip-skill",
                repo_id=repo.id,
                source_type="repo",
                source_detail=f"仓库 · {LEGACY_BUILTIN_NAME}",
                skill_md="# x",
            )
            db.add(skill)
            db.commit()
            repo_id, skill_id = repo.id, skill.id

        command.upgrade(self.config, RENAME_REVISION)
        with session_factory() as db:
            renamed = db.get(AgentSkillRepository, repo_id)
            self.assertEqual(renamed.name, BUILTIN_NAME)
            self.assertEqual(renamed.seeded_version, 1)
            skill_row = db.get(AgentSkill, skill_id)
            self.assertEqual(skill_row.source_detail, f"仓库 · {BUILTIN_NAME}")

        command.downgrade(self.config, USAGE_REVISION)
        with session_factory() as db:
            reverted = db.get(AgentSkillRepository, repo_id)
            self.assertEqual(reverted.name, LEGACY_BUILTIN_NAME)
            skill_row = db.get(AgentSkill, skill_id)
            self.assertEqual(skill_row.source_detail, f"仓库 · {LEGACY_BUILTIN_NAME}")

    def test_fresh_upgrade_creates_tables_and_matches_models(self):
        command.upgrade(self.config, "head")
        inspector = sa.inspect(self.engine)
        self.assertTrue(set(SKILL_TABLES).issubset(self._table_names()))
        self.assertIn("seeded_version", self._column_names("agent_skill_repositories"))
        # _123 使用统计两列与模型一致
        skill_columns = {column["name"]: column for column in inspector.get_columns("agent_skills")}
        self.assertIn("use_count", skill_columns)
        self.assertIn("last_used_at", skill_columns)
        self.assertFalse(skill_columns["use_count"]["nullable"])
        self.assertTrue(skill_columns["last_used_at"]["nullable"])
        self.assertIn(
            "uq_agent_skill_repositories_name",
            {constraint["name"] for constraint in inspector.get_unique_constraints("agent_skill_repositories")},
        )
        self.assertIn(
            "ck_agent_skills_source_type",
            {constraint["name"] for constraint in inspector.get_check_constraints("agent_skills")},
        )
        self.assertIn(
            "ix_agent_skills_name",
            {index["name"] for index in inspector.get_indexes("agent_skills")},
        )
        primary_key = inspector.get_pk_constraint("agent_skill_favorites")["constrained_columns"]
        self.assertEqual(set(primary_key), {"user_id", "skill_id"})
        self.assertEqual(
            {foreign_key["referred_table"] for foreign_key in inspector.get_foreign_keys("agent_skill_favorites")},
            {"users", "agent_skills"},
        )
        # 模型与迁移零漂移
        command.check(self.config)

    def test_downgrade_to_122_drops_usage_columns_and_keeps_rows(self):
        command.upgrade(self.config, "head")
        self._seed_rows()
        command.downgrade(self.config, FAVORITES_REVISION)
        columns = self._column_names("agent_skills")
        self.assertNotIn("use_count", columns)
        self.assertNotIn("last_used_at", columns)
        with self.engine.connect() as connection:
            kept = connection.execute(
                sa.select(AgentSkill.__table__.c.description, AgentSkill.__table__.c.source_type)
            ).all()
        self.assertEqual([tuple(row) for row in kept], [("迁移合同行", "repo")])
        command.upgrade(self.config, "head")
        command.check(self.config)
        columns = self._column_names("agent_skills")
        self.assertIn("use_count", columns)
        self.assertIn("last_used_at", columns)

    def test_downgrade_to_121_keeps_skills_and_reupgrade_backfills_seed_version(self):
        command.upgrade(self.config, "head")
        self._seed_rows()

        command.downgrade(self.config, SKILLS_REVISION)
        self.assertNotIn("agent_skill_favorites", self._table_names())
        self.assertNotIn("seeded_version", self._column_names("agent_skill_repositories"))
        skill_table = AgentSkill.__table__
        with self.engine.connect() as connection:
            kept = connection.execute(
                sa.select(skill_table.c.description, skill_table.c.source_type)
            ).all()
        self.assertEqual([tuple(row) for row in kept], [("迁移合同行", "repo")])

        command.upgrade(self.config, "head")
        command.check(self.config)
        repository_table = AgentSkillRepository.__table__
        with self.engine.connect() as connection:
            seeded = connection.execute(
                sa.select(repository_table.c.seeded_version)
            ).scalar_one()
            favorites = connection.execute(
                sa.select(sa.func.count()).select_from(AgentSkillFavorite.__table__)
            ).scalar_one()
        self.assertEqual(seeded, 1)  # 存量仓库回填：整目录已播种
        self.assertEqual(favorites, 0)  # 收藏表随降级丢弃属预期

    def test_downgrade_before_skills_removes_tables(self):
        command.upgrade(self.config, "head")
        command.downgrade(self.config, PRE_SKILLS_REVISION)
        self.assertTrue(set(SKILL_TABLES).isdisjoint(self._table_names()))
        command.upgrade(self.config, "head")
        self.assertTrue(set(SKILL_TABLES).issubset(self._table_names()))
        command.check(self.config)


if __name__ == "__main__":
    unittest.main()
