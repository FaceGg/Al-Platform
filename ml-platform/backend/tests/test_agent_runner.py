"""Agent Runner tests (AutoML Agent plan, Task A2.2/A2.3).

All LLM traffic is mocked at the runner's module boundary (run_s1/run_s2/
run_s4); the sandbox runs for real against a small frame; S3 uses an injected
deterministic trainer (the platform AutoML binding lands in P3).
"""

import os
import unittest
import uuid
from unittest import mock
from uuid import uuid4

os.environ.setdefault("LLM_MASTER_KEY", __import__(
    "cryptography.fernet", fromlist=["Fernet"]
).Fernet.generate_key().decode("ascii"))

import pandas as pd  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.models.agent_run import AgentRun  # noqa: E402
from app.services.agent import runner as runner_module  # noqa: E402
from app.services.agent.contracts import (  # noqa: E402
    AnalysisReport,
    FeatureScript,
    ReviewVerdict,
)
from app.services.llm_gateway import GatewayLLMConfig  # noqa: E402

Base.metadata.create_all(bind=engine)
_test_client = TestClient(__import__("app.main", fromlist=["app"]).app)

_REPORT = AnalysisReport(
    domain_hypothesis="tightening",
    domain_reasoning="扭矩域",
    focus_channels=[{"name": "dev", "columns": ["ACTUAL_TORQUE"], "why": "偏差"}],
    expected_important_features=[
        {"name_hint": "TORQUE_DEVIATION", "reason": "偏差主因", "priority": "high"}
    ],
    leakage_suspects=[{"column": "DECIDE_ONE", "why": "同源判定"}],
    feature_engineering_brief="派生偏差特征，剔除泄漏列",
)

_SCRIPT_OK = FeatureScript(
    script=(
        "import pandas as pd\n"
        "def transform(df):\n"
        "    out = df.drop(columns=['DECIDE_ONE'])\n"
        "    out['TORQUE_DEVIATION'] = out['ACTUAL_TORQUE'] - out['TARGET_TORQUE']\n"
        "    return out\n"
    ),
    description="偏差特征",
    generated_columns=["TORQUE_DEVIATION"],
    dropped_columns=["DECIDE_ONE"],
)


def _verdict(verdict_text: str, hints=None) -> ReviewVerdict:
    return ReviewVerdict(
        verdict=verdict_text,
        business_readiness="结论",
        next_iteration_hints=hints or [],
    )


def _config(profile_id: str):
    return GatewayLLMConfig(
        api_url="https://api.example.com/v1",
        api_key="sk-" + uuid4().hex,
        model_id="glm-4.6",
        temperature=None,
        timeout_seconds=30,
        profile_id=profile_id,
        profile_name="runner-test",
    )


def _trainer_passing(feature_df, y, hints):
    return {
        "metrics": {"recall_minority": 0.94, "f1": 0.9},
        "topk_metrics": [{"recall_minority": 0.94}, {"recall_minority": 0.93}],
        "importance": [
            {"feature": "TORQUE_DEVIATION", "importance": 0.6},
            {"feature": "ACTUAL_TORQUE", "importance": 0.3},
        ],
    }


def _frame(n: int = 40) -> pd.DataFrame:
    frame = pd.DataFrame(
        {
            "ACTUAL_TORQUE": [25.0 + (i % 5) * 0.2 for i in range(n)],
            "TARGET_TORQUE": [26.0] * n,
            "DECIDE_ONE": [i % 2 for i in range(n)],
            "DECIDE(判定结果)": [(i % 7 == 0) and 1 or 0 for i in range(n)],
        }
    )
    return frame


class RunnerHarness(unittest.TestCase):
    def build(self, monkeypatches: dict, run_kwargs=None, trainer=_trainer_passing, guidance=None):
        """Construct a runner with runner-module LLM functions patched."""
        from app.models.llm_profile import LLMProfile

        with SessionLocal() as db:
            profile = LLMProfile(
                name="runner-" + uuid4().hex[:6],
                api_url="https://api.runner-test-llm.com/v1/chat/completions",
                model_id="glm-4.6",
                is_default=False,
            )
            db.add(profile)
            db.commit()
            profile_id = str(profile.id)
            run_kwargs = dict(run_kwargs or {})
            run_kwargs.setdefault("target_column", "DECIDE(判定结果)")
            run = AgentRun(**run_kwargs)
            db.add(run)
            db.commit()
            run_id = run.id
        # One long-lived session for the run's lifetime (the runner commits).
        db = SessionLocal()
        run = db.get(AgentRun, run_id)
        for target, replacement in monkeypatches.items():
            self.addCleanup(setattr, runner_module, target, getattr(runner_module, target))
            setattr(runner_module, target, replacement)
        runner = runner_module.AgentRunner(
            db,
            run=run,
            config=_config(profile_id),
            profile_report={"row_count": 40},
            dataset_frame=_frame(),
            guidance=guidance,
            trainer=trainer,
        )
        self.addCleanup(db.close)
        return runner, db, run_id


class TestAgentRunner(RunnerHarness, unittest.TestCase):
    def test_accepted_single_round_records_model_and_memory(self):
        calls = {"s1": 0, "s4": 0}

        def fake_s1(db, **kwargs):
            calls["s1"] += 1
            return _REPORT, None, {"total_tokens": 500}

        def fake_s4(db, **kwargs):
            calls["s4"] += 1
            return _verdict("pass"), None, {"total_tokens": 300}

        from app.models.artifact import Artifact
        from app.models.project import Project

        def trainer_with_champion(feature_df, y, hints):
            from sklearn.dummy import DummyClassifier

            payload = dict(_trainer_passing(feature_df, y, hints))
            payload["champion_model"] = DummyClassifier(strategy="most_frequent").fit(
                feature_df, y
            )
            payload["champion_features"] = [str(name) for name in feature_df.columns]
            payload["champion_algorithm"] = "dummy"
            return payload

        with SessionLocal() as db:
            project = Project(name="runner-accepted-" + uuid4().hex[:6], owner_id=None)
            db.add(project)
            db.commit()
            project_id = uuid.UUID(str(project.id))

        runner, db, run_id = self.build(
            {
                "run_s1": fake_s1,
                "run_s2": lambda db, **kw: (_SCRIPT_OK, None, {"total_tokens": 200}),
                "run_s4": fake_s4,
            },
            run_kwargs={"project_id": project_id},
            trainer=trainer_with_champion,
        )
        result = runner.run_to_completion()
        self.assertEqual(result.status, "accepted")
        self.assertEqual(result.round_count, 1)
        self.assertEqual(result.llm_model_id, "glm-4.6")
        self.assertIsNotNone(result.llm_profile_id)
        self.assertEqual(result.token_used, 1000)
        self.assertTrue(result.memory_json["rounds"][0]["s2_attempts"][0]["ok"])
        self.assertEqual(calls["s1"], 1)
        # 验收即物化冠军工件：S2 特征工程脚本随身（自动标注等消费方
        # 按「模型+特征工程」一体加载——缺它则原始数据缺生成列报错）。
        champion_artifact_id = (result.result_json or {}).get("s3_champion_artifact_id")
        self.assertTrue(champion_artifact_id, "s3 champion artifact not persisted")
        champion_artifact = db.get(Artifact, uuid.UUID(champion_artifact_id))
        self.assertIsNotNone(champion_artifact)
        self.assertIn(
            "transform",
            str((champion_artifact.metadata_ or {}).get("feature_script") or ""),
        )

    def test_auto_servitize_fixates_recipe_on_acceptance(self):
        """「启动并服务化」回归（任务 b3e40686 实测）：验收通过后自动固化配方。

        曾因 runner 方法引用不存在的 self.dataset_frame（正确属性=self.frame，
        2a9a9501 引入即坏）在固化前 AttributeError 被吞进
        result_json.auto_servitize.error——配方从未固化、服务化无从续起。
        新项目无 running 部署 → 固化到配方为止，servitize=pending_no_deployment。
        """
        from app.models.project import Project
        from app.models.recipe import PipelineRecipe

        def fake_s1(db, **kwargs):
            return _REPORT, None, {"total_tokens": 100}

        with SessionLocal() as db:
            project = Project(name="runner-servitize-" + uuid4().hex[:6], owner_id=None)
            db.add(project)
            db.commit()
            project_id = uuid.UUID(str(project.id))

        runner, db, run_id = self.build(
            {
                "run_s1": fake_s1,
                "run_s2": lambda db, **kw: (_SCRIPT_OK, None, {"total_tokens": 100}),
                "run_s4": lambda db, **kw: (_verdict("pass"), None, {"total_tokens": 100}),
            },
            run_kwargs={"project_id": project_id},
            guidance={"auto_servitize": True},
        )
        result = runner.run_to_completion()
        self.assertEqual(result.status, "accepted")

        note = (result.result_json or {}).get("auto_servitize") or {}
        self.assertIsNone(note.get("error"), f"auto servitize failed: {note}")
        self.assertTrue(note.get("recipe_fixated"), f"recipe not fixated: {note}")
        recipe_id = note.get("recipe_id")
        self.assertTrue(recipe_id, "recipe_id missing from auto_servitize note")
        recipe = db.get(PipelineRecipe, uuid.UUID(str(recipe_id)))
        self.assertIsNotNone(recipe)
        # 无既有 running 部署 → 按设计固化到配方为止
        self.assertEqual(note.get("servitize"), "pending_no_deployment")

    def _build_with_auto_servitize(self):
        """共用骨架：新项目 + 全链 fake 通过 + auto_servitize=True。"""
        from app.models.project import Project

        with SessionLocal() as db:
            project = Project(name="runner-servitize-" + uuid4().hex[:6], owner_id=None)
            db.add(project)
            db.commit()
            project_id = uuid.UUID(str(project.id))
        passes = {
            "run_s1": lambda db, **kw: (_REPORT, None, {"total_tokens": 10}),
            "run_s2": lambda db, **kw: (_SCRIPT_OK, None, {"total_tokens": 10}),
            "run_s4": lambda db, **kw: (_verdict("pass"), None, {"total_tokens": 10}),
        }
        return self.build(
            passes,
            run_kwargs={"project_id": project_id},
            guidance={"auto_servitize": True},
        )

    def test_auto_servitize_skips_foreign_running_deployment(self):
        """a297e663 回归：自动服务化不得绑定其他任务的 running 部署——
        项目里有 running 部署但都不属于本任务 → pending_no_deployment + 说明。"""
        runner, db, _run_id = self._build_with_auto_servitize()
        foreign = mock.Mock()
        foreign.name = "智能体部署-b3e40686-9450a9"  # 12-29 实测被误绑的部署名
        foreign.model_version_id = None
        self.addCleanup(setattr, runner_module, "_running_deployments", runner_module._running_deployments)
        runner_module._running_deployments = lambda db, project_id: [foreign]
        result = runner.run_to_completion()
        note = (result.result_json or {}).get("auto_servitize") or {}
        self.assertIsNone(note.get("error"), f"auto servitize failed: {note}")
        self.assertEqual(note.get("servitize"), "pending_no_deployment")
        self.assertIn("不属于", note.get("servitize_note") or "")

    def test_auto_servitize_binds_owned_deployment(self):
        """归属命中（部署名带本 run8 段）→ 正常绑定起草三资产。"""
        runner, db, run_id = self._build_with_auto_servitize()
        owned = mock.Mock()
        owned.name = f"智能体部署-{str(run_id)[:8]}-abcd12"
        owned.id = uuid.uuid4()
        draft = mock.Mock()
        draft.deployment_id = owned.id
        draft.loop_config_id = uuid.uuid4()
        draft.model_api_id = uuid.uuid4()
        self.addCleanup(setattr, runner_module, "_running_deployments", runner_module._running_deployments)
        runner_module._running_deployments = lambda db, project_id: [owned]
        with mock.patch(
            "app.services.agent.servitize.servitize_recipe", return_value=draft
        ) as fake_servitize:
            result = runner.run_to_completion()
        note = (result.result_json or {}).get("auto_servitize") or {}
        self.assertIsNone(note.get("error"), f"auto servitize failed: {note}")
        self.assertEqual(note["servitize"]["deployment_id"], str(owned.id))
        fake_servitize.assert_called_once()
        self.assertEqual(fake_servitize.call_args.kwargs["deployment_id"], owned.id)

    def test_s2_network_wall_budget_escalates(self):
        """S2 网络失败累计墙钟达预算（2h）即升级——次数未超限也拦。

        a297e663 实证恢复窗口 41 分钟（预算须给足余量），但 8 次 × 单次 1h
        重连护栏相乘最坏挂 8h 不许。假时钟：每次调用耗 1h 后放弃。"""
        class _FakeClock:
            def __init__(self):
                self.now = 0.0

            def monotonic(self):
                return self.now

        clock = _FakeClock()

        def fake_s2(db, **kwargs):
            clock.now += 3600.0  # 单次调用 1h 重连护栏耗尽
            return None, "llm_call_failed: ReadTimeout: no progress", {"total_tokens": 10}

        runner, db, _run_id = self.build(
            {
                "run_s1": lambda db, **kw: (_REPORT, None, {"total_tokens": 10}),
                "run_s2": fake_s2,
                "run_s4": lambda db, **kw: (_verdict("pass"), None, {"total_tokens": 10}),
                "time": clock,
            },
        )
        result = runner.run_to_completion()
        self.assertEqual(result.status, "waiting_escalate")
        self.assertEqual(result.error_code, "AGENT_S2_LLM_FAILED")
        detail = result.memory_json["escalation"]["detail"]
        self.assertIn("7200", detail, f"escalation detail should carry wall seconds: {detail}")

    def test_s3_feature_table_persisted_as_dataset_artifact(self):
        """特征表工件（可追溯性，2026-12-01）：S2 特征工程表落盘为 dataset。

        此前特征表只在内存喂训练器——用户新建自动建模任务时拿不到模型
        实际吃的数据，选原始数据集 + 手填特征列名 →「input columns are
        missing」。落盘后：工件在项目数据集列表可见（source=agent_features
        不被内部归一化过滤）、metadata 带真实列 schema 与定稿脚本、档案
        rounds.s3.feature_dataset 与 memory 指针留痕。
        """
        from app.models.artifact import Artifact
        from app.models.project import Project

        with SessionLocal() as db:
            project = Project(name="runner-features-" + uuid4().hex[:6], owner_id=None)
            db.add(project)
            db.commit()
            project_id = str(project.id)

        def fake_s1(db, **kwargs):
            return _REPORT, None, {"total_tokens": 100}

        runner, db, run_id = self.build(
            {
                "run_s1": fake_s1,
                "run_s2": lambda db, **kw: (_SCRIPT_OK, None, {"total_tokens": 100}),
                "run_s4": lambda db, **kw: (_verdict("pass"), None, {"total_tokens": 100}),
            },
            run_kwargs={"project_id": uuid.UUID(project_id)},
        )
        result = runner.run_to_completion()
        self.assertEqual(result.status, "accepted")
        artifact_id = result.memory_json.get("feature_dataset_artifact_id")
        self.assertTrue(artifact_id, "feature dataset artifact id missing from memory")
        self.assertEqual(
            result.memory_json.get("feature_dataset_name"),
            f"智能体特征表-{str(run_id)[:8]}",
        )
        artifact = db.get(Artifact, uuid.UUID(artifact_id))
        self.assertIsNotNone(artifact)
        self.assertEqual(artifact.type, "dataset")
        metadata = artifact.metadata_ or {}
        self.assertEqual(metadata.get("source"), "agent_features")
        self.assertEqual(metadata.get("run_id"), str(run_id))
        self.assertEqual(metadata.get("row_count"), 40)
        # 落盘含标签列（S2 输出原样）：自动建模可自行选目标列
        self.assertIn("DECIDE(判定结果)", metadata.get("feature_columns") or [])
        self.assertIn("TORQUE_DEVIATION", metadata.get("feature_columns") or [])
        self.assertIn("transform", metadata.get("feature_script") or "")
        entry = result.memory_json["rounds"][0]["s3"]
        self.assertEqual(entry["feature_dataset"]["artifact_id"], artifact_id)
        self.assertEqual(entry["feature_dataset"]["columns"], 4)

    def test_feature_table_persist_failure_does_not_block_training(self):
        """落盘失败不阻断任务：训练链继续，memory 留痕失败事实。"""
        from app.models.project import Project

        def fake_s1(db, **kwargs):
            return _REPORT, None, {"total_tokens": 100}

        with SessionLocal() as db:
            project = Project(name="runner-features-fail-" + uuid4().hex[:6], owner_id=None)
            db.add(project)
            db.commit()
            project_id = uuid.UUID(str(project.id))

        with mock.patch(
            "app.services.artifact_service.build_artifact_service",
            side_effect=RuntimeError("disk full"),
        ):
            runner, db, run_id = self.build(
                {
                    "run_s1": fake_s1,
                    "run_s2": lambda db, **kw: (_SCRIPT_OK, None, {"total_tokens": 100}),
                    "run_s4": lambda db, **kw: (_verdict("pass"), None, {"total_tokens": 100}),
                },
                run_kwargs={"project_id": project_id},
            )
            result = runner.run_to_completion()
        self.assertEqual(result.status, "accepted")
        self.assertIsNone(result.memory_json.get("feature_dataset_artifact_id"))
        self.assertIn("落盘失败", result.memory_json.get("feature_dataset_note", ""))

    def test_stage_artifacts_persist_per_stage_into_round_memory(self):
        """§7 任务档案：S1 分析/S2 特征/S3 训练/S4 门禁与评审逐阶段落 memory。"""
        def fake_s1(db, **kwargs):
            return _REPORT, None, {"total_tokens": 100}

        runner, db, run_id = self.build(
            {
                "run_s1": fake_s1,
                "run_s2": lambda db, **kw: (_SCRIPT_OK, None, {"total_tokens": 100}),
                "run_s4": lambda db, **kw: (_verdict("pass"), None, {"total_tokens": 100}),
            }
        )
        result = runner.run_to_completion()
        self.assertEqual(result.status, "accepted")
        entry = result.memory_json["rounds"][0]
        self.assertEqual(entry["s1"]["domain"], _REPORT.domain_hypothesis)
        self.assertTrue(entry["s1"]["focus_channels"])
        self.assertEqual(entry["s2"]["data_shape"], _SCRIPT_OK.data_shape)
        self.assertTrue(entry["s2"]["generated_columns"])
        self.assertIn("recall_minority", entry["s3"]["metrics"])
        self.assertTrue(entry["s3"]["importance"])
        self.assertTrue(entry["s4"]["gate_passed"])
        self.assertEqual(entry["review"]["verdict"], "pass")
        self.assertIn("readiness", entry["review"])

    def test_s1_digest_records_reasons_and_columns(self):
        """a297e663 回归：S1 档案的 reason/columns 必须取自契约字段 why/column——
        此前 getattr 取 reason/columns 取不到，档案恒为空值，优化报告据此误判
        「S1 产物字段大面积空缺」。"""
        report = AnalysisReport(
            **{
                **_REPORT.model_dump(),
                "data_quality_actions": [
                    {"column": "ACTUAL_TORQUE_TWO", "issue": "单轴行整列缺失", "action": "impute+flag"}
                ],
            }
        )
        digest = runner_module.AgentRunner._s1_digest(report)
        self.assertEqual(digest["focus_channels"], [{"channel": "dev", "reason": "偏差"}])
        self.assertEqual(digest["leakage"], [{"column": "DECIDE_ONE", "reason": "同源判定"}])
        self.assertEqual(
            digest["quality_actions"],
            [{"action": "impute+flag", "columns": ["ACTUAL_TORQUE_TWO"]}],
        )

    def test_note_reconnect_persists_reconnect_status(self):
        """回归（2026-12-31 任务 a297e663 重跑实证）：重连上报用了本模块未定义的 utcnow，
        NameError 被兜底 except 吞掉——「正在重连（第 N 次）」自 181c2a14 引入起从未落档，
        页面只能看到任务像卡住。"""
        runner, db, run_id = self.build({})
        runner._note_reconnect(3, 30, RuntimeError("ReadTimeout: timed out"))
        db.expire_all()
        note = db.get(AgentRun, run_id).memory_json.get("reconnect")
        self.assertIsNotNone(note, "重连状态必须落档（前端「正在重连」的数据源）")
        self.assertEqual((note["attempt"], note["total"]), (3, 30))
        self.assertIn("ReadTimeout", note["error"])
        self.assertTrue(note["at"])

    def test_s3_trains_on_full_data_replay_not_sandbox_sample(self):
        """回归（85bd8c96）：S3 必须全量重放特征脚本，特征行数=标签行数。

        沙箱验证跑 S2_SAMPLE_ROWS 样本；修复前样本输出被直接喂给训练器，
        与全量标签行数错位 → train_test_split ValueError 崩溃。
        """
        def fake_s1(db, **kwargs):
            return _REPORT, None, {"total_tokens": 100}

        seen_shapes = []

        def trainer(feature_df, y, hints):
            seen_shapes.append((int(feature_df.shape[0]), int(len(y))))
            return {
                "metrics": {"recall_minority": 0.94, "f1": 0.9},
                "topk_metrics": [{"recall_minority": 0.94}],
                "importance": [{"feature": "TORQUE_DEVIATION", "importance": 0.6}],
            }

        runner, db, run_id = self.build(
            {
                "run_s1": fake_s1,
                "run_s2": lambda db, **kw: (_SCRIPT_OK, None, {"total_tokens": 100}),
                "run_s4": lambda db, **kw: (_verdict("pass"), None, {"total_tokens": 100}),
            },
            trainer=trainer,
        )
        result = runner.run_to_completion()
        self.assertEqual(result.status, "accepted")
        # 全量 40 行（_frame 默认）而非 5000 行样本；且特征与标签等长。
        self.assertEqual(seen_shapes[0], (40, 40))

    def test_s3_never_feeds_target_column_into_features(self):
        """回归（真机 7c9415b1）：标签列不得进入特征矩阵。

        target_must_survive 契约下 S2 脚本原样透传目标列（_SCRIPT_OK 不剔除
        DECIDE(判定结果)）；修复前该列随全量重放直接喂训练器 → 标签自泄漏、
        全指标 1.0 假完美。平台侧必须在训练前无条件剥离并留痕。
        """
        seen_columns = []

        def trainer(feature_df, y, hints):
            seen_columns.append(list(feature_df.columns))
            return {
                "metrics": {"recall_minority": 0.94, "f1": 0.9},
                "topk_metrics": [{"recall_minority": 0.94}],
                "importance": [{"feature": "TORQUE_DEVIATION", "importance": 0.6}],
            }

        runner, db, run_id = self.build(
            {
                "run_s1": lambda db, **kw: (_REPORT, None, {"total_tokens": 100}),
                "run_s2": lambda db, **kw: (_SCRIPT_OK, None, {"total_tokens": 100}),
                "run_s4": lambda db, **kw: (_verdict("pass"), None, {"total_tokens": 100}),
            },
            trainer=trainer,
        )
        result = runner.run_to_completion()
        self.assertEqual(result.status, "accepted")
        self.assertNotIn("DECIDE(判定结果)", seen_columns[0])
        # 档案留痕：排障与评审可见"标签列已被平台剥离"。
        with SessionLocal() as db2:
            memory = db2.get(AgentRun, run_id).memory_json
        self.assertEqual(
            memory["rounds"][0]["s3"]["target_excluded_from_features"],
            "DECIDE(判定结果)",
        )

    def test_s4_fail_carries_hints_into_next_round_s1(self):
        seen_memories = []

        def fake_s1(db, **kwargs):
            seen_memories.append(kwargs.get("prior_memory"))
            return _REPORT, None, {"total_tokens": 100}

        verdicts = ["fail", "pass"]

        def fake_s4(db, **kwargs):
            return _verdict(verdicts.pop(0), hints=["补充分组特征"]), None, {"total_tokens": 100}

        runner, db, _ = self.build(
            {
                "run_s1": fake_s1,
                "run_s2": lambda db, **kw: (_SCRIPT_OK, None, {"total_tokens": 100}),
                "run_s4": fake_s4,
            }
        )
        result = runner.run_to_completion()
        self.assertEqual(result.status, "accepted")
        self.assertEqual(result.round_count, 2)
        self.assertIsNone(seen_memories[0])
        self.assertIsNotNone(seen_memories[1])
        self.assertIn("补充分组特征", str(seen_memories[1]["hints"]))

    def test_s2_non_convergence_escalates_with_attempts(self):
        def fake_s2(db, **kwargs):
            return None, "contract_violation: bad", {"total_tokens": 10}

        runner, db, _ = self.build(
            {
                "run_s1": lambda db, **kw: (_REPORT, None, {"total_tokens": 10}),
                "run_s2": fake_s2,
            }
        )
        result = runner.run_to_completion()
        self.assertEqual(result.status, "waiting_escalate")
        self.assertEqual(result.error_code, "AGENT_S2_NOT_CONVERGED")
        self.assertEqual(len(result.memory_json["rounds"][0]["s2_attempts"]), 8)

    def test_same_error_three_times_triggers_meta_hint(self):
        meta_flags = []

        def fake_s2(db, **kwargs):
            meta_flags.append(kwargs.get("meta_hint"))
            return None, "contract_violation: bad", {"total_tokens": 10}

        runner, db, _ = self.build(
            {
                "run_s1": lambda db, **kw: (_REPORT, None, {"total_tokens": 10}),
                "run_s2": fake_s2,
            }
        )
        runner.run_to_completion()
        self.assertEqual(len(meta_flags), 8)
        self.assertFalse(any(meta_flags[:3]))
        self.assertTrue(all(meta_flags[3:]))

    def test_token_budget_fuse_escalates(self):
        runner, db, _ = self.build(
            {
                "run_s1": lambda db, **kw: (_REPORT, None, {"total_tokens": 1000}),
                "run_s2": lambda db, **kw: (_SCRIPT_OK, None, {"total_tokens": 1000}),
            },
            run_kwargs={"token_budget": 1500},
        )
        result = runner.run_to_completion()
        self.assertEqual(result.status, "waiting_escalate")
        self.assertEqual(result.error_code, "AGENT_TOKEN_BUDGET_EXCEEDED")

    def test_s1_llm_failure_gets_distinct_code_and_persisted_detail(self):
        """486ea7f9 回归：LLM 层失败（超时）不得误报为契约失败，且原因必须落档案。"""
        detail = "llm_call_failed: ReadTimeout: timed out"
        runner, db, _ = self.build(
            {"run_s1": lambda db, **kw: (None, detail, {})}
        )
        result = runner.run_to_completion()
        self.assertEqual(result.status, "waiting_escalate")
        self.assertEqual(result.error_code, "AGENT_S1_LLM_FAILED")
        escalation = result.memory_json["escalation"]
        self.assertEqual(escalation["code"], "AGENT_S1_LLM_FAILED")
        self.assertEqual(escalation["detail"], detail)
        self.assertEqual(escalation["round"], 1)

    def test_s1_contract_violation_keeps_code_and_carries_detail(self):
        runner, db, _ = self.build(
            {"run_s1": lambda db, **kw: (None, "contract_violation: missing domain", {})}
        )
        result = runner.run_to_completion()
        self.assertEqual(result.status, "waiting_escalate")
        self.assertEqual(result.error_code, "AGENT_S1_CONTRACT_FAILED")
        self.assertEqual(
            result.memory_json["escalation"]["detail"],
            "contract_violation: missing domain",
        )

    def test_gate_failure_never_consults_review_and_bounded_rounds(self):
        s4_calls = []

        def fake_s4(db, **kwargs):
            s4_calls.append(1)
            return _verdict("pass"), None, {"total_tokens": 10}

        def trainer_weak(feature_df, y, hints):
            return {
                "metrics": {"recall_minority": 0.50},
                "topk_metrics": [{"recall_minority": 0.95}, {"recall_minority": 0.50}],
                "importance": [{"feature": "DECIDE_ONE", "importance": 0.9}],
            }

        runner, db, _ = self.build(
            {
                "run_s1": lambda db, **kw: (_REPORT, None, {"total_tokens": 10}),
                "run_s2": lambda db, **kw: (_SCRIPT_OK, None, {"total_tokens": 10}),
                "run_s4": fake_s4,
            },
            trainer=trainer_weak,
        )
        result = runner.run_to_completion()
        self.assertEqual(result.status, "waiting_escalate")
        self.assertEqual(result.error_code, "AGENT_MAX_ROUNDS")
        self.assertEqual(result.round_count, 3)
        # The review was never consulted: gates veto before the LLM runs.
        self.assertEqual(s4_calls, [])
        hints = result.memory_json["rounds"][0]["hints"]
        self.assertTrue(any("recall_minority" in hint for hint in hints))
        self.assertTrue(any("leakage_in_top10" in hint for hint in hints))


_ANOMALY_REPORT = AnalysisReport(
    domain_hypothesis="tightening",
    domain_reasoning="无监督正常性画像",
    focus_channels=[{"name": "torque", "columns": ["ACTUAL_TORQUE"], "why": "主参数"}],
    expected_important_features=[
        {"name_hint": "ACTUAL_TORQUE", "reason": "主导离群分数", "priority": "high"}
    ],
    leakage_suspects=[{"column": "DECIDE_ONE", "why": "疑似结果标签列，须剔除"}],
    feature_engineering_brief="剔除标签列与常数列，保留数值参数",
)


def _trainer_anomaly_passing(feature_df, y, hints):
    """无监督训练器 fake：形状与 anomaly_trainer 对齐（y 恒 None）。"""
    assert y is None, "无监督任务 S3 必须传 y=None"
    assert hints.get("task_type") == "anomaly"
    from sklearn.ensemble import IsolationForest
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    model = Pipeline([
        ("scaler", StandardScaler()),
        ("detector", IsolationForest(n_estimators=20, random_state=0)),
    ]).fit(feature_df)
    return {
        "metrics": {
            "synthetic_auc": 0.92,
            "perturbation_recall": 0.55,
            "normal_fpr": 0.01,
            "stability": 0.9,
        },
        "topk_metrics": [{"synthetic_auc": 0.92}, {"synthetic_auc": 0.88}],
        "importance": [],
        "minority_test_count": None,
        "evaluation": {"threshold_score": 0.0},
        "champion_model": model,
        "champion_features": [str(name) for name in feature_df.columns],
        "champion_algorithm": "iforest",
    }


class TestAgentRunnerAnomaly(RunnerHarness, unittest.TestCase):
    """无监督分支（技术方案 §3.4）：范式门禁/hints/y=None 全链。"""

    def build_anomaly(self, trainer=_trainer_anomaly_passing, extra_patches=None):
        patches = {
            "run_s1": lambda db, **kw: (
                (kw.get("task_type") == "anomaly") and _ANOMALY_REPORT or _REPORT,
                None,
                {"total_tokens": 100},
            ),
            "run_s2": lambda db, **kw: (_SCRIPT_OK, None, {"total_tokens": 100}),
            "run_s4": lambda db, **kw: (_verdict("pass"), None, {"total_tokens": 100}),
        }
        patches.update(extra_patches or {})
        return self.build(
            patches,
            run_kwargs={
                "target_column": None,
                "guidance_json": {"task_type": "anomaly", "modeling": {"contamination": 0.02}},
            },
            trainer=trainer,
            # executor 真实链路从 run.guidance_json 读 guidance 传入 runner；
            # harness 直接对齐该形态（guidance 携带范式）。
            guidance={"task_type": "anomaly", "modeling": {"contamination": 0.02}},
        )

    def test_anomaly_task_reaches_accepted_without_target(self):
        """无监督任务全链：无目标列、anomaly 门禁键、范式随 guidance 固化。"""
        runner, db, run_id = self.build_anomaly()
        # 冠军物化依赖 artifact 存储配置——patch 掉（本用例验证全链状态机）
        with mock.patch.object(runner_module.AgentRunner, "_persist_s3_champion", lambda self_, _result, **kwargs: None):
            result = runner.run_to_completion()
        self.assertEqual(result.status, "accepted")
        self.assertIsNone(result.target_column)
        entry = result.memory_json["rounds"][0]
        # 放宽后的底线门禁（2026-12-01）：synthetic_auc 0.65、stability 0.6
        self.assertEqual(entry["s4"]["gates"].get("synthetic_auc"), 0.65)
        self.assertEqual(entry["s4"]["gates"].get("stability"), 0.6)
        self.assertIn("normal_fpr", entry["s4"]["gates"])
        self.assertNotIn("recall_minority", entry["s4"]["gates"])
        self.assertTrue(entry["s4"]["gate_passed"])

    def test_anomaly_score_stats_artifact_persists_calibration(self):
        """回归锁（2026-11-13 审计 P0-2）：无监督冠军必须持久化标定工件。

        标定阈值 + 201 点分位表是推理判定锚点（§6.6A）与运行期 PSI 漂移
        基线的唯一来源。智能体 S3 冠军链无 TrainingJob 载体——缺失会让
        推理侧解析不到阈值 → 回退 ONNX label 端口（AE 是占位全 1 → 恒判
        正常），监控静默失能。
        """
        import json
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace

        runner, db, _ = self.build_anomaly()
        captured: dict = {}

        class _FakeArtifactService:
            def create_from_file(self, project_id, path, name, kind, metadata=None, commit=True):
                captured["name"] = name
                captured["kind"] = kind
                captured["metadata"] = dict(metadata or {})
                captured["payload"] = json.loads(Path(path).read_text(encoding="utf-8"))
                return SimpleNamespace(id=uuid4())

        trainer_result = {
            "metrics": {"synthetic_auc": 0.92, "normal_fpr": 0.01},
            "contamination": 0.02,
            "evaluation": {
                "threshold_score": 0.75,
                "calibrated_threshold": 0.75,
                "calibration": {"probabilities": [0.0, 1.0], "quantile_points": [-1.0, 1.0]},
            },
        }
        champion = {"algorithm": "iforest", "features": ["f0", "f1"]}
        with tempfile.TemporaryDirectory() as tmp:
            stats_id = runner._persist_anomaly_score_stats(
                _FakeArtifactService(), trainer_result, champion, tmp,
            )
        self.assertIsNotNone(stats_id)
        self.assertEqual(captured["kind"], "report")
        self.assertEqual(captured["metadata"].get("kind"), "anomaly_score_stats")
        payload = captured["payload"]
        self.assertEqual(payload["threshold_score"], 0.75)
        self.assertEqual(payload["contamination"], 0.02)
        self.assertEqual(payload["feature_columns"], ["f0", "f1"])
        self.assertEqual(payload["calibration"]["quantile_points"], [-1.0, 1.0])

    def test_supervised_run_persists_no_score_stats(self):
        """监督链路不受影响：标定工件只属无监督分支（零回归）。"""
        runner, db, _ = self.build_anomaly()
        runner.task_type = "supervised"
        self.assertIsNone(runner._persist_anomaly_score_stats(
            object(), {"evaluation": {"threshold_score": 0.5}}, {}, ".",
        ))

    def test_known_anomaly_rows_validated_after_gate_pass(self):
        """已知异常样本弱监督验证（技术方案 §3.4 S4）：门禁通过后冠军模型
        对样本打分，检出率进 metrics 与 s4 digest 证据（不设一票否决）。"""
        captured = {}

        def fake_s4(db, **kwargs):
            captured["metrics"] = kwargs.get("metrics")
            return _verdict("pass"), None, {"total_tokens": 10}

        runner, db, _ = self.build_anomaly(
            extra_patches={
                "run_s4": lambda db, **kw: (
                    captured.__setitem__("metrics", kw.get("metrics")) or (_verdict("pass"), None, {"total_tokens": 10})
                ),
            },
        )
        # guidance 注入已知异常样本（evaluation 段）
        runner.guidance["evaluation"] = {
            "known_anomaly_rows": [
                {"s1": 9.0, "s2": -8.0, "s3": 1.0, "s4": -1.0},
                {"s1": -7.0, "s2": 6.0, "s3": -1.0, "s4": 1.0},
            ],
        }
        # 冠军物化依赖 artifact 存储配置——本用例只验证检出率进 metrics，patch 掉
        with mock.patch.object(
            runner_module.AgentRunner, "_persist_s3_champion", lambda self_, _result, **kwargs: None,
        ):
            result = runner.run_to_completion()
        self.assertEqual(result.status, "accepted")
        # 检出率进 S4 评审看到的 metrics（LLM 评审与证据面板同源）
        self.assertIn("known_anomaly_detection_rate", captured["metrics"])
        entry = result.memory_json["rounds"][0]
        validation = entry["s4"].get("known_anomaly_validation")
        self.assertIsNotNone(validation)
        self.assertEqual(validation["sample_count"], 2)
        self.assertIn("detection_rate", validation)
        self.assertIn("per_row", validation)
        # precision@k（§3.3 第二层）：训练数据抽正常对照混合打分——报警预算
        # （k=已知异常数）内的真异常占比，检出率的精度侧互补口径
        self.assertIn("precision_at_k", validation)
        self.assertIn("precision", validation["precision_at_k"])

    def test_anomaly_gate_failure_loops_with_anomaly_metric_hint(self):
        """synthetic_auc 门禁未过 → 打回 S1，hints 带 anomaly 指标名。"""
        s4_calls = []

        def trainer_weak(feature_df, y, hints):
            return {
                "metrics": {
                    "synthetic_auc": 0.60,
                    "perturbation_recall": 0.1,
                    "normal_fpr": 0.4,
                    "stability": 0.5,
                },
                "topk_metrics": [{"synthetic_auc": 0.60}],
                "importance": [],
                "minority_test_count": None,
            }

        runner, db, _ = self.build_anomaly(
            trainer=trainer_weak,
            extra_patches={
                "run_s4": lambda db, **kw: (s4_calls.append(1) or (_verdict("pass"), None, {"total_tokens": 10})),
            },
        )
        result = runner.run_to_completion()
        self.assertEqual(result.status, "waiting_escalate")
        self.assertEqual(result.error_code, "AGENT_MAX_ROUNDS")
        # 评审从未被咨询：门禁在 LLM 之前一票否决（与监督侧同语义）。
        self.assertEqual(s4_calls, [])
        hints = result.memory_json["rounds"][0]["hints"]
        self.assertTrue(any("synthetic_auc" in hint for hint in hints))
        self.assertTrue(any("normal_fpr" in hint for hint in hints))

    def test_anomaly_reverse_fpr_gate_blocks_high_false_positive_rate(self):
        """normal_fpr 反向门禁（越低越好）：误报率超阈值必须被拦。"""
        def trainer_leaky(feature_df, y, hints):
            return {
                "metrics": {
                    "synthetic_auc": 0.95,
                    "perturbation_recall": 0.8,
                    "normal_fpr": 0.30,
                    "stability": 0.9,
                },
                "topk_metrics": [{"synthetic_auc": 0.95}],
                "importance": [],
                "minority_test_count": None,
            }

        runner, db, _ = self.build_anomaly(trainer=trainer_leaky)
        result = runner.run_to_completion()
        self.assertEqual(result.status, "waiting_escalate")
        hints = result.memory_json["rounds"][0]["hints"]
        self.assertTrue(any("normal_fpr" in hint for hint in hints))


class TestAgentRunnerSkills(RunnerHarness, unittest.TestCase):
    """已安装技能运行时接入（2026-12-15，实施计划 §4.2）。

    注入通道接线：S1/S2/S4 引述块透传、落档 injected_skills（版本+指纹）、
    停用/缺失跳过并记 injected_skills_missing、无技能时行为与之前逐字节一致。
    """

    def _make_skills(self, db):
        from app.models.agent_skill import AgentSkill

        base = AgentSkill(
            name=f"runner-dep-base-{uuid4().hex[:6]}",
            description="依赖基础技能",
            version="v1.0.0",
            skill_md=(
                "---\nname: base\nversion: v1.0.0\n---\n\n"
                "# base\n分析方法：先做工况分片。"
            ),
        )
        child = AgentSkill(
            name=f"runner-dep-child-{uuid4().hex[:6]}",
            description="依赖基础技能的子技能",
            version="v2.0.0",
            skill_md=(
                f"---\nname: child\nversion: v2.0.0\ndependencies:\n  - {base.name}\n---\n\n"
                "# child\n检查清单：偏差特征优先。"
            ),
        )
        db.add_all([base, child])
        db.commit()
        ids = [base.id, child.id]
        self.addCleanup(self._delete_skills, ids)
        return base, child

    @staticmethod
    def _delete_skills(ids):
        from app.database import SessionLocal
        from app.models.agent_skill import AgentSkill

        with SessionLocal() as cleanup_db:
            cleanup_db.query(AgentSkill).filter(AgentSkill.id.in_(ids)).delete(
                synchronize_session=False
            )
            cleanup_db.commit()

    def test_skill_injected_into_s1_s2_and_archived(self):
        with SessionLocal() as db:
            base, child = self._make_skills(db)
        captured: dict = {}

        def fake_s1(db, **kwargs):
            captured["s1_skill"] = kwargs.get("skill_references")
            return _REPORT, None, {"total_tokens": 100}

        def fake_s2(db, **kwargs):
            captured["s2_skill"] = kwargs.get("skill_references")
            return _SCRIPT_OK, None, {"total_tokens": 100}

        def fake_s4(db, **kwargs):
            captured["s4_skill"] = kwargs.get("skill_references")
            return _verdict("pass"), None, {"total_tokens": 50}

        runner, db, run_id = self.build(
            {"run_s1": fake_s1, "run_s2": fake_s2, "run_s4": fake_s4},
            guidance={"skill_ids": [str(child.id)]},
        )
        result = runner.run_to_completion()
        self.assertEqual(result.status, "accepted")
        # S1 与 S2 都拿到同一个技能引述块；被依赖者排前
        block = captured["s1_skill"]
        self.assertIsNotNone(block)
        self.assertIn("【已安装技能开始】", block)
        self.assertIn(base.name, block)
        self.assertIn(child.name, block)
        self.assertLess(block.index(base.name), block.index(child.name))
        self.assertEqual(captured["s2_skill"], block)
        # S4 结果评审拿到同一个引述块（2026-12-30 技能拓展：S4 纳入覆盖）
        self.assertEqual(captured["s4_skill"], block)
        # 落档：版本 + 内容指纹 + 来源（selected/dependency）
        memory = db.get(AgentRun, uuid.UUID(str(run_id))).memory_json
        records = memory.get("injected_skills") or []
        self.assertEqual(len(records), 2)
        by_name = {record["name"]: record for record in records}
        self.assertIn(base.name, by_name)
        self.assertEqual(by_name[child.name]["source"], "selected")
        self.assertEqual(by_name[base.name]["source"], "dependency")
        self.assertEqual(by_name[child.name]["version"], "v2.0.0")
        self.assertTrue(by_name[child.name].get("sha256"))
        self.assertFalse(by_name[child.name].get("truncated"))
        self.assertNotIn("injected_skills_missing", memory)
        # 使用统计：两个技能各 +1
        db.expire_all()
        from app.models.agent_skill import AgentSkill

        base_row = db.get(AgentSkill, base.id)
        child_row = db.get(AgentSkill, child.id)
        self.assertEqual(base_row.use_count, 1)
        self.assertEqual(child_row.use_count, 1)
        self.assertIsNotNone(child_row.last_used_at)

    def test_skill_missing_and_disabled_recorded_not_blocking(self):
        with SessionLocal() as db:
            from app.models.agent_skill import AgentSkill

            off = AgentSkill(
                name=f"runner-off-{uuid4().hex[:6]}",
                description="已停用技能",
                enabled=False,
                skill_md="---\nname: off\n---\n停用正文",
            )
            db.add(off)
            db.commit()
            off_id = str(off.id)
            off_name = off.name
            self.addCleanup(self._delete_skills, [off.id])
        bogus = str(uuid4())
        captured: dict = {}

        def fake_s1(db, **kwargs):
            captured["skill"] = kwargs.get("skill_references")
            return _REPORT, None, {"total_tokens": 100}

        runner, db, run_id = self.build(
            {
                "run_s1": fake_s1,
                "run_s2": lambda db, **kw: (_SCRIPT_OK, None, {"total_tokens": 100}),
                "run_s4": lambda db, **kw: (_verdict("pass"), None, {"total_tokens": 50}),
            },
            guidance={"skill_ids": [bogus, off_id]},
        )
        result = runner.run_to_completion()
        self.assertEqual(result.status, "accepted")  # 停用/缺失不阻断建模
        self.assertIsNone(captured["skill"])  # 无可用技能 → 无注入块
        memory = db.get(AgentRun, uuid.UUID(str(run_id))).memory_json
        missing = memory.get("injected_skills_missing") or []
        self.assertIn(bogus, missing)  # 缺失按请求 id 记
        self.assertIn(off_name, missing)  # 停用按名称记（人可读）
        self.assertNotIn("injected_skills", memory)
        # 未找到/已停用已在 injected_skills_missing 里，不重复进解析告警
        self.assertNotIn("injected_skills_notes", memory)

    def test_skill_usage_counted_only_after_s1_succeeds(self):
        """使用次数在 S1 模型调用成功后才计：S1 网络失败的任务不计数（复审 C4）。"""
        with SessionLocal() as db:
            base, child = self._make_skills(db)

        def failing_s1(db, **kwargs):
            return None, "llm_call_failed: ReadTimeout: upstream timed out", {}

        runner, db, run_id = self.build(
            {"run_s1": failing_s1}, guidance={"skill_ids": [str(child.id)]}
        )
        result = runner.run_to_completion()
        self.assertEqual(result.status, "waiting_escalate")
        self.assertEqual(result.error_code, "AGENT_S1_LLM_FAILED")
        # 注入记录仍在档案里（注入了），但使用次数不动（没被用上）
        memory = db.get(AgentRun, uuid.UUID(str(run_id))).memory_json
        self.assertEqual(len(memory.get("injected_skills") or []), 2)
        db.expire_all()
        from app.models.agent_skill import AgentSkill

        self.assertEqual(db.get(AgentSkill, base.id).use_count, 0)
        self.assertEqual(db.get(AgentSkill, child.id).use_count, 0)

    def test_skill_dependency_missing_warning_archived(self):
        """声明的依赖未安装：技能照常注入，「少注入了什么」随档案落库（复审 C5）。"""
        with SessionLocal() as db:
            from app.models.agent_skill import AgentSkill

            orphan = AgentSkill(
                name=f"runner-orphan-{uuid4().hex[:6]}",
                description="依赖未安装的技能",
                version="v1.0.0",
                skill_md=(
                    "---\nname: orphan\nversion: v1.0.0\ndependencies:\n"
                    "  - runner-not-installed-dependency\n---\n\n# orphan\n检查清单：先看缺失。"
                ),
            )
            db.add(orphan)
            db.commit()
            orphan_id = str(orphan.id)
            orphan_name = orphan.name
            self.addCleanup(self._delete_skills, [orphan.id])
        runner, db, run_id = self.build(
            {
                "run_s1": lambda db, **kw: (_REPORT, None, {"total_tokens": 100}),
                "run_s2": lambda db, **kw: (_SCRIPT_OK, None, {"total_tokens": 100}),
                "run_s4": lambda db, **kw: (_verdict("pass"), None, {"total_tokens": 50}),
            },
            guidance={"skill_ids": [orphan_id]},
        )
        result = runner.run_to_completion()
        self.assertEqual(result.status, "accepted")
        memory = db.get(AgentRun, uuid.UUID(str(run_id))).memory_json
        self.assertEqual(
            [record["name"] for record in memory["injected_skills"]], [orphan_name]
        )
        notes = memory.get("injected_skills_notes") or []
        self.assertEqual(len(notes), 1)
        self.assertIn("runner-not-installed-dependency", notes[0])
        self.assertNotIn("injected_skills_missing", memory)

    def test_sandbox_runs_without_open_transaction(self):
        """审计链锁修复：模型调用返回后、进入沙箱前已提交——不带着出口审计的
        审计链行锁跨最长 180 秒的沙箱执行。"""
        with SessionLocal() as db:
            _base, child = self._make_skills(db)
        real_sandbox = runner_module.run_sandbox
        in_transaction_at_sandbox: list[bool] = []

        def fake_s2(db, **kwargs):
            # 模拟真实网关：调用结束时已在调用方会话上执行过语句（事务被打开、
            # 出口审计未提交）。取连接即开启会话事务，不依赖具体语句。
            db.connection()
            return _SCRIPT_OK, None, {"total_tokens": 100}

        def spy_sandbox(script, frame, *args, **kwargs):
            in_transaction_at_sandbox.append(db.in_transaction())
            return real_sandbox(script, frame, *args, **kwargs)

        runner, db, run_id = self.build(
            {
                "run_s1": lambda db, **kw: (_REPORT, None, {"total_tokens": 100}),
                "run_s2": fake_s2,
                "run_s4": lambda db, **kw: (_verdict("pass"), None, {"total_tokens": 50}),
                "run_sandbox": spy_sandbox,
            },
            guidance={"skill_ids": [str(child.id)]},
        )
        result = runner.run_to_completion()
        self.assertEqual(result.status, "accepted")
        self.assertGreaterEqual(len(in_transaction_at_sandbox), 2)  # S2 沙箱 + S3 全量重放
        self.assertFalse(
            in_transaction_at_sandbox[0], "进入 S2 沙箱时会话仍有未提交事务"
        )

    def test_no_skills_keeps_prompt_path_unchanged(self):
        captured: dict = {}

        def fake_s1(db, **kwargs):
            captured["skill"] = kwargs.get("skill_references")
            return _REPORT, None, {"total_tokens": 100}

        runner, db, run_id = self.build(
            {
                "run_s1": fake_s1,
                "run_s2": lambda db, **kw: (_SCRIPT_OK, None, {"total_tokens": 100}),
                "run_s4": lambda db, **kw: (_verdict("pass"), None, {"total_tokens": 50}),
            },
            guidance={"analysis": {"prompts": ["只看扭矩通道"]}},
        )
        result = runner.run_to_completion()
        self.assertEqual(result.status, "accepted")
        self.assertIsNone(captured["skill"])
        memory = db.get(AgentRun, uuid.UUID(str(run_id))).memory_json
        self.assertNotIn("injected_skills", memory)
        self.assertNotIn("injected_skills_missing", memory)
        # 引述块通道没开：memory 里也不应有任何技能残留
        self.assertNotIn("injected_skills_notes", memory)


def test_engine_expansion_appendix_generates_working_script():
    """引擎类别展开捕获附录（任务 b3e40686 实证缺列场景）：差集解析归属 +
    生成 transform 包装脚本过生产沙箱可执行——one-hot 还原+契约外缺失补 0。"""
    import pandas as pd

    from app.services.agent.recipe import _engine_expansion_appendix
    from app.services.agent.sandbox import run_sandbox

    model_cols = [
        "set_time_2026/6/10 2:01", "set_time_2026/6/8 2:01", "set_time_nan",
        "spotinf", "en_per_cur", "wld1c",
    ]
    s2_cols = ["set_time", "en_per_cur", "wld1c", "spotinf"]
    appendix = _engine_expansion_appendix(model_cols, s2_cols)
    assert appendix.strip(), "appendix should be generated for engine delta"
    assert "_ENGINE_ONEHOT" in appendix
    # set_time one-hot 族归 set_time 名下（最长前缀）；无归属列进兜底清单
    assert "'set_time'" in appendix
    assert "'__unmatched__': [" not in appendix

    base = "def transform(df):\n    return df.copy()\n"
    frame = pd.DataFrame({
        "set_time": ["2026/6/10 2:01"],
        "en_per_cur": [3.5],
        "wld1c": [220.0],
        "spotinf": [1.0],
    })
    result = run_sandbox(base + appendix, frame, timeout_seconds=120)
    assert result.ok, f"generated script failed sandbox: {result.error} {result.violations}"
    out = result.output
    assert float(out["set_time_2026/6/10 2:01"].iloc[0]) == 1.0
    assert float(out["set_time_2026/6/8 2:01"].iloc[0]) == 0.0
    assert float(out["set_time_nan"].iloc[0]) == 0.0
    # 契约列缺失兜底补 0（spotinf 本行有值 → 保留原值）
    assert float(out["spotinf"].iloc[0]) == 1.0
    assert "wld1c" in out.columns


def test_build_fixation_content_embeds_expansion_and_contract():
    """build_fixation_content 集成：附录进 feature_script + 完整契约入 content
    + 生成脚本独立可执行（无前置 S2 脚本时附录自带 transform 兜底）。"""
    import pandas as pd
    from types import SimpleNamespace

    from app.services.agent.recipe import build_fixation_content
    from app.services.agent.sandbox import run_sandbox

    run = SimpleNamespace(
        id=uuid.uuid4(), target_column="label",
        guidance_json={"task_type": "supervised"},
        result_json={},
    )
    contract = ["set_time_2026/6/10 2:01", "set_time_nan", "en_per_cur"]
    content = build_fixation_content(
        run, {},
        model_feature_columns=contract,
        s2_feature_columns=["set_time", "en_per_cur"],
    )
    assert "_ENGINE_ONEHOT" in content["feature_script"]
    assert "def transform(df):" in content["feature_script"]
    assert content["model_feature_columns"] == contract
    result = run_sandbox(
        content["feature_script"], pd.DataFrame({"set_time": [None]}),
        timeout_seconds=120,
    )
    assert result.ok, f"standalone appendix failed sandbox: {result.error}"
    assert float(result.output["set_time_nan"].iloc[0]) == 1.0
    assert float(result.output["en_per_cur"].iloc[0]) == 0.0
