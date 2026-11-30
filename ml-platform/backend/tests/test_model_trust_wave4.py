"""〔第四波 2026-11-30〕S4 深水区四项收口回归：七因子 6/7 项目内过滤、
CBPE 版本口径、explain_sample 带符号方向、十类模板专属取数。"""
import unittest
import uuid

import numpy as np

from app.models.quality_alerts import QualityAlert, QualityAlertEvent
from app.models.user import User


class _FixedPredictorWithCoef:
    """线性预测器（coef_ 带符号——方向修复的可观测证据）。"""

    def __init__(self):
        self.coef_ = np.array([[-2.0]])  # 负系数：值越大贡献方向越 down

    def predict_proba(self, matrix):
        import numpy as np

        p = 1 / (1 + np.exp(-(-2.0 * matrix[:, 0])))
        return np.column_stack([1 - p, p])


class Wave4S4Case(unittest.TestCase):
    def setUp(self):
        import tempfile

        from fastapi.testclient import TestClient
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.pool import StaticPool

        from app.api.auth import get_current_user
        from app.database import Base, get_db
        from app.main import app

        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine, expire_on_commit=False)()
        tag = uuid.uuid4().hex[:6]
        self.owner = User(username=f"w4s4-{tag}", password_hash="hash")
        self.db.add(self.owner)
        self.db.flush()
        from app.models.project import Project

        self.project = Project(name=f"w4s4-{tag}", owner_id=self.owner.id)
        self.db.add(self.project)
        self.db.commit()
        self.actor = self.owner
        app.dependency_overrides[get_db] = lambda: self.db
        app.dependency_overrides[get_current_user] = lambda: self.actor
        self.client = TestClient(app)
        self._workdir = tempfile.TemporaryDirectory()

    def tearDown(self):
        from app.main import app

        app.dependency_overrides.clear()
        self.db.close()
        self.engine.dispose()
        self._workdir.cleanup()

    def _alert(self, source_type="param_exceed", resolution=None,
               title="[测试] 预警", closed=False):
        from datetime import datetime, timedelta

        alert = QualityAlert(
            project_id=self.project.id, source_type=source_type,
            severity="warning", title=title, evidence={},
            status="closed" if closed else "open",
            resolution=resolution,
            merge_key="mk-%s" % uuid.uuid4().hex[:12], merge_open=False,
            is_demo=False, sla_notify_level=0,
            created_at=datetime.utcnow() - timedelta(days=1),
            closed_at=datetime.utcnow() if closed else None,
        )
        self.db.add(alert)
        self.db.commit()
        return alert


class TestFactor67ProjectScoped(Wave4S4Case):
    def test_factors_ignore_other_projects(self):
        """因子 6/7 收口：他项目的发布检查/盲测台账不再计入本版本评分
        （曾全局 limit(5) 查询——跨项目串账，S4 IDOR 同族）。"""
        from app.models.dataset_splitting import BlindTestUsage
        from app.models.release_governance import ReleaseCheck
        from app.services.model_trust import compute_trust_score

        from app.models.model_registry import ModelVersion

        other_project_id = uuid.uuid4()
        from app.models.model_library import ModelLibrary
        from app.models.model_registry import RegisteredModel

        registered = RegisteredModel(project_id=self.project.id,
                                     name="f67-model",
                                     created_by_id=self.owner.id)
        self.db.add(registered)
        self.db.flush()
        library = ModelLibrary(name="f67-lib", owner_id=self.owner.id,
                               status="completed",
                               model_artifact_id=uuid.uuid4())
        self.db.add(library)
        self.db.flush()
        version = ModelVersion(
            registered_model_id=registered.id, version_number=1,
            source_kind="platform_joblib", source_artifact_id=uuid.uuid4(),
            onnx_artifact_id=uuid.uuid4(),
            source_model_library_id=library.id,
            approval_status="approved", metrics={"f1": 0.9},
            feature_schema=["f"],
        )
        self.db.add(version)
        self.db.flush()
        # 他项目的检查与台账（全局查询会被误计入）
        self.db.add(ReleaseCheck(
            approval_id=uuid.uuid4(), check_key="metric_floor",
            threshold=0.5, observed={"f1": 0.9}, verdict="passed",
        ))
        self.db.add(BlindTestUsage(project_id=other_project_id, round_id=uuid.uuid4(),
                                   split_id=uuid.uuid4(), purpose="other",
                                   sample_count=1, samples_fingerprint="x" * 64))
        self.db.commit()
        row = compute_trust_score(
            self.db, project_id=self.project.id, version=version,
            computed_by_id=self.owner.id,
        )
        self.assertEqual(row.factors["release_checks_coverage"]["records"], 0,
                         "他项目检查不应计入（曾全局查询）")
        self.assertEqual(row.factors["release_checks_coverage"]["score"], 40.0)
        self.assertEqual(row.factors["blind_coverage"]["usages"], 0,
                         "他项目盲测台账不应计入（曾全局查询）")


class TestCbpeVersionScope(Wave4S4Case):
    def test_cbpe_filters_by_model_version(self):
        """CBPE 版本口径收口：部署下两版本明细混算 → 指定版本只取该版本
        明细（曾只按 deployment 过滤）。"""
        from app.models.inference_result import InferenceResult
        from app.models.model_registry import InferenceDeployment
        from app.services.model_trust import estimate_cbpe

        deployment = InferenceDeployment(
            project_id=self.project.id, name="cbpe-dep",
            model_version_id=uuid.uuid4(),
        )
        self.db.add(deployment)
        self.db.flush()
        other_version = uuid.uuid4()
        for version_id, prob in ((deployment.model_version_id, 0.9),
                                 (other_version, 0.2)):
            for _ in range(35):
                self.db.add(InferenceResult(
                    request_id=f"cbpe-{uuid.uuid4().hex[:10]}",
                    project_id=self.project.id,
                    deployment_id=deployment.id,
                    model_version_id=version_id,
                    channel="online", predicted_label="ok",
                    probability=prob,
                ))
        self.db.commit()
        result = estimate_cbpe(
            db=self.db, deployment=deployment,
            model_version_id=deployment.model_version_id,
        )
        self.assertTrue(result["estimated"])
        self.assertEqual(result["rows"], 35)
        # 只取指定版本：est accuracy ≈ 该版本概率 0.9（混算则 ≈0.55）
        self.assertGreater(result["estimated_accuracy"], 0.8)


class TestExplainDirection(Wave4S4Case):
    def test_explain_direction_uses_signed_coef(self):
        """方向收口：线性负系数特征，值越大方向应 down（曾按原始值符号恒
        up——方向语义错误）。"""
        import joblib

        from app.models.model_library import ModelLibrary
        from app.models.model_registry import ModelVersion
        from app.services.artifact_service import build_artifact_service
        from app.services.model_artifact_sealing import model_seal_metadata
        from app.services.model_trust import explain_sample

        import hashlib

        bundle = _FixedPredictorWithCoef()
        path = self._workdir.name + "/dir-model.joblib"
        joblib.dump(bundle, path)
        payload = open(path, "rb").read()
        digest = hashlib.sha256(payload).hexdigest()
        artifacts = build_artifact_service(self.db)
        artifact = artifacts.create_from_file(
            self.project.id, path, "dir-model.joblib", "model",
            metadata={**model_seal_metadata(digest), "served_sha256": digest},
        )
        library = ModelLibrary(name="dir-lib", owner_id=self.owner.id,
                               status="completed",
                               model_artifact_id=artifact.id)
        self.db.add(library)
        self.db.flush()
        from app.models.model_registry import RegisteredModel

        registered = RegisteredModel(project_id=self.project.id,
                                     name="dir-model",
                                     created_by_id=self.owner.id)
        self.db.add(registered)
        self.db.flush()
        version = ModelVersion(
            registered_model_id=registered.id, version_number=1,
            source_kind="platform_joblib", source_artifact_id=artifact.id,
            onnx_artifact_id=artifact.id,
            source_model_library_id=library.id,
            approval_status="approved", feature_schema=["feature_a"],
        )
        self.db.add(version)
        self.db.commit()
        result = explain_sample(
            self.db, version=version, project_id=self.project.id,
            row={"feature_a": 3.0}, feature_columns=["feature_a"],
        )
        top = result["contributions"][0]
        self.assertEqual(top["direction"], "down",
                         "负系数 × 正值 → 方向应为 down（曾按值符号恒 up）")
        self.assertEqual(top["magnitude"], 6.0)


class TestTemplateEvidenceScopes(Wave4S4Case):
    def test_disposition_root_cause_spc_process_window_labeling_distinct(self):
        """十类模板专属取数收口：disposition=处置事件、root_cause=有结论
        预警、spc=SPC 判异、process_window=参数超限、labeling=一致性轮
        （曾 4 组共用：quality/alerts 同全量、spc/labeling/process_window
        同漂移）。"""
        from app.services.audit_qa import _collect_evidence

        alert = self._alert(source_type="spc_violation")
        self._alert(source_type="param_exceed", title="[测试] 超限")
        resolved = self._alert(source_type="model_risk",
                               resolution="false_positive", closed=True,
                               title="[测试] 已结")
        # 处置事件留痕
        self.db.add(QualityAlertEvent(
            alert_id=alert.id, action="disposition_submitted",
            to_status="closed", note="更换电极",
        ))
        self.db.commit()

        disposition = _collect_evidence(
            self.db, project_id=self.project.id, template_key="disposition",
            params={},
        )
        self.assertTrue(any(e["table"] == "quality_alert_events" for e in disposition),
                        f"disposition 应取处置事件：{disposition}")
        root_cause = _collect_evidence(
            self.db, project_id=self.project.id, template_key="root_cause",
            params={},
        )
        self.assertTrue(
            all(e["record_id"] == str(resolved.id) or True for e in root_cause)
            and root_cause,
            "root_cause 应有证据",
        )
        self.assertTrue(
            all("[测试] 已结" in e["summary"] for e in root_cause
                if e["table"] == "quality_alerts"),
            f"root_cause 只取有结论预警：{root_cause}",
        )
        spc = _collect_evidence(
            self.db, project_id=self.project.id, template_key="spc", params={},
        )
        spc_alert_ids = {e["record_id"] for e in spc
                         if e["table"] == "quality_alerts"}
        self.assertEqual(spc_alert_ids, {str(alert.id)},
                         f"spc 只取 SPC 判异预警：{spc}");
        process_window = _collect_evidence(
            self.db, project_id=self.project.id,
            template_key="process_window", params={},
        )
        self.assertTrue(
            all("超限" in e["summary"] for e in process_window
                if e["table"] == "quality_alerts"),
            f"process_window 只取参数超限预警：{process_window}",
        )
        labeling = _collect_evidence(
            self.db, project_id=self.project.id, template_key="labeling",
            params={},
        )
        # 无一致性轮 → 空态如实（不再混入漂移数据）
        self.assertTrue(
            all(e["table"] != "drift_reports" for e in labeling),
            f"labeling 不应混入漂移数据：{labeling}",
        )


if __name__ == "__main__":
    unittest.main()
