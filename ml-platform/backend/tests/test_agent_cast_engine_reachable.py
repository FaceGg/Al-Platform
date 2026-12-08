# -*- coding: utf-8 -*-
"""回归测试：cast-deployment engine 模式不得再因函数边界错位静默返回 null。

缺陷史（2026-11-09 发现）：e532aef2 连带提交把 _deploy_s3_champion 插入
cast_deployment 的 s3 分支与 engine 分支之间，engine 触发逻辑（配方解析→
数据集推导→触发重训 job）全部落入 _deploy_s3_champion 的 return 之后成为
死代码——POST /servitize/cast-deployment mode=engine 返回 201+null 且不建
job，E2E 一键部署链路在 engine 重铸路径静默失败。
"""

import ast
import unittest
import uuid
from pathlib import Path

import pytest  # noqa: F401  (仅供 ast 断言语义说明，未直接使用)

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402,F401  导入即注册全部模型（create_all 前置依赖）

BASE_DIR = Path(__file__).resolve().parents[1]
EXTRAS_PATH = BASE_DIR / "app" / "api" / "agent_extras.py"
S3_DEPLOY_PATH = BASE_DIR / "app" / "services" / "agent" / "s3_deploy.py"
S3_DEPLOY_TASKS_PATH = BASE_DIR / "app" / "tasks" / "agent_s3_deploy_tasks.py"


class TestCastDeploymentEngineReachable(unittest.TestCase):
    """engine 铸造触发代码必须位于 cast_deployment 函数体内且可达。"""

    @classmethod
    def setUpClass(cls):
        Base.metadata.create_all(bind=engine)

    def test_trigger_retrain_job_inside_cast_deployment(self):
        src = EXTRAS_PATH.read_text(encoding="utf-8")
        tree = ast.parse(src)
        funcs = {}
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                funcs[node.name] = node
        self.assertIn("cast_deployment", funcs)
        cast_src = ast.get_source_segment(src, funcs["cast_deployment"])
        # 触发重训 job 的调用必须在 cast_deployment 内（engine 分支可达）
        self.assertIn("trigger_retrain_job(", cast_src,
                      "engine 铸造触发逻辑不在 cast_deployment 内"
                      "（历史上落入 s3 部署链的 return 之后）")
        # s3 部署链 2026-12-01 段错误 P1 异步化：迁出为 s3_deploy 服务模块
        # （celery worker 执行），agent_extras 内不得残留旧函数体。
        self.assertNotIn("_deploy_s3_champion", funcs,
                         "s3 部署链已迁出 agent_extras（旧函数残留=迁移回退）")
        s3_src = S3_DEPLOY_PATH.read_text(encoding="utf-8")
        s3_tree = ast.parse(s3_src)
        s3_funcs = {
            node.name: node for node in ast.walk(s3_tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        self.assertIn("deploy_s3_champion", s3_funcs,
                      "s3 部署链必须存在于 services/agent/s3_deploy.py")
        # deploy_s3_champion 的 return 之后不得再有任何语句（死代码特征）
        last_return = max(
            node.lineno for node in ast.walk(s3_funcs["deploy_s3_champion"])
            if isinstance(node, ast.Return)
        )
        trailing = [
            node.lineno for node in ast.walk(s3_funcs["deploy_s3_champion"])
            if isinstance(node, ast.stmt) and node.lineno > last_return
        ]
        self.assertEqual(trailing, [], "deploy_s3_champion 的 return 后存在死代码")
        # 异步链可达：celery 任务模块必须引用部署服务（入队→worker 执行闭环）
        tasks_src = S3_DEPLOY_TASKS_PATH.read_text(encoding="utf-8")
        self.assertIn("deploy_s3_champion(", tasks_src,
                      "celery 任务未调用 s3 部署服务（异步链断裂）")

    def test_engine_mode_missing_recipe_raises_404(self):
        """engine 模式下配方不存在必须 404（证明 engine 分支可达执行）。

        2026-11-30 起走 HTTP（TestClient）——cast_deployment 补了审计面
        （request 参数与服务级审计），服务层直调既不再可行也不是本仓库
        认可的验收形态（服务层直调假绿教训）。"""
        import uuid as uuid_module

        from fastapi.testclient import TestClient

        from app.main import app
        from tests.auth_test_support import ensure_admin

        ensure_admin()
        client = TestClient(app)
        token = client.post(
            "/api/auth/login", data={"username": "admin", "password": "admin123"}
        ).json()["access_token"]
        headers = {"Authorization": "Bearer " + token}
        response = client.post(
            "/api/agent/servitize/cast-deployment",
            json={"recipe_id": str(uuid_module.uuid4()),
                  "project_id": str(uuid_module.uuid4()),
                  "max_trials": 5, "force": False, "mode": "engine"},
            headers=headers,
        )
        self.assertEqual(
            (response.status_code, response.json()["detail"]),
            (404, {"code": "RECIPE_NOT_FOUND"}),
            "engine 分支未按预期执行（历史缺陷：静默返回 201+null）",
        )


class TestRegisteredModelNaming(unittest.TestCase):
    """智能体 S3 注册模型命名语义（2026-12-08 用户反馈：agent-s3-{run8}
    信息量不足——名称要带算法中文名与固化配方名，描述带任务类型/配方/目标列）。"""

    def test_name_carries_recipe_and_algorithm(self):
        from app.services.agent.s3_deploy import _registered_name_and_description

        name, description = _registered_name_and_description(
            "738e3ff5-5856-4a7b-b47d-249178c9efce",
            "tightening-v1", "随机森林", "有监督",
            "DECIDE(判定（最终判定）（0-不合格，1-合格）)",
        )
        self.assertEqual(name, "agent-s3-738e3ff5 - tightening-v1 - 随机森林")
        self.assertIn("智能体 S3 验收冠军 · 有监督建模", description)
        self.assertIn("固化配方：tightening-v1", description)
        self.assertIn("目标列：DECIDE(判定（最终判定）（0-不合格，1-合格）)", description)

    def test_name_without_recipe_and_target(self):
        from app.services.agent.s3_deploy import _registered_name_and_description

        name, description = _registered_name_and_description(
            "e454d523-0000-0000-0000-000000000000", "", "One-Class SVM", "无监督", "",
        )
        self.assertEqual(name, "agent-s3-e454d523 - One-Class SVM")
        self.assertNotIn("固化配方", description)
        self.assertNotIn("目标列", description)
        self.assertIn("无监督建模", description)

    def test_long_recipe_name_truncated_but_run_anchor_stable(self):
        from app.services.agent.s3_deploy import _registered_name_and_description

        name, _ = _registered_name_and_description(
            "abc12345-0000-0000-0000-000000000000",
            "很长的配方名称" * 20, "随机森林", "有监督", "DECIDE",
        )
        self.assertTrue(name.startswith("agent-s3-abc12345 - "))
        self.assertLessEqual(len(name), 128)

    def test_algorithm_label_mapping_covers_trainer_families(self):
        from app.services.agent.s3_deploy import _ALGORITHM_LABELS

        for family in (
            "random_forest", "hist_gb", "gbdt", "extra_trees", "mlp",
            "lightgbm", "xgboost", "catboost", "logistic", "ensemble",
        ):
            self.assertIn(family, _ALGORITHM_LABELS)


if __name__ == "__main__":
    unittest.main()
