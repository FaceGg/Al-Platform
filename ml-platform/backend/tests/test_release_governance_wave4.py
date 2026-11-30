"""〔第四波 2026-11-30〕S2b 深水区四项收口回归：Wilson 默认启用、预授权
指纹推导、回执 expected_digest 服务端推导、影子窗人工接管。"""
import unittest

from tests.test_release_governance import GovernanceCase


class TestWave4DeepWater(unittest.TestCase):
    def _case(self):
        case = GovernanceCase()
        case.setUp()
        self.addCleanup(case.engine.dispose)
        return case

    def test_wilson_check_present_by_default(self):
        """E02 真实链路收口：不再需要显式 wilson_enabled=True——有监督版本
        metrics 带混淆对时，默认评估即含 wilson_lower_bound 检查。"""
        from app.services.release_governance import evaluate_release_gates
        from tests.test_release_governance import _version

        case = self._case()
        with case.session_factory() as db:
            version = _version(db, case.project, case.owner.id, metrics={
                "f1": 0.9, "recall_minority_true_positive": 29,
                "recall_minority_total": 30,
            })
            approval = case._approval(db)
            checks = evaluate_release_gates(
                db, deployment=case.deployment, version=version, approval=approval,
            )
            keys = [c.check_key for c in checks]
            self.assertIn("wilson_lower_bound", keys,
                          "默认评估应含 Wilson 检查（曾恒缺席）")
            wilson = next(c for c in checks if c.check_key == "wilson_lower_bound")
            # 29/30 → Wilson 下界 0.833 ≥ target 0.5 → passed
            self.assertEqual(wilson.verdict, "passed")

    def test_gates_fingerprint_deterministic(self):
        """指纹推导：同部署两次一致、长度达标（纯读不耗盲测记账）。"""
        from app.services.release_governance import gates_fingerprint_for

        case = self._case()
        from app.models.model_registry import InferenceDeployment

        case2_engine = None
        try:
            fp1 = gates_fingerprint_for(db=None, deployment=case.deployment)
            fp2 = gates_fingerprint_for(db=None, deployment=case.deployment)
            self.assertEqual(fp1, fp2)
            self.assertGreaterEqual(len(fp1), 8)
        finally:
            del case2_engine, InferenceDeployment

    def test_receipt_expected_digest_derived_from_candidate(self):
        """回执校验收口：expected_digest 缺省时从候选密封包 served_sha256
        推导——错误摘要 → digest_mismatch（曾 None 即不校验，名存实亡）。"""
        from app.models.model_registry import (
            DeploymentRevision,
            DeploymentRollout,
            DeploymentTarget,
        )
        from tests.test_release_governance import _version
        from app.services.release_governance import record_rollout_receipt

        case = self._case()
        with case.session_factory() as db:
            version = _version(db, case.project, case.owner.id,
                               metrics={"f1": 0.9}, feature_schema=["feature_a"],
                               sealed_labels=["a", "b"])
            revision = DeploymentRevision(
                deployment_id=case.deployment.id, revision_number=99,
                strategy="canary", status="candidate",
                created_by_id=case.owner.id,
            )
            db.add(revision)
            db.flush()
            db.add(DeploymentTarget(
                revision_id=revision.id, model_version_id=version.id,
                weight_bps=10000, role="candidate",
            ))
            rollout = DeploymentRollout(
                deployment_id=case.deployment.id, to_revision_id=revision.id,
                state="progressing",
            )
            db.add(rollout)
            db.commit()
            receipt = record_rollout_receipt(
                db, project_id=case.project.id, rollout_id=rollout.id,
                effective_alias="rev:cand", scored_count=100,
                artifact_digest="wrongwrongwrongwrong",
                reported_by_id=case.owner.id,
            )
            self.assertEqual(receipt.status, "digest_mismatch",
                             "服务端推导 expected_digest 后错摘要应判 mismatch")

    def test_shadow_gate_override_passes_with_audit(self):
        """影子窗人工接管收口：override_shadow_gate=true（quality.manage 发起
        + 批准四眼已过）→ 放行并落 shadow_gate.override 审计（曾硬拦无入口）。"""
        from types import SimpleNamespace
        from unittest.mock import patch

        from app.models.access import AuditEvent
        from app.services.approval_executors import ModelReleaseExecutor

        case = self._case()
        with case.session_factory() as db:
            approval = SimpleNamespace(
                payload={
                    "deployment_id": str(case.deployment.id),
                    "model_version_id": str(case.challenger.id),
                    "strategy": "canary",
                    "override_shadow_gate": True,
                },
                created_by_id=case.owner.id,
            )
            with patch(
                "app.services.release_governance.shadow_window_gate",
                return_value={"passed": False, "reason": "no_shadow_report"},
            ), patch(
                "app.services.inference_rollout.InferenceRolloutService.create_candidate",
                side_effect=lambda db, deployment_id, actor_id, targets, strategy:
                    SimpleNamespace(id="rollout-x"),
            ):
                result = ModelReleaseExecutor().perform(
                    db, approval=approval, actor_id=case.owner.id,
                )
            self.assertEqual(result["rollout_id"], "rollout-x")
            audits = (
                db.query(AuditEvent)
                .filter(AuditEvent.action == "shadow_gate.override")
                .all()
            )
            self.assertTrue(audits, "接管必须落 shadow_gate.override 审计")


if __name__ == "__main__":
    unittest.main()
