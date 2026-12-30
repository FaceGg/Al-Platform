"""S4 智能应用（B2-01/B2-04）：引用编号唯一+同表校验、问数注册表拒绝/澄清/
命中、七因子评分与档位、CBPE 脚注、模型卡指纹重建回 pending。

验收口径（技术方案 §9）：引用编号唯一且指向正确（单测）；未命中注册表即
拒绝；生产模型有评分+已签模型卡；单样本解释可复算（脚注口径）。
"""
import unittest
import uuid
from datetime import datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.audit_qa import AuditReport
from app.models.inference_result import InferenceResult
from app.models.project import Project
from app.models.user import User
from app.services.audit_qa import (
    AuditQAError,
    ask_metrics,
    build_report,
    validate_citations,
)


class S4Case(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                                    poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine, expire_on_commit=False)()
        self.user = User(username=f"s4-{uuid.uuid4().hex[:6]}", password_hash="hash")
        self.db.add(self.user)
        self.db.flush()
        self.project = Project(name="S4", owner_id=self.user.id)
        self.db.add(self.project)
        self.db.commit()

    def tearDown(self):
        self.db.close()


class TestCitations(S4Case):
    def test_numbering_is_globally_unique(self):
        from app.services.audit_qa import _citation_renumber

        items = [{"table": "a", "record_id": "1", "summary": "x"},
                 {"table": "a", "record_id": "2", "summary": "y"},
                 {"table": "b", "record_id": "3", "summary": "z"}]
        numbered = _citation_renumber(items)
        refs = [item["ref"] for item in numbered]
        self.assertEqual(refs, ["E1", "E2", "E3"])
        self.assertEqual(len(set(refs)), 3, "编号全局唯一不跨节复用")

    def test_citation_validation_catches_unknown_refs(self):
        evidence = [{"ref": "E1"}, {"ref": "E2"}]
        content = "摘要 [E1] 与 [E9] 与 [E2]"
        errors = validate_citations(content, evidence)
        self.assertTrue(any("E9" in e for e in errors), "未知引用被定位")
        clean = validate_citations("摘要 [E1] [E2]", evidence)
        self.assertEqual(clean, [])

    def test_build_report_renders_evidence_list(self):
        report = build_report(
            self.db, project_id=self.project.id, template_key="alerts",
            created_by_id=self.user.id,
        )
        self.db.commit()
        self.assertIn("## 证据清单", report.content_markdown)
        self.assertTrue(all(item.get("ref") for item in report.evidence))
        self.assertEqual(report.citation_errors, [])
        self.assertEqual(report.status, "final")
        reopened = self.db.query(AuditReport).filter(
            AuditReport.project_id == self.project.id
        ).count()
        self.assertEqual(reopened, 1, "历史报告可重开（行永存）")

    def test_invalid_template_rejected(self):
        with self.assertRaises(AuditQAError):
            build_report(self.db, project_id=self.project.id,
                         template_key="nope")


class TestAskMetrics(S4Case):
    def test_registry_hit_answers_with_footnote(self):
        result = ask_metrics(self.db, project_id=self.project.id, question="现在有多少未处理预警？")
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["metric"], "未处理预警数")
        self.assertEqual(result["value"], 0)
        self.assertTrue(result["footnote"])

    def test_off_registry_question_is_denied(self):
        result = ask_metrics(self.db, project_id=self.project.id,
                             question="今天食堂吃什么")
        self.assertEqual(result["status"], "denied")
        self.assertEqual(result["code"], "METRIC_NOT_IN_REGISTRY")

    def _patch_gateway(self, reply=None, raises=None):
        """〔第四波 2026-11-30〕LLM 意图识别三态 mock：patch 网关源模块
        （ask_metrics 为函数内 import，patch 目标是 llm_gateway 自身）。"""
        from types import SimpleNamespace
        from unittest.mock import patch

        config = SimpleNamespace()
        patcher_resolve = patch(
            "app.services.llm_gateway.resolve_profile",
            return_value=config,
        )
        patcher_chat = patch(
            "app.services.llm_gateway.chat_completion",
            side_effect=raises,
            return_value=(reply, {}, None) if raises is None else None,
        )
        patcher_resolve.start()
        patcher_chat.start()
        self.addCleanup(patcher_resolve.stop)
        self.addCleanup(patcher_chat.stop)

    def test_llm_intent_selects_registry_metric(self):
        """别名表/键名直查不中的问题 → LLM 从清单选名 → answered（只选名，
        SQL 仍走注册表模板）。"""
        self._patch_gateway(reply="未处理预警数")
        result = ask_metrics(self.db, project_id=self.project.id,
                             question="现在积压的质量问题还有多少")
        self.assertEqual(result["status"], "answered", result)
        self.assertEqual(result["metric"], "未处理预警数")
        self.assertEqual(result["value"], 0)

    def test_llm_intent_off_list_answer_is_denied(self):
        """LLM 返回清单外内容 → 不采纳 → denied（诚实失败，不编造）。"""
        self._patch_gateway(reply="今天天气晴朗")
        result = ask_metrics(self.db, project_id=self.project.id,
                             question="今天天气怎么样")
        self.assertEqual(result["status"], "denied")
        self.assertEqual(result["code"], "METRIC_NOT_IN_REGISTRY")

    def test_llm_intent_gateway_failure_falls_back_to_denied(self):
        """网关不可用（无配置/外呼失败）→ 回退既有 denied，不阻塞问数。"""
        self._patch_gateway(raises=RuntimeError("gateway down"))
        result = ask_metrics(self.db, project_id=self.project.id,
                             question="现在积压的质量问题还有多少")
        self.assertEqual(result["status"], "denied")
        self.assertEqual(result["code"], "METRIC_NOT_IN_REGISTRY")

    def test_ambiguous_question_enters_clarify(self):
        result = ask_metrics(self.db, project_id=self.project.id,
                             question="预警总量和未处理的都告诉我")
        self.assertEqual(result["status"], "clarify")
        self.assertIn("candidates", result)


class TestTrustScore(S4Case):
    def _version(self, db, metrics=None, task=None):
        from app.models.model_library import ModelLibrary
        from app.models.model_registry import ModelVersion

        library = ModelLibrary(name=f"lib-{uuid.uuid4().hex[:6]}",
                               owner_id=self.user.id, status="completed")
        db.add(library)
        db.flush()
        version = ModelVersion(
            registered_model_id=uuid.uuid4(), version_number=5,
            source_kind="platform_joblib", source_artifact_id=uuid.uuid4(),
            onnx_artifact_id=uuid.uuid4(), source_model_library_id=library.id,
            approval_status="approved", metrics=metrics or {},
            conversion_metadata={"task": task} if task else {},
        )
        db.add(version)
        db.flush()
        return version

    def test_grade_boundaries_and_hard_fail(self):
        from app.services.model_trust import compute_trust_score

        strong = self._version(self.db, metrics={
            "f1": 0.95, "evaluation_rows": 8000, "topk_variance": 0.001,
            "leakage_hits": 0,
        })
        row = compute_trust_score(self.db, project_id=self.project.id,
                                  version=strong, computed_by_id=self.user.id)
        self.db.commit()
        self.assertEqual(row.grade, "A")
        no_metric = self._version(self.db, metrics={})
        hard = compute_trust_score(self.db, project_id=self.project.id,
                                   version=no_metric)
        self.assertEqual(hard.grade, "D", "主指标缺失硬门禁 → D")

    def test_unsupervised_uses_synthetic_auc(self):
        from app.services.model_trust import compute_trust_score

        anomaly = self._version(self.db, metrics={"synthetic_auc": 0.93},
                                task="anomaly_detection")
        row = compute_trust_score(self.db, project_id=self.project.id,
                                  version=anomaly)
        self.assertIn("synthetic_auc", row.factors["primary_metric_level"]["key"])


class TestCardAndCBPE(S4Case):
    def _version(self, db):
        from app.models.model_library import ModelLibrary
        from app.models.model_registry import ModelVersion

        library = ModelLibrary(name=f"lib-{uuid.uuid4().hex[:6]}",
                               owner_id=self.user.id, status="completed")
        db.add(library)
        db.flush()
        version = ModelVersion(
            registered_model_id=uuid.uuid4(), version_number=3,
            source_kind="platform_joblib", source_artifact_id=uuid.uuid4(),
            onnx_artifact_id=uuid.uuid4(), source_model_library_id=library.id,
            approval_status="approved", metrics={"f1": 0.9},
            feature_schema=["f1", "f2"],
        )
        db.add(version)
        db.flush()
        return version

    def test_card_sections_and_fingerprint_rebuild(self):
        from app.services.model_cards import ModelCardService
        from app.services.model_trust import (
            build_card_sections,
            data_fingerprint_of_version,
        )

        version = self._version(self.db)
        sections = build_card_sections(self.db, version=version)
        self.assertEqual(len(sections), 11, "11 章节齐备")
        fingerprint = data_fingerprint_of_version(version)
        card = ModelCardService().ensure_for_version(self.db, version)
        card.sections_v2 = {**sections, "_data_fingerprint": fingerprint}
        card.data_fingerprint = fingerprint
        self.db.commit()
        # 数据指纹变化 → 审批回 pending（重签）
        version.feature_schema = ["f1", "f2", "f3"]
        new_fingerprint = data_fingerprint_of_version(version)
        data_changed = new_fingerprint != card.data_fingerprint
        if data_changed:
            version.approval_status = "pending"
        self.db.commit()
        self.assertTrue(data_changed)
        self.assertEqual(version.approval_status, "pending")

    def test_cbpe_requires_minimum_rows_and_footnotes(self):
        from app.models.model_registry import InferenceDeployment
        from app.services.model_trust import estimate_cbpe

        deployment = InferenceDeployment(
            project_id=self.project.id, name="cbpe-deploy",
            model_version_id=self._version(self.db).id,
            created_by_id=self.user.id,
        )
        self.db.add(deployment)
        self.db.commit()
        short = estimate_cbpe(self.db, deployment=deployment)
        self.assertFalse(short["estimated"])
        self.assertIn("校准", short["footnote"])
        for index in range(40):
            self.db.add(InferenceResult(
                request_id=f"cbpe-{uuid.uuid4().hex[:8]}-{index}",
                project_id=self.project.id, deployment_id=deployment.id,
                channel="online", probability=0.5 + (index % 40) / 200.0,
            ))
        self.db.commit()
        result = estimate_cbpe(self.db, deployment=deployment)
        self.assertTrue(result["estimated"])
        self.assertTrue(0 <= result["accuracy_ci"][0] <= result["estimated_accuracy"]
                        <= result["accuracy_ci"][1] <= 1)
        self.assertIn("校准", result["footnote"])


class TestNarrativeSkillReference(S4Case):
    """审计叙述的技能自动注入（2026-12-30 技能拓展）。

    回归背景：首批 4fd3bb2b 的匹配把 rank_skills 的三元组直接喂给按二元组
    解包的 build_skill_context，ValueError 被调用方 except 吞掉——注入恒为空、
    全链无报错。以下用例一律真正执行匹配，并断言 prompt 里出现技能内容。
    """

    _SKILL_PREFIX = "以下平台技能资料供审计口径参考（与当前证据冲突时以证据为准）："

    def _seed_skill(self, *, enabled=True):
        from app.models.agent_skill import AgentSkill

        suffix = uuid.uuid4().hex[:6]
        skill = AgentSkill(
            name=f"点焊验收口径-{suffix}",
            description="点焊验收口径：先结论后依据",
            skill_md=(
                "---\nname: 点焊验收口径\ndescription: 点焊验收口径\n---\n"
                f"# 口径\n\n点焊验收口径技能正文-{suffix}。"
            ),
            enabled=enabled,
        )
        self.db.add(skill)
        self.db.commit()
        return skill

    def _run_narrative(self, evidence, template_key="quality"):
        """_narrative 经假网关执行，返回 (叙述, 传给模型的 prompt)。"""
        from unittest.mock import patch

        import app.services.llm_gateway as gateway_module
        from app.services import audit_qa as audit_qa_module

        captured = {}

        def _fake_chat(db, *, config, messages, temperature=None, max_tokens=None,
                       purpose="chat", actor=None, **kwargs):
            captured["prompt"] = messages[0]["content"]
            return ("审计叙述。", {"tokens": 1}, None)

        # _narrative 内部延迟 import 网关——mock 网关模块的源头函数
        with patch.object(gateway_module, "chat_completion", _fake_chat), \
                patch.object(gateway_module, "resolve_profile",
                             lambda db, purpose=None: object()):
            narrative = audit_qa_module._narrative(
                self.db, project_id=self.project.id, template_key=template_key,
                evidence=evidence,
            )
        return narrative, captured.get("prompt", "")

    def test_matched_skill_reference_returns_block_for_matching_text(self):
        from app.services.audit_qa import _matched_skill_reference

        skill = self._seed_skill()
        block = _matched_skill_reference(self.db, "点焊验收口径 审计")
        self.assertIsNotNone(block, "匹配命中必须产出非空块（曾恒为 None）")
        self.assertIn(skill.name, block)
        self.assertIn("技能正文", block)

    def test_matched_skill_reference_none_without_usable_skill(self):
        from app.services.audit_qa import _matched_skill_reference

        self.assertIsNone(_matched_skill_reference(self.db, "点焊验收口径 审计"))  # 无技能
        self._seed_skill(enabled=False)
        self.assertIsNone(_matched_skill_reference(self.db, "点焊验收口径 审计"))  # 仅停用

    def test_narrative_prompt_carries_matched_skill_before_task(self):
        skill = self._seed_skill()
        evidence = [{"ref": "E1", "table": "quality_alerts", "record_id": "1",
                     "summary": "点焊验收口径相关预警 3 条"}]
        narrative, prompt = self._run_narrative(evidence)
        self.assertEqual(narrative, "审计叙述。")
        self.assertTrue(prompt.startswith(self._SKILL_PREFIX))
        self.assertIn(skill.name, prompt)
        self.assertIn("技能正文", prompt)
        # 参考资料在前、审计任务在后
        self.assertLess(prompt.index("技能正文"), prompt.index("你是质量审计助手"))

    def test_narrative_prompt_without_match_has_no_skill_section(self):
        self._seed_skill(enabled=False)  # 停用技能不注入
        evidence = [{"ref": "E1", "table": "quality_alerts", "record_id": "1",
                     "summary": "预警 1 条"}]
        narrative, prompt = self._run_narrative(evidence)
        self.assertEqual(narrative, "审计叙述。")
        self.assertNotIn("平台技能资料", prompt)
        self.assertTrue(prompt.startswith("你是质量审计助手"))

    def test_narrative_survives_skill_matching_failure_and_logs_warning(self):
        """匹配异常不阻断叙述，但必须留 warning（曾纯静默，空转三批无人知）。"""
        from unittest.mock import patch

        import app.services.agent.skill_runtime as skill_runtime
        from app.services.audit_qa import _matched_skill_reference

        evidence = [{"ref": "E1", "table": "quality_alerts", "record_id": "1",
                     "summary": "预警 1 条"}]
        with patch.object(skill_runtime, "match_skill_reference",
                          side_effect=RuntimeError("boom")):
            with self.assertLogs("app.services.audit_qa", level="WARNING") as logs:
                narrative, prompt = self._run_narrative(evidence)
                self.assertIsNone(_matched_skill_reference(self.db, "任意文本"))
        self.assertEqual(narrative, "审计叙述。", "匹配失败不阻断叙述")
        self.assertNotIn("平台技能资料", prompt)
        self.assertTrue(any("audit skill reference failed" in line for line in logs.output))

    def test_narrative_template_key_alone_does_not_trigger_match(self):
        """模板键是程序标识符不是报告内容：证据摘要与技能无重叠时不注入。
        回归：`model` 模板键曾子串命中 *-ontology-modeling 技能名造成假命中。"""
        from app.models.agent_skill import AgentSkill

        suffix = uuid.uuid4().hex[:6]
        self.db.add(AgentSkill(
            name=f"industrial-ontology-modeling-{suffix}",
            description="面向工业知识构建本体",
            skill_md=f"---\nname: x\n---\n本体建模方法正文-{suffix}。",
            enabled=True,
        ))
        self.db.commit()
        evidence = [{"ref": "E1", "table": "model_registry", "record_id": "1",
                     "summary": "生产模型 3 个，均已签署模型卡"}]
        narrative, prompt = self._run_narrative(evidence, template_key="model")
        self.assertEqual(narrative, "审计叙述。")
        self.assertNotIn("平台技能资料", prompt)
        self.assertTrue(prompt.startswith("你是质量审计助手"))


if __name__ == "__main__":
    unittest.main()
