"""〔第四波 2026-11-30〕S3 深水区三项收口回归：整簇提交纯度门 API、
伪标签每类配额真实计数、开发验证比较端点。"""
import unittest
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.auth import get_current_user
from app.database import Base, get_db
from app.main import app
from app.models.label_quality import PseudoLabelBatch
from app.models.labeling import AnnotationStrategyDecision
from app.models.project import Project
from app.models.user import User


class Wave4S3Case(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine, expire_on_commit=False)()
        tag = uuid.uuid4().hex[:6]
        self.owner = User(username=f"w4s3-{tag}", password_hash="hash")
        self.db.add(self.owner)
        self.db.flush()
        self.project = Project(name=f"w4s3-{tag}", owner_id=self.owner.id)
        self.db.add(self.project)
        self.db.commit()
        self.actor = self.owner
        app.dependency_overrides[get_db] = lambda: self.db
        app.dependency_overrides[get_current_user] = lambda: self.actor
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.db.close()
        self.engine.dispose()

    # ---- ⑤ 整簇提交纯度门 API ----

    def _seed_cluster(self, same_ratio):
        """播一个簇：12 行标注（主标签占比 same_ratio）。纯度门 = 纯度 ≥0.8
        且规模 ≥10。"""
        artifact_id = uuid.uuid4()
        for i in range(12):
            label = "ok" if i < max(1, round(12 * same_ratio)) else "ng"
            self.db.add(AnnotationStrategyDecision(
                strategy_artifact_id=artifact_id, sample_id=f"s-{i}", row_index=i,
                status="pending_configuration",
                values={"quality": label}, provenance={}, model_output={},
                cluster_id="c-1", matched_rule_ids=[],
                decision_hash=f"sha256:{i}",
            ))
        self.db.commit()
        return artifact_id

    def test_cluster_submission_passes_when_pure(self):
        artifact_id = self._seed_cluster(same_ratio=0.92)
        response = self.client.post(
            f"/api/projects/{self.project.id}/cluster-submission-check",
            json={"strategy_artifact_id": str(artifact_id), "cluster_id": "c-1"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertGreaterEqual(body["purity"], 0.8)
        self.assertEqual(body["size"], 12)

    def test_cluster_submission_rejected_when_below_gate(self):
        artifact_id = self._seed_cluster(same_ratio=0.4)
        response = self.client.post(
            f"/api/projects/{self.project.id}/cluster-submission-check",
            json={"strategy_artifact_id": str(artifact_id), "cluster_id": "c-1"},
        )
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(response.json()["detail"]["code"], "CLUSTER_PURITY_BELOW_GATE")

    # ---- ⑦ 开发验证比较端点 ----

    def _seed_pseudo_batch(self):
        batch = PseudoLabelBatch(
            project_id=self.project.id, threshold=0.9,
            selected=[], per_class_quota={}, credential_fingerprint="f" * 64,
        )
        self.db.add(batch)
        self.db.commit()
        return batch

    def test_compare_endpoint_scores_and_picks_winner(self):
        batch = self._seed_pseudo_batch()
        response = self.client.post(
            f"/api/projects/{self.project.id}/pseudo-labels/batches/{batch.id}/compare",
            json={"baseline_metrics": {"f1": 0.7}, "weighted_metrics": {"f1": 0.85}},
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["winner"], 1, "加权臂 f1 更高应胜出")
        self.assertEqual(body["dev_comparison"]["verdict"], "weighted_wins")

    def test_compare_endpoint_not_selected_when_losing(self):
        batch = self._seed_pseudo_batch()
        response = self.client.post(
            f"/api/projects/{self.project.id}/pseudo-labels/batches/{batch.id}/compare",
            json={"baseline_metrics": {"f1": 0.9}, "weighted_metrics": {"f1": 0.6}},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["winner"], 0, "未胜出不选用")

    def test_compare_endpoint_unknown_batch_404(self):
        response = self.client.post(
            f"/api/projects/{self.project.id}/pseudo-labels/batches/{uuid.uuid4()}/compare",
            json={"baseline_metrics": {"f1": 0.7}, "weighted_metrics": {"f1": 0.8}},
        )
        self.assertEqual(response.status_code, 404, response.text)

    # ---- ⑥ 伪标签每类配额（真实计数） ----

    def test_pseudo_quota_uses_real_labeled_counts(self):
        """labeled_counts 入参生效：ok 类已标 5 → 配额 5×1.0=5，ok 候选全收；
        ng 类已标 0 → 配额 1（保底）。曾端点硬编码 {} → 每类恒 1。"""
        candidates = [
            {"sample_key": f"ok-{i}", "label": "ok", "confidence": 0.95}
            for i in range(5)
        ] + [
            {"sample_key": f"ng-{i}", "label": "ng", "confidence": 0.93}
            for i in range(5)
        ]
        response = self.client.post(
            f"/api/projects/{self.project.id}/pseudo-labels/batches",
            json={
                "candidates": candidates,
                "threshold": 0.9,
                "quota_multiplier": 1.0,
                "labeled_counts": {"ok": 5, "ng": 0},
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        selected = response.json()["selected_count"]
        self.assertEqual(selected, 6, f"ok 类配额 5 全收 + ng 类保底 1：实际 {selected}")


if __name__ == "__main__":
    unittest.main()
