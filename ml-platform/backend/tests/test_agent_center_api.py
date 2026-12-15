"""Agent center read-only listing API tests (Agent plan, front-end wiring)."""

import os
import unittest
import uuid
from uuid import uuid4

os.environ.setdefault("LLM_MASTER_KEY", __import__(
    "cryptography.fernet", fromlist=["Fernet"]
).Fernet.generate_key().decode("ascii"))

from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.models.agent_run import AgentRun  # noqa: E402
from app.models.project import Project  # noqa: E402
from app.models.recipe import PipelineRecipe, PipelineRecipeVersion  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.agent.recipe import create_recipe  # noqa: E402
from tests.auth_test_support import ensure_admin  # noqa: E402

Base.metadata.create_all(bind=engine)
client = TestClient(__import__("app.main", fromlist=["app"]).app)

_ADMIN_USER = "agent-center-admin-" + uuid4().hex[:8]
_ADMIN_PASSWORD = uuid4().hex + uuid4().hex[:4]


class AgentCenterHarness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ensure_admin(_ADMIN_USER, _ADMIN_PASSWORD)
        token = client.post(
            "/api/auth/login",
            data={"username": _ADMIN_USER, "password": _ADMIN_PASSWORD},
        ).json()["access_token"]
        cls.h = {"Authorization": "Bearer " + token}
        with SessionLocal() as db:
            cls._admin_name = _ADMIN_USER
        cls.user_id = str(
                db.query(User).filter(User.username == _ADMIN_USER).one().id
            )

    def setUp(self):
        with SessionLocal() as db:
            db.query(AgentRun).delete()
            db.query(PipelineRecipeVersion).delete()
            db.query(PipelineRecipe).delete()
            db.query(Project).filter(Project.name.like("agent-center-%")).delete()
            db.commit()

    def _project(self, name="agent-center-proj"):
        with SessionLocal() as db:
            project = Project(name=name, owner_id=None, description="")
            db.add(project)
            db.commit()
            return str(project.id), project.name


class TestAgentRunsListing(AgentCenterHarness, unittest.TestCase):
    def test_lists_runs_with_project_name_and_metadata_only(self):
        project_id, project_name = self._project()
        with SessionLocal() as db:
            db.add(AgentRun(
                project_id=uuid.UUID(project_id),
                target_column="DECIDE",
                status="waiting_escalate",
                current_stage="s4",
                round_count=1,
                token_used=9588,
                error_code="AGENT_REVIEW_ESCALATE",
                memory_json={"rounds": [{"round": 1}]},
                result_json={"secret": "no-leak"},
            ))
            db.add(AgentRun(
                target_column="fault",
                status="running",
                current_stage="s2",
            ))
            db.commit()

        response = client.get("/api/agent/runs", headers=self.h)
        self.assertEqual(response.status_code, 200)
        items = response.json()
        self.assertEqual(len(items), 2)
        # Updated-first ordering (the running row has no timestamps edge-case;
        # both rows exist, ordering by updated_at desc).
        by_status = {item["status"]: item for item in items}
        escalated = by_status["waiting_escalate"]
        self.assertEqual(escalated["project_name"], project_name)
        self.assertEqual(escalated["current_stage"], "s4")
        self.assertEqual(escalated["round_count"], 1)
        self.assertEqual(escalated["token_used"], 9588)
        # Memory/result payloads must not be exposed.
        self.assertNotIn("memory_json", escalated)
        self.assertNotIn("result_json", escalated)
        self.assertNotIn("secret", response.text)
        self.assertIsNone(by_status["running"]["project_name"])

    def test_requires_authentication(self):
        response = client.get("/api/agent/runs")
        self.assertEqual(response.status_code, 401)

    def test_run_detail_returns_full_archive_with_memory(self):
        project_id, project_name = self._project()
        memory = {"rounds": [{
            "round": 1,
            "s2_attempts": [{"attempt": 1, "ok": True}],
            "verdict": "escalate",
            "hints": ["剔除判定列后重训"],
        }]}
        with SessionLocal() as db:
            db.add(AgentRun(
                project_id=uuid.UUID(project_id),
                target_column="DECIDE",
                status="waiting_escalate",
                current_stage="s4",
                round_count=1,
                token_used=9588,
                error_code="AGENT_REVIEW_ESCALATE",
                memory_json=memory,
                result_json={"token_used": 9588},
            ))
            db.commit()
            run_id = str(db.query(AgentRun).order_by(AgentRun.created_at.desc()).first().id)

        response = client.get(f"/api/agent/runs/{run_id}", headers=self.h)
        self.assertEqual(response.status_code, 200)
        detail = response.json()
        self.assertEqual(detail["status"], "waiting_escalate")
        self.assertEqual(detail["round_count"], 1)
        self.assertEqual(detail["memory_json"], memory)
        self.assertEqual(detail["result_json"], {"token_used": 9588})
        self.assertEqual(detail["error_code"], "AGENT_REVIEW_ESCALATE")
        # 详情页「项目」字段：详情接口与列表同一口径解析项目名（此前硬编码 None 恒显示 "-"）
        self.assertEqual(detail["project_id"], project_id)
        self.assertEqual(detail["project_name"], project_name)

    def test_run_detail_404_for_unknown_id(self):
        response = client.get(f"/api/agent/runs/{uuid4()}", headers=self.h)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"]["code"], "AGENT_RUN_NOT_FOUND")

    def test_escalated_run_decision_accept_and_reject(self):
        """升级态人工决策闭环：accept 落 accepted（冠军实测指标回填）+ 决策留痕；
        reject 落 cancelled；非升级态 409。"""
        project_id, _ = self._project()
        memory = {
            "rounds": [
                {"round": 1, "verdict": "escalate",
                 "s3": {"metrics": {"recall_minority": 0.86, "f1": 0.88}}},
                {"round": 2, "verdict": "escalate",
                 "s3": {"metrics": {"recall_minority": 0.9, "f1": 0.95}}},
            ],
            "escalation": {"code": "AGENT_REVIEW_ESCALATE", "detail": "疑似泄漏", "round": 2},
        }
        with SessionLocal() as db:
            run = AgentRun(
                project_id=uuid.UUID(project_id), target_column="fault",
                status="waiting_escalate", current_stage="s4", round_count=2,
                token_used=1000, error_code="AGENT_REVIEW_ESCALATE",
                memory_json=memory, result_json={"token_used": 1000},
            )
            db.add(run)
            db.commit()
            run_id = str(run.id)

        # 非升级态（cancelled）决策 → 409
        with SessionLocal() as db:
            done = AgentRun(
                project_id=uuid.UUID(project_id), target_column="fault",
                status="cancelled", current_stage="s4", round_count=1,
                token_used=10, error_code=None, memory_json={}, result_json={},
            )
            db.add(done)
            db.commit()
            done_id = str(done.id)
        non_escalated = client.post(
            f"/api/agent/runs/{done_id}/decision",
            json={"decision": "accept"}, headers=self.h,
        )
        self.assertEqual(non_escalated.status_code, 409)

        # reject 分支：落 cancelled + 决策留痕
        rejected = client.post(
            f"/api/agent/runs/{run_id}/decision",
            json={"decision": "reject", "note": "泄漏点名属实"}, headers=self.h,
        )
        self.assertEqual(rejected.status_code, 200)
        self.assertEqual(rejected.json()["status"], "cancelled")
        resolved = rejected.json()["memory_json"]["escalation"]["resolved"]
        self.assertEqual(resolved["decision"], "reject")
        self.assertEqual(resolved["note"], "泄漏点名属实")

        with SessionLocal() as db:
            db.query(AgentRun).delete()
            run = AgentRun(
                project_id=uuid.UUID(project_id), target_column="fault",
                status="waiting_escalate", current_stage="s4", round_count=2,
                token_used=1000, error_code="AGENT_REVIEW_ESCALATE",
                memory_json=memory, result_json={"token_used": 1000},
            )
            db.add(run)
            db.commit()
            run_id = str(run.id)
        accepted = client.post(
            f"/api/agent/runs/{run_id}/decision",
            json={"decision": "accept"}, headers=self.h,
        )
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(accepted.json()["status"], "accepted")
        self.assertEqual(accepted.json()["error_code"], None)
        # 指标取最后轮次冠军实测值（round 2），不是第一轮
        self.assertEqual(accepted.json()["result_json"]["metrics"], {"recall_minority": 0.9, "f1": 0.95})
        self.assertEqual(
            accepted.json()["memory_json"]["escalation"]["resolved"]["decision"], "accept",
        )

        # 终态后再决策 → 409
        again = client.post(
            f"/api/agent/runs/{run_id}/decision",
            json={"decision": "reject"}, headers=self.h,
        )
        self.assertEqual(again.status_code, 409)


class TestCreateAgentRun(AgentCenterHarness, unittest.TestCase):
    def test_archives_wizard_submission_with_guidance_and_pause_plan(self):
        payload = {
            "dataset_artifact_id": str(uuid4()),
            "target_column": "DECIDE(判定（最终判定）（0-不合格，1-合格）)",
            "step_by_step": True,
            "token_budget": 120000,
            "guidance": {
                "analysis": {"column_notes": [{"column": "ACTUAL_TORQUE", "note": "核心质量信号"}]},
                "feature": {"suggest_drop": [{"column": "DECIDE_ONE", "reason": "同源判定"}, {"column": "DECIDE_TWO", "reason": "同源判定"}]},
                "modeling": {"algorithm_whitelist": ["lightgbm", "hist_gradient_boosting"]},
                "evaluation": {"metric_gates": {"recall_minority": 0.92}},
            },
        }
        response = client.post("/api/agent/runs", json=payload, headers=self.h)
        self.assertEqual(response.status_code, 201)
        detail = response.json()
        self.assertEqual(detail["status"], "pending")
        self.assertEqual(detail["current_stage"], "s1")
        self.assertEqual(detail["token_budget"], 120000)
        # guidance_json is exposed via the detail payload
        self.assertIn("guidance_json", detail)
        # Step-by-step expands into the full pause plan.
        self.assertEqual(sorted(detail["guidance_json"]["pause_at_stages"]), ["s1", "s2", "s3", "s4"])
        self.assertEqual(detail["guidance_json"]["modeling"]["algorithm_whitelist"],
                         ["lightgbm", "hist_gradient_boosting"])

    def test_rejects_invalid_guidance_with_contract_errors(self):
        payload = {
            "dataset_artifact_id": str(uuid4()),
            "target_column": "fault",
            "guidance": {"analysis": {"column_notes": "not-a-mapping"}},
        }
        response = client.post("/api/agent/runs", json=payload, headers=self.h)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"]["code"], "AGENT_RUN_GUIDANCE_INVALID")

    def test_requires_authentication(self):
        response = client.post("/api/agent/runs", json={
            "dataset_artifact_id": str(uuid4()), "target_column": "fault",
        })
        self.assertEqual(response.status_code, 401)

    def test_anomaly_run_requires_no_target_column(self):
        """无监督（task_type=anomaly）：目标列必须为空（镜像互斥，§3.4）。"""
        payload = {
            "dataset_artifact_id": str(uuid4()),
            "guidance": {"task_type": "anomaly", "modeling": {"contamination": 0.02}},
        }
        response = client.post("/api/agent/runs", json=payload, headers=self.h)
        self.assertEqual(response.status_code, 201, response.text)
        detail = response.json()
        self.assertIsNone(detail["target_column"])
        self.assertEqual(detail["guidance_json"]["task_type"], "anomaly")
        self.assertEqual(detail["guidance_json"]["modeling"]["contamination"], 0.02)

    def test_anomaly_run_with_target_column_is_rejected(self):
        payload = {
            "dataset_artifact_id": str(uuid4()),
            "target_column": "DECIDE_ONE",
            "guidance": {"task_type": "anomaly"},
        }
        response = client.post("/api/agent/runs", json=payload, headers=self.h)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"]["code"], "AGENT_RUN_TARGET_FORBIDDEN")

    def test_supervised_run_without_target_column_is_rejected(self):
        payload = {
            "dataset_artifact_id": str(uuid4()),
            "guidance": {},
        }
        response = client.post("/api/agent/runs", json=payload, headers=self.h)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"]["code"], "AGENT_RUN_TARGET_REQUIRED")

    def test_unknown_task_type_is_rejected_by_contract(self):
        payload = {
            "dataset_artifact_id": str(uuid4()),
            "guidance": {"task_type": "semisupervised"},
        }
        response = client.post("/api/agent/runs", json=payload, headers=self.h)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"]["code"], "AGENT_RUN_GUIDANCE_INVALID")

    def test_skill_ids_persisted_in_guidance_json(self):
        """已安装技能（2026-12-15 运行时接入）：skill_ids 随 guidance 固化，
        配方复用与重放天然带上；审计记录附带技能数量由 audit_chain 承载。"""
        payload = {
            "dataset_artifact_id": str(uuid4()),
            "target_column": "fault",
            "guidance": {"skill_ids": [str(uuid4()), str(uuid4())]},
        }
        response = client.post("/api/agent/runs", json=payload, headers=self.h)
        self.assertEqual(response.status_code, 201, response.text)
        detail = response.json()
        # 合法 id 归一化后原样保存（配方复用/重放走同一 guidance_json）
        self.assertEqual(
            detail["guidance_json"]["skill_ids"], payload["guidance"]["skill_ids"]
        )

    def test_invalid_skill_ids_rejected_with_contract_errors(self):
        for bad_guidance in (
            {"skill_ids": ["not-a-uuid"]},
            {"skill_ids": [str(uuid4()) for _ in range(6)]},
        ):
            payload = {
                "dataset_artifact_id": str(uuid4()),
                "target_column": "fault",
                "guidance": bad_guidance,
            }
            response = client.post("/api/agent/runs", json=payload, headers=self.h)
            self.assertEqual(response.status_code, 422)
            self.assertEqual(response.json()["detail"]["code"], "AGENT_RUN_GUIDANCE_INVALID")


class TestRecipeListing(AgentCenterHarness, unittest.TestCase):
    def test_lists_recipes_with_current_version_metadata(self):
        project_id, project_name = self._project()
        with SessionLocal() as db:
            create_recipe(
                db,
                project_id=uuid.UUID(project_id),
                name="tightening-v1",
                domain="tightening",
                target_column="DECIDE",
                content={"features": {"keep": ["TORQUE_DEVIATION"]}},
                change_note="验收通过固化",
                created_by=uuid.UUID(self.user_id),
            )

        response = client.get("/api/agent/recipes", headers=self.h)
        self.assertEqual(response.status_code, 200)
        items = response.json()
        self.assertEqual(len(items), 1)
        recipe = items[0]
        self.assertEqual(recipe["name"], "tightening-v1")
        self.assertEqual(recipe["project_name"], project_name)
        self.assertEqual(recipe["current_version"], 1)
        self.assertEqual(recipe["version_status"], "current")
        self.assertEqual(recipe["change_note"], "验收通过固化")
        # Recipe version content must not be exposed.
        self.assertNotIn("content_json", recipe)
        self.assertNotIn("TORQUE_DEVIATION", response.text)

    def test_lists_recipes_newest_first(self):
        """配方库按更新时间倒序：新添加/新更新的配方在最上面（用户指定
        2026-11-18；与列表「更新时间」列同语义）。"""
        project_id, _project_name = self._project()
        with SessionLocal() as db:
            create_recipe(
                db,
                project_id=uuid.UUID(project_id),
                name="old-recipe",
                domain="tightening",
                target_column="DECIDE",
                content={},
                created_by=uuid.UUID(self.user_id),
            )
            import time as _time

            _time.sleep(1.1)  # 跨过时间戳同秒（SQLite 秒级精度）
            create_recipe(
                db,
                project_id=uuid.UUID(project_id),
                name="new-recipe",
                domain="tightening",
                target_column="DECIDE",
                content={},
                created_by=uuid.UUID(self.user_id),
            )
        response = client.get("/api/agent/recipes", headers=self.h)
        self.assertEqual(response.status_code, 200)
        names = [item["name"] for item in response.json()]
        self.assertLess(names.index("new-recipe"), names.index("old-recipe"), names)

    def test_lists_each_recipe_once_across_mixed_current_versions(self):
        """回归：列表 join 每配方恰一行（真机事故——旧子查询笛卡尔积让
        同一配方随「其他配方的 current_version 号」重复出现多行，删除
        一个配方时多行同时消失）。

        构造：配方 A 升级到 v2（v1 superseded），配方 B 停在 v1——
        旧实现下 A 的 v1 行会因 B 的 current_version=1 被错误带入列表。"""
        from app.services.agent.recipe import update_recipe

        project_id, _ = self._project()
        with SessionLocal() as db:
            recipe_a = create_recipe(
                db,
                project_id=uuid.UUID(project_id),
                name="recipe-multi-version",
                domain="tightening",
                target_column="DECIDE",
                content={"features": {}},
                change_note="第一版",
                created_by=uuid.UUID(self.user_id),
            )
            update_recipe(
                db,
                recipe_a.id,
                content={"features": {"keep": ["TORQUE"]}},
                change_note="第二版升级",
                created_by=uuid.UUID(self.user_id),
            )
            create_recipe(
                db,
                project_id=uuid.UUID(project_id),
                name="recipe-still-v1",
                domain="tightening",
                target_column="DECIDE",
                content={"features": {}},
                change_note="仍是第一版",
                created_by=uuid.UUID(self.user_id),
            )

        response = client.get("/api/agent/recipes", headers=self.h)
        self.assertEqual(response.status_code, 200)
        items = response.json()
        ids = [item["id"] for item in items]
        self.assertEqual(len(ids), len(set(ids)), "同一配方不得重复出现")
        self.assertEqual(len(items), 2)
        by_name = {item["name"]: item for item in items}
        # 多版本配方的状态/说明必须来自它自己的当前版本（v2），不是别的配方行
        multi = by_name["recipe-multi-version"]
        self.assertEqual(multi["current_version"], 2)
        self.assertEqual(multi["version_status"], "current")
        self.assertEqual(multi["change_note"], "第二版升级")
        still = by_name["recipe-still-v1"]
        self.assertEqual(still["current_version"], 1)
        self.assertEqual(still["version_status"], "current")
        self.assertEqual(still["change_note"], "仍是第一版")

    def test_requires_authentication(self):
        response = client.get("/api/agent/recipes")
        self.assertEqual(response.status_code, 401)


class TestRecipeDetailAndDelete(AgentCenterHarness, unittest.TestCase):
    def _seed(self, name: str, created_by=None) -> str:
        project_id, _ = self._project()
        with SessionLocal() as db:
            recipe = create_recipe(
                db,
                project_id=uuid.UUID(project_id),
                name=name,
                domain="tightening",
                target_column="DECIDE",
                content={
                    "features": {"keep": ["TORQUE_DEVIATION"]},
                    "feature_script": "def transform(df):\n    return df",
                    "acceptance_gates": {"recall_minority": 0.9},
                    "baseline_metrics": {"recall_minority": 0.93},
                },
                change_note="验收通过固化",
                created_by=uuid.UUID(created_by) if created_by else None,
            )
            return str(recipe.id)

    def test_detail_returns_content_and_versions(self):
        recipe_id = self._seed("recipe-detail")
        response = client.get(f"/api/agent/recipes/{recipe_id}", headers=self.h)
        self.assertEqual(response.status_code, 200)
        detail = response.json()
        self.assertEqual(detail["name"], "recipe-detail")
        # 详情页展示用：当前版本完整内容（列表接口刻意不暴露 content，详情必须暴露）
        self.assertEqual(detail["content"]["acceptance_gates"]["recall_minority"], 0.9)
        self.assertIn("def transform", detail["content"]["feature_script"])
        self.assertEqual(len(detail["versions"]), 1)
        self.assertEqual(detail["versions"][0]["status"], "current")
        self.assertEqual(detail["versions"][0]["baseline_metrics"]["recall_minority"], 0.93)

    def test_detail_404_for_unknown_id(self):
        response = client.get(f"/api/agent/recipes/{uuid4()}", headers=self.h)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"]["code"], "AGENT_RECIPE_NOT_FOUND")

    def test_delete_removes_recipe_and_all_versions(self):
        recipe_id = self._seed("recipe-del")
        response = client.delete(f"/api/agent/recipes/{recipe_id}", headers=self.h)
        self.assertEqual(response.status_code, 204)
        self.assertEqual(
            client.get(f"/api/agent/recipes/{recipe_id}", headers=self.h).status_code, 404,
        )
        with SessionLocal() as db:
            self.assertEqual(db.query(PipelineRecipeVersion).count(), 0)
            self.assertIsNone(db.get(PipelineRecipe, uuid.UUID(recipe_id)))


class TestDeleteAgentRun(AgentCenterHarness, unittest.TestCase):
    def _seed_run(self, status, created_by=None):
        with SessionLocal() as db:
            run = AgentRun(
                target_column="DECIDE",
                status=status,
                current_stage="s4",
                round_count=1,
                token_used=10,
                memory_json={},
                result_json={},
                created_by=uuid.UUID(created_by) if created_by else None,
            )
            db.add(run)
            db.commit()
            return str(run.id)

    def test_creator_can_delete_a_terminal_run(self):
        run_id = self._seed_run("waiting_escalate", created_by=self.user_id)
        response = client.delete(f"/api/agent/runs/{run_id}", headers=self.h)
        self.assertEqual(response.status_code, 204)
        with SessionLocal() as db:
            self.assertIsNone(db.get(AgentRun, uuid.UUID(run_id)))

    def test_active_run_rejects_delete_with_409(self):
        run_id = self._seed_run("running", created_by=self.user_id)
        response = client.delete(f"/api/agent/runs/{run_id}", headers=self.h)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"]["code"], "AGENT_RUN_ACTIVE")

    def test_non_owner_non_admin_rejects_delete_with_403(self):
        from app.api.auth import pwd_context

        other_user = "agent-other-" + uuid4().hex[:8]
        other_password = uuid4().hex + uuid4().hex[:4]
        with SessionLocal() as db:
            db.add(User(username=other_user, password_hash=pwd_context.hash(other_password), role="engineer"))
            db.commit()
        token = client.post(
            "/api/auth/login", data={"username": other_user, "password": other_password},
        ).json()["access_token"]
        run_id = self._seed_run("waiting_escalate", created_by=self.user_id)
        response = client.delete(
            f"/api/agent/runs/{run_id}", headers={"Authorization": "Bearer " + token},
        )
        self.assertEqual(response.status_code, 403)

    def test_delete_unknown_run_returns_404(self):
        response = client.delete(f"/api/agent/runs/{uuid4()}", headers=self.h)
        self.assertEqual(response.status_code, 404)

    def test_heartbeat_refresh_does_not_touch_updated_at(self):
        """心跳保活只刷 heartbeat_at、不碰 updated_at——updated_at 语义=运行
        档案实质更新时间（任务列表「更新时间」列），随心跳恒跳动的根因。"""
        from datetime import datetime, timezone

        from sqlalchemy import update as sa_update

        from app.models.agent_run import AgentRun as AgentRunModel

        project_id, _ = self._project()
        with SessionLocal() as db:
            run = AgentRun(
                project_id=uuid.UUID(project_id), target_column="fault",
                status="running", current_stage="s1", round_count=1,
            )
            db.add(run)
            db.commit()
            run_id = run.id
            db.refresh(run)
            updated_before = run.updated_at

            # 与 executor 心跳保活完全同款的 Core update（含自赋值技巧）
            db.execute(
                sa_update(AgentRunModel)
                .where(
                    AgentRunModel.id == run_id,
                    AgentRunModel.status.in_(["pending", "running", "waiting_guidance"]),
                )
                .values(
                    heartbeat_at=datetime.now(timezone.utc).replace(tzinfo=None),
                    updated_at=AgentRunModel.updated_at,
                )
            )
            db.commit()
            db.expire(run)
            self.assertEqual(run.updated_at, updated_before)
            self.assertIsNotNone(run.heartbeat_at)

            # 对照：实质阶段推进会触碰 updated_at（ORM 路径）；SQLite
            # CURRENT_TIMESTAMP 秒级精度，跨秒再写才能观察到变化
            import time as _time

            _time.sleep(1.1)
            run.current_stage = "s2"
            db.commit()
            db.expire(run)
            self.assertNotEqual(run.updated_at, updated_before)

    def test_max_rounds_accept_requires_note_and_records_situation(self):
        """轮数耗尽（硬门禁从未通过）的升级：采纳必须注明实际情况（缺注 422，
        注明后 accepted 且决策留痕带 error_code）；评审升级不受此限。"""
        project_id, _ = self._project()
        memory = {
            "rounds": [
                {"round": 1, "verdict": "gate_failed",
                 "s4": {"gates": {"recall_minority": 0.85}, "gate_passed": False,
                        "gate_failures": ["recall_minority=0.62 < 0.85"]},
                 "s3": {"metrics": {"recall_minority": 0.62, "f1": 0.71}}},
            ],
            "escalation": {"code": "AGENT_MAX_ROUNDS",
                           "detail": "3 轮迭代均未通过硬门禁", "round": 3},
        }
        with SessionLocal() as db:
            run = AgentRun(
                project_id=uuid.UUID(project_id), target_column="fault",
                status="waiting_escalate", current_stage="s4", round_count=3,
                token_used=5000, error_code="AGENT_MAX_ROUNDS",
                memory_json=memory, result_json={"token_used": 5000},
            )
            db.add(run)
            db.commit()
            run_id = str(run.id)
        missing = client.post(
            f"/api/agent/runs/{run_id}/decision",
            json={"decision": "accept"}, headers=self.h,
        )
        self.assertEqual(missing.status_code, 422)
        self.assertEqual(missing.json()["detail"]["code"], "AGENT_DECISION_NOTE_REQUIRED")
        noted = client.post(
            f"/api/agent/runs/{run_id}/decision",
            json={"decision": "accept",
                  "note": "阈值按经验设置偏高；已线下复评 0.78 可用，采纳并注明"},
            headers=self.h,
        )
        self.assertEqual(noted.status_code, 200)
        self.assertEqual(noted.json()["status"], "accepted")
        resolved = noted.json()["memory_json"]["escalation"]["resolved"]
        self.assertEqual(resolved["decision"], "accept")
        self.assertEqual(resolved["error_code"], "AGENT_MAX_ROUNDS")
        self.assertIn("线下复评", resolved["note"])

    def test_guidance_knowledge_sources_and_kb_references(self):
        """知识源合同：use_platform_experience/knowledge_base_ids 随契约校验；
        _kb_references 按所选知识库检索相关块（坏 id/未知库静默跳过）。"""
        from types import SimpleNamespace

        from app.services.agent.contracts import UserGuidance
        from app.services.agent.runner import AgentRunner

        guidance = UserGuidance.model_validate({
            "use_platform_experience": True,
            "knowledge_base_ids": ["11111111-1111-1111-1111-111111111111"],
            "experience_top_k": 4,
            "experience_min_confidence": 0.85,
            "experience_entry_ids": ["22222222-2222-2222-2222-222222222222"],
        })
        self.assertEqual(guidance.experience_top_k, 4)
        self.assertEqual(guidance.experience_min_confidence, 0.85)
        self.assertEqual(len(guidance.experience_entry_ids), 1)

        from app.models.knowledge import Chunk, Document, KnowledgeBase

        with SessionLocal() as db:
            kb = KnowledgeBase(name="点焊工艺手册-%s" % uuid4().hex[:6])
            db.add(kb)
            db.flush()
            doc = Document(kb_id=kb.id, filename="工艺要点.txt", content="x")
            db.add(doc)
            db.flush()
            chunk_text = "点焊质量建模时应优先构造电阻比与能量密度特征，注意剔除焊后检测结果列。"
            from app.services.knowledge_retrieval import _compute_tfidf_embedding

            db.add(Chunk(doc_id=doc.id, content=chunk_text, chunk_index=0,
                         embedding=_compute_tfidf_embedding([chunk_text])[0]))
            db.commit()
            runner_stub = SimpleNamespace(
                db=db, run=SimpleNamespace(target_column="fault"), frame=None,
                _kb_query=lambda: "fault 质量建模 特征工程",
            )
            refs = AgentRunner._kb_references(runner_stub, [str(kb.id)])
            self.assertTrue(refs, "知识库引用不应为空")
            self.assertIn("电阻比", refs[0]["content"])
            self.assertEqual(refs[0]["kb"], kb.name)
            # 坏 id / 未知 id 静默跳过
            self.assertEqual(AgentRunner._kb_references(runner_stub, ["not-a-uuid"]), [])
            self.assertEqual(AgentRunner._kb_references(runner_stub, [str(uuid4())]), [])

    def test_l2_references_honors_params_and_entry_ids(self):
        """L2 注入参数化：min_confidence/top_k 进检索；entry_ids 按勾选注入
        （仍校验 active+置信度，跳过检索 top-k）。"""
        from types import SimpleNamespace

        from app.models.experience_entry import ExperienceEntry
        from app.services.agent.runner import AgentRunner

        with SessionLocal() as db:
            rows = []
            for confidence, situation in ((0.9, "高置信条目"), (0.5, "低置信条目")):
                entry = ExperienceEntry(
                    domain="cross-domain", situation=situation, lesson=situation,
                    action="drop", confidence=confidence, origin="human",
                    status="active",
                )
                db.add(entry)
                rows.append(entry)
            db.commit()
            high_id, low_id = str(rows[0].id), str(rows[1].id)

            def _stub(guidance):
                return SimpleNamespace(
                    db=db, memory={}, guidance=guidance, _last_domain=None,
                    run=SimpleNamespace(target_column="fault", project_id=None),
                    frame=None, _kb_query=lambda: "q",
                )

            # 按勾选注入：只取勾选的高置信条目
            stub = _stub({"experience_entry_ids": [high_id],
                          "experience_min_confidence": 0.8})
            refs = AgentRunner._l2_references(stub)
            self.assertEqual(len(refs), 1)
            self.assertEqual(refs[0]["situation"], "高置信条目")
            # 勾选了低置信条目但阈值 0.8 → 被校验拦下（空）
            stub = _stub({"experience_entry_ids": [low_id],
                          "experience_min_confidence": 0.8})
            self.assertEqual(AgentRunner._l2_references(stub), [])
            # 检索路径：min_confidence=0.85 → 只回高置信条目
            stub = _stub({"experience_top_k": 3, "experience_min_confidence": 0.85})
            refs = AgentRunner._l2_references(stub)
            self.assertEqual([r["situation"] for r in refs], ["高置信条目"])
            # 检索路径：min_confidence 放宽 0.5 → 两条都回（top_k 上限内）
            stub = _stub({"experience_top_k": 5, "experience_min_confidence": 0.5})
            self.assertEqual(len(AgentRunner._l2_references(stub)), 2)
            db.query(ExperienceEntry).delete()
            db.commit()




class TestAgentCenterAuthorization(AgentCenterHarness, unittest.TestCase):
    """〔2026-11-30 修复〕agent_center 模块级授权回归。

    resume 此前零授权检查（任何登录用户可放行任意暂停 run）；create 带
    project_id 时无成员校验（跨项目写）。修复后：非成员 403（resume）/
    404（create 向他项目）；项目成员（execution.operate）可放行。
    """

    def _make_run(self, status="waiting_guidance", project_id=None):
        with SessionLocal() as db:
            from app.models.user import User

            admin = db.query(User).filter(User.username == self._admin_name).one()
            run = AgentRun(
                project_id=project_id,
                dataset_artifact_id=uuid.uuid4(),
                target_column="fault",
                status=status,
                current_stage="s3",
                memory_json={},
                result_json={},
                guidance_json={},
                created_by=uuid.UUID(self.user_id),
            )
            db.add(run)
            db.commit()
            return str(run.id)

    def _outsider_headers(self):
        """普通角色非成员用户（ensure_admin 建的是平台管理员，会被旁路放行
        ——本用例要验证的正是非管理员非成员被拒）。"""
        import uuid as uuid_module

        from app.api.auth import pwd_context
        from app.services.security import rate_limiter

        name = "center-outsider-%s" % uuid_module.uuid4().hex[:8]
        rate_limiter().clear()
        with SessionLocal() as db:
            db.add(User(
                username=name,
                password_hash=pwd_context.hash("outsider-pass"),
                role="engineer",
            ))
            db.commit()
        token = client.post(
            "/api/auth/login", data={"username": name, "password": "outsider-pass"}
        ).json()["access_token"]
        return {"Authorization": "Bearer " + token}

    def test_resume_by_outsider_is_403(self):
        run_id = self._make_run()
        response = client.post(
            f"/api/agent/runs/{run_id}/resume", headers=self._outsider_headers()
        )
        self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(response.json()["detail"]["code"], "AGENT_RUN_FORBIDDEN")

    def test_resume_by_creator_still_works(self):
        run_id = self._make_run()
        response = client.post(
            f"/api/agent/runs/{run_id}/resume", headers=self.h
        )
        # 创建者放行：无项目归属 run 直接进入执行链（executor 不可达时 422
        # 也算授权通过——只验证不再是 403）
        self.assertIn(response.status_code, (200, 422), response.text)

    def test_create_with_foreign_project_is_404(self):
        import uuid as uuid_module

        with SessionLocal() as db:
            from app.models.project import Project
            from app.models.user import User

            admin = db.query(User).filter(User.username == self._admin_name).one()
            project = Project(name="center-auth-%s" % uuid_module.uuid4().hex[:8],
                              owner_id=admin.id)
            db.add(project)
            db.commit()
            project_id = str(project.id)
        payload = {
            "dataset_artifact_id": str(uuid.uuid4()),
            "target_column": "fault",
            "project_id": project_id,
            "guidance": {"analysis": {"column_notes": []}},
        }
        response = client.post("/api/agent/runs", json=payload,
                               headers=self._outsider_headers())
        self.assertEqual(response.status_code, 404, response.text)
        self.assertEqual(response.json()["detail"]["code"], "PROJECT_NOT_FOUND")


if __name__ == "__main__":
    unittest.main()
