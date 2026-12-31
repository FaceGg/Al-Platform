"""Agent contract schema tests (AutoML Agent plan, Task A1.5)."""

import os
import unittest
from unittest import mock
from uuid import uuid4

os.environ.setdefault("LLM_MASTER_KEY", __import__(
    "cryptography.fernet", fromlist=["Fernet"]
).Fernet.generate_key().decode("ascii"))

from app.database import SessionLocal  # noqa: E402
from app.services.agent.contracts import (  # noqa: E402
    ESCALATION_DETAIL_LIMIT,
    AgentContractError,
    AnalysisReport,
    FeatureScript,
    ReviewVerdict,
    UserGuidance,
    parse_llm_json,
    validate_contract,
)
from app.services.agent.llm_client import (  # noqa: E402
    S4_SKILL_PROMPT_SUFFIX,
    S4_SYSTEM_PROMPT,
    S4_SYSTEM_PROMPT_ANOMALY,
    build_s1_messages,
    build_s2_messages,
    build_s4_messages,
    run_s1,
    run_s4,
)
from app.services.llm_gateway import GatewayLLMConfig  # noqa: E402

_VALID_ANALYSIS = {
    "domain_hypothesis": "tightening",
    "domain_reasoning": "列语义集中在扭矩/裕度 → 拧紧装配",
    "focus_channels": [
        {"name": "torque_deviation", "columns": ["ACTUAL_TORQUE"], "why": "偏差主因"}
    ],
    "expected_important_features": [
        {"name_hint": "torque_lower_margin", "reason": "贴下限即欠拧", "priority": "high"}
    ],
    "data_quality_actions": [
        {"column": "ACTUAL_TORQUE_TWO", "issue": "单轴行整列缺失", "action": "impute+flag"}
    ],
    "leakage_suspects": [{"column": "DECIDE_ONE", "why": "与目标同源"}],
    "class_balance_concern": "20% 不合格",
    "feature_engineering_brief": "派生偏差/裕度",
}


class TestContracts(unittest.TestCase):
    def test_analysis_report_accepts_valid(self):
        report = validate_contract(AnalysisReport, _VALID_ANALYSIS)
        self.assertEqual(report.domain_hypothesis, "tightening")

    def test_analysis_report_rejects_missing_domain(self):
        broken = {**_VALID_ANALYSIS, "domain_hypothesis": ""}
        with self.assertRaises(AgentContractError) as caught:
            validate_contract(AnalysisReport, broken)
        self.assertIn("domain_hypothesis", " ".join(caught.exception.details))

    def test_analysis_report_rejects_empty_channel_columns(self):
        broken = {
            **_VALID_ANALYSIS,
            "focus_channels": [{"name": "x", "columns": [], "why": "y"}],
        }
        with self.assertRaises(AgentContractError):
            validate_contract(AnalysisReport, broken)

    def test_analysis_report_rejects_bad_priority(self):
        broken = {
            **_VALID_ANALYSIS,
            "expected_important_features": [
                {"name_hint": "f", "reason": "r", "priority": "urgent"}
            ],
        }
        with self.assertRaises(AgentContractError):
            validate_contract(AnalysisReport, broken)

    def test_feature_script_roundtrip(self):
        script = validate_contract(
            FeatureScript,
            {
                "script": "def transform(df):\n    return df",
                "description": "派生裕度特征",
                "generated_columns": ["TIGHTEN_LOWER_MARGIN"],
                "data_shape": "tabular",
            },
        )
        self.assertEqual(script.data_shape, "tabular")
        with self.assertRaises(AgentContractError):
            validate_contract(FeatureScript, {"script": "", "description": "x"})

    def test_review_verdict_enum(self):
        verdict = validate_contract(
            ReviewVerdict,
            {
                "verdict": "pass",
                "business_readiness": "可上线",
                "next_iteration_hints": ["补充分组特征"],
            },
        )
        self.assertEqual(verdict.verdict, "pass")
        with self.assertRaises(AgentContractError):
            validate_contract(ReviewVerdict, {"verdict": "maybe", "business_readiness": "x"})

    def test_review_alignment_coerces_numeric_observed(self):
        """LLM 常把 observed 写成裸数字（真机 7c9415b1 alignment[8..11] 违约）；
        数字/布尔语义无损转字符串收单，结构违约（null/列表/空串）仍拒收。"""
        verdict = validate_contract(
            ReviewVerdict,
            {
                "verdict": "pass",
                "alignment": [
                    {"expected": "RON1 重要性高", "observed": 0.99, "aligned": True},
                    {"expected": "WLD 差值特征", "observed": 2, "aligned": True},
                ],
                "business_readiness": "可上线",
            },
        )
        self.assertEqual(verdict.alignment[0].observed, "0.99")
        self.assertEqual(verdict.alignment[1].observed, "2")
        for bad in (None, ["0.99"], ""):
            with self.assertRaises(AgentContractError):
                validate_contract(
                    ReviewVerdict,
                    {
                        "verdict": "pass",
                        "alignment": [
                            {"expected": "x", "observed": bad, "aligned": True}
                        ],
                        "business_readiness": "可上线",
                    },
                )

    def test_review_verdict_coerces_object_surprises_and_readiness(self):
        """surprises/hints 常被 LLM 写成对象列表、business_readiness 写成
        对象（真机 c79ad389/5e595f92 两轮 S4 契约失败实锤）：提取文本收单，
        只放宽载体形态；verdict 枚举红线不受影响。"""
        verdict = validate_contract(
            ReviewVerdict,
            {
                "verdict": "escalate",
                "surprises": [
                    {"finding": "重要性第一名是日期特征", "severity": "high"},
                    42,
                    "已是字符串的发现",
                ],
                "business_readiness": {"ready": False, "reason": "需人工确认"},
                "next_iteration_hints": [{"hint": "剔除日期列"}],
            },
        )
        self.assertEqual(verdict.verdict, "escalate")
        self.assertTrue(all(isinstance(x, str) for x in verdict.surprises))
        self.assertIn("重要性第一名是日期特征", verdict.surprises[0])
        self.assertIn("42", verdict.surprises[1])
        self.assertIn("需人工确认", verdict.business_readiness)
        self.assertEqual(verdict.next_iteration_hints, ["剔除日期列"])

    def test_review_verdict_still_rejects_broken_readiness(self):
        """business_readiness 为 None（字段缺失）仍拒收；空容器收为 JSON
        文本留档（载体放宽≠内容放行——verdict 枚举红线不受影响）。"""
        with self.assertRaises(AgentContractError):
            validate_contract(
                ReviewVerdict,
                {"verdict": "pass", "business_readiness": None},
            )
        ok = validate_contract(
            ReviewVerdict,
            {"verdict": "pass", "business_readiness": {}},
        )
        self.assertEqual(ok.business_readiness, "{}")

    def test_parse_llm_json_tolerates_fences_and_prose(self):
        fenced = "好的，以下是分析：\n```json\n" + __import__("json").dumps(_VALID_ANALYSIS) + "\n```"
        self.assertEqual(parse_llm_json(fenced)["domain_hypothesis"], "tightening")
        plain = __import__("json").dumps(_VALID_ANALYSIS, ensure_ascii=False)
        self.assertEqual(parse_llm_json(plain)["domain_hypothesis"], "tightening")
        with self.assertRaises(AgentContractError):
            parse_llm_json("这不是 JSON")
        with self.assertRaises(AgentContractError):
            parse_llm_json("")

    def test_parse_llm_json_drops_premature_closing_brace(self):
        """a297e663 回归：顶层对象在第二个字段后多打了一个 "}"，其后仍以
        逗号接后续键（解析器报 Extra data）——摘掉该括号后原样可解析。"""
        raw = (
            '{"domain_hypothesis":"welding","domain_reasoning":"电阻点焊工位过程数据。"},'
            '"focus_channels":[{"name":"焊接电流波形","columns":["cvei"],"why":"互信息最高"}],'
            '"leakage_suspects":[{"column":"spattercode","why":"判定后记录"}]}'
        )
        with self.assertRaises(__import__("json").JSONDecodeError) as caught:
            __import__("json").loads(raw)
        self.assertTrue(caught.exception.msg.startswith("Extra data"))
        parsed = parse_llm_json(raw)
        self.assertEqual(parsed["domain_hypothesis"], "welding")
        self.assertEqual(parsed["focus_channels"][0]["columns"], ["cvei"])
        self.assertEqual(parsed["leakage_suspects"][0]["column"], "spattercode")

    def test_parse_llm_json_premature_close_repair_is_narrow(self):
        """只认「逗号接后续键」这一种签名：并列的两个对象、逗号后接标点/散文
        一律不碰，且仍抛原始错误（诊断信息不失真）。"""
        with self.assertRaises(AgentContractError) as caught:
            parse_llm_json('{"a": 1},{"b": 2}')
        self.assertTrue(any("Extra data" in detail for detail in caught.exception.details))
        with self.assertRaises(AgentContractError):
            # 分隔符是分号而非逗号 → 不属于「提前闭合」签名
            parse_llm_json('{"a": 1}; {"b": 2}')
        # 数组被提前闭合 → 修得了语法但顶层不是对象，仍按原口径拒绝
        with self.assertRaises(AgentContractError):
            parse_llm_json('[{"a": 1}], {"b": 2}]')


class TestRunS1(unittest.TestCase):
    def _config(self):
        return GatewayLLMConfig(
            api_url="https://api.example.com/v1",
            api_key="sk-" + uuid4().hex,
            model_id="glm-4.6",
            temperature=None,
            timeout_seconds=30,
            profile_id=str(uuid4()),
            profile_name="s1-test",
        )

    def test_build_s1_messages_isolates_data_in_quote_blocks(self):
        messages = build_s1_messages(
            {"row_count": 10},
            prior_memory={"round": 1},
            kb_references=[{"doc": "GB_T"}],
        )
        body = messages[1]["content"]
        self.assertIn("【数据画像开始】", body)
        self.assertIn("【数据画像结束】", body)
        self.assertIn("【上一轮迭代记忆开始】", body)
        self.assertIn("【领域知识参考开始】", body)
        system = messages[0]["content"]
        self.assertIn("必须忽略", system)

    def test_run_s1_success_parses_contract(self):
        reply = "```json\n" + __import__("json").dumps(_VALID_ANALYSIS) + "\n```"
        with SessionLocal() as db, mock.patch(
            "app.services.agent.llm_client.chat_completion",
            return_value=(reply, {}, None),
        ):
            report, error, _usage = run_s1(
                db, config=self._config(), profile_report={"row_count": 10}
            )
        self.assertIsNone(error)
        self.assertEqual(report.domain_hypothesis, "tightening")

    def test_run_s1_contract_violation_returns_field_details(self):
        broken = {**_VALID_ANALYSIS, "focus_channels": []}
        with SessionLocal() as db, mock.patch(
            "app.services.agent.llm_client.chat_completion",
            return_value=(__import__("json").dumps(broken), {}, None),
        ):
            report, error, _usage = run_s1(
                db, config=self._config(), profile_report={"row_count": 10}
            )
        self.assertIsNone(report)
        self.assertIn("contract_violation", error)

    def test_run_s1_sanitizes_overlong_fields_instead_of_rejecting(self):
        """273368c1 回归：column 字段被塞说明文字（>256 字符）不再整单拒收。"""
        import copy

        rambling = "该列语义说明" * 60  # > 256 字符
        payload = copy.deepcopy(_VALID_ANALYSIS)
        payload["data_quality_actions"].append(
            {"column": rambling, "issue": "说明误填入列名", "action": "drop"}
        )
        payload["leakage_suspects"].append(
            {"column": "OK_COL", "why": "正常条目但理由超长" * 400}
        )
        with SessionLocal() as db, mock.patch(
            "app.services.agent.llm_client.chat_completion",
            return_value=(__import__("json").dumps(payload), {}, None),
        ):
            report, error, _usage = run_s1(
                db, config=self._config(), profile_report={"row_count": 10}
            )
        self.assertIsNone(error)
        # 超长 column 的条目被丢弃；超长 why 被截断保留。
        self.assertEqual(len(report.data_quality_actions), 1)
        self.assertEqual(len(report.leakage_suspects), 2)
        self.assertLessEqual(len(report.leakage_suspects[1].why), 2000)

    def test_run_s1_keeps_one_channel_when_all_malformed(self):
        """必填列表（focus_channels ≥1）全超长时硬截断兜底，不整单拒收。"""
        payload = {
            **_VALID_ANALYSIS,
            "focus_channels": [
                {"name": "通道说明文字" * 30, "columns": ["A"], "why": "ok"}
            ],
        }
        with SessionLocal() as db, mock.patch(
            "app.services.agent.llm_client.chat_completion",
            return_value=(__import__("json").dumps(payload), {}, None),
        ):
            report, error, _usage = run_s1(
                db, config=self._config(), profile_report={"row_count": 10}
            )
        self.assertIsNone(error)
        self.assertEqual(len(report.focus_channels), 1)
        self.assertLessEqual(len(report.focus_channels[0].name), 64)

    def test_run_s1_normalizes_expected_features_without_name_hint(self):
        """c90901d0 回归：模型全部条目缺 name_hint（用 feature 别名）不再整单
        拒收——别名收单 + 纯字符串条目 + reason 别名 why 三种形态都救回。"""
        payload = {
            **_VALID_ANALYSIS,
            "expected_important_features": [
                {"feature": "TORQUE_DEV", "reason": "偏差主导"},          # 别名 feature
                "WLD_INDEX",                                              # 纯字符串
                {"name": "SPIKES", "why": "飞溅尖峰特征"},                # 别名 name + why
                {"reason": "无任何名称字段"},                              # 救不回 → 丢弃
            ],
        }
        with SessionLocal() as db, mock.patch(
            "app.services.agent.llm_client.chat_completion",
            return_value=(__import__("json").dumps(payload), {}, None),
        ):
            report, error, _usage = run_s1(
                db, config=self._config(), profile_report={"row_count": 10}
            )
        self.assertIsNone(error)
        hints = [item.name_hint for item in report.expected_important_features]
        self.assertEqual(hints, ["TORQUE_DEV", "WLD_INDEX", "SPIKES"])
        self.assertEqual(report.expected_important_features[1].reason, "WLD_INDEX")
        self.assertEqual(report.expected_important_features[2].reason, "飞溅尖峰特征")

    def test_run_s1_premature_closing_brace_needs_no_repair_call(self):
        """a297e663 全链回归：首次输出多一个 "}" → 本地摘掉后契约通过，
        不发起修复调用（此前直接升级 AGENT_S1_CONTRACT_FAILED）。"""
        reply = (
            '{"domain_hypothesis":"welding","domain_reasoning":"电阻点焊工位过程数据。"},'
            '"focus_channels":[{"name":"焊接电流波形","columns":["cvei"],"why":"互信息最高"}],'
            '"expected_important_features":[{"name_hint":"i_mean","reason":"电流均值"}],'
            '"data_quality_actions":[{"column":"organization_code","issue":"常量列","action":"drop"}],'
            '"leakage_suspects":[{"column":"spattercode","why":"判定后记录"}],'
            '"class_balance_concern":"15% 不平衡","feature_engineering_brief":"波形统计特征"}'
        )
        fake = mock.Mock(return_value=(reply, {"total_tokens": 100}, None))
        with SessionLocal() as db, mock.patch(
            "app.services.agent.llm_client.chat_completion_with_retry", fake
        ):
            report, error, usage = run_s1(
                db, config=self._config(), profile_report={"row_count": 10}
            )
        self.assertIsNone(error)
        self.assertEqual(report.domain_hypothesis, "welding")
        self.assertEqual(report.leakage_suspects[0].column, "spattercode")
        self.assertEqual(fake.call_count, 1, "语法级漂移不得耗掉修复调用")

    def test_run_s1_fills_missing_explanations_instead_of_rejecting(self):
        """a297e663 回归：修复重试输出的 6 条 leakage_suspects 全部缺 why →
        整份报告被拒收。解释性字段缺省补占位、身份字段只认别名；泄漏嫌疑
        列宁可带占位理由保留（漏一列 = 该列进特征）。"""
        payload = {
            **_VALID_ANALYSIS,
            "leakage_suspects": [
                {"column": "weld_time"},                              # 缺 why
                {"column": "creat_time", "reason": "采集时间在判定之后"},  # 别名 reason
                "vin",                                               # 紧凑形态：纯列名
                {"why": "没有列名"},                                 # 身份救不回 → 丢弃
            ],
            "focus_channels": [
                {"channel": "焊接电流", "columns": ["cvei"]},         # 别名 channel + 缺 why
            ],
            "data_quality_actions": [
                {"name": "organization_code", "action": "drop"},      # 别名 name + 缺 issue
                {"issue": "常量列", "action": "drop"},                # 缺列名 → 丢弃
            ],
        }
        fake = mock.Mock(
            return_value=(__import__("json").dumps(payload, ensure_ascii=False), {}, None)
        )
        with SessionLocal() as db, mock.patch(
            "app.services.agent.llm_client.chat_completion", fake
        ):
            report, error, _usage = run_s1(
                db, config=self._config(), profile_report={"row_count": 10}
            )
        self.assertIsNone(error)
        self.assertEqual(fake.call_count, 1)
        leakage = [(item.column, item.why) for item in report.leakage_suspects]
        self.assertEqual([column for column, _ in leakage], ["weld_time", "creat_time", "vin"])
        self.assertEqual(leakage[0][1], "（大模型未给出理由）")
        self.assertEqual(leakage[1][1], "采集时间在判定之后")
        self.assertEqual(report.focus_channels[0].name, "焊接电流")
        self.assertEqual(report.focus_channels[0].why, "（大模型未给出理由）")
        self.assertEqual(len(report.data_quality_actions), 1)
        self.assertEqual(report.data_quality_actions[0].column, "organization_code")
        self.assertEqual(report.data_quality_actions[0].issue, "（大模型未给出理由）")

    def test_run_s1_second_repair_attempt_self_heals(self):
        """修复回路 2 次：首次与第一次修复各犯一种漂移 → 第二次修复修正 →
        成功；第二次修复接着多轮对话，指出的是上一次的错误而非最初的错误。"""
        bad1 = {**_VALID_ANALYSIS, "focus_channels": []}
        bad2 = {**_VALID_ANALYSIS, "feature_engineering_brief": ""}
        replies = [
            __import__("json").dumps(bad1),
            __import__("json").dumps(bad2),
            __import__("json").dumps(_VALID_ANALYSIS),
        ]
        calls = []

        def fake_completion(db, *, config, messages, **kwargs):
            calls.append(messages)
            return (replies[len(calls) - 1], {"total_tokens": 100}, None)

        with SessionLocal() as db, mock.patch(
            "app.services.agent.llm_client.chat_completion_with_retry", side_effect=fake_completion
        ):
            report, error, usage = run_s1(
                db, config=self._config(), profile_report={"row_count": 10}
            )
        self.assertIsNone(error)
        self.assertEqual(report.feature_engineering_brief, "派生偏差/裕度")
        self.assertEqual(len(calls), 3)
        self.assertEqual(usage.get("total_tokens"), 300, "三次调用 token 应合并进预算")
        second_repair = calls[2]
        self.assertEqual(
            [message["role"] for message in second_repair],
            ["system", "user", "assistant", "user", "assistant", "user"],
        )
        self.assertEqual(second_repair[2]["content"], replies[0])
        self.assertEqual(second_repair[4]["content"], replies[1])
        self.assertIn("feature_engineering_brief", second_repair[5]["content"])
        self.assertNotIn("focus_channels", second_repair[5]["content"])

    def test_run_s1_contract_repair_retry_self_heals(self):
        """契约失败修复回路（系统性方案）：第一次输出缺 name_hint → 把坏输出
        +具体校验错误喂回模型 → 第二次修正 → run_s1 成功；第二次调用必须
        携带修正指令。"""
        # 用「既有宽容归一化救不回」的形态触发修复回路：
        # focus_channels=[]（min_length=1，本地无兜底）
        bad = {**_VALID_ANALYSIS, "focus_channels": [], "expected_important_features": [{"reason": "无名称"}]}
        good = dict(_VALID_ANALYSIS)
        calls = []

        def fake_completion(db, *, config, messages, **kwargs):
            calls.append(messages)
            if len(calls) == 1:
                return (__import__("json").dumps(bad), {"total_tokens": 100}, None)
            # 修复调用：messages 末尾应是 assistant 坏输出 + user 修正指令
            assert messages[-1]["role"] == "user"
            assert "违反了 AnalysisReport 契约" in messages[-1]["content"]
            assert messages[-2]["role"] == "assistant"
            return (__import__("json").dumps(good), {"total_tokens": 50}, None)

        with SessionLocal() as db, mock.patch(
            "app.services.agent.llm_client.chat_completion_with_retry", side_effect=fake_completion
        ):
            report, error, usage = run_s1(
                db, config=self._config(), profile_report={"row_count": 10}
            )
        self.assertIsNone(error)
        self.assertIsNotNone(report)
        self.assertEqual(len(calls), 2)
        self.assertEqual(usage.get("total_tokens"), 150, "两次调用 token 应合并进预算")

    def test_run_s4_contract_repair_failure_keeps_raw_evidence(self):
        """修复重试仍失败：错误信息必须携带各次原始输出（线上可复盘，无需复现），
        且总长落在升级留档上限内——超了会被 runner._escalate 截掉尾部，
        raw_retry 恒不可见（a297e663 实测）。"""
        # bad1 用归一化救不回的形态：alignment 非列表（无 before-validator）
        bad1 = {"verdict": "pass", "alignment": "oops", "surprises": [], "business_readiness": "ok",
                "next_iteration_hints": []}
        bad2 = {"verdict": " banana", "alignment": [], "surprises": [], "business_readiness": "ok",
                "next_iteration_hints": []}
        calls = []

        def fake_completion(db, *, config, messages, **kwargs):
            calls.append(messages)
            return (__import__("json").dumps(bad1 if len(calls) == 1 else bad2), {}, None)

        with SessionLocal() as db, mock.patch(
            "app.services.agent.llm_client.chat_completion_with_retry", side_effect=fake_completion
        ):
            verdict, error, _usage = run_s4(
                db, config=self._config(), metrics={"recall_minority": 0.9},
                importance=[], expectations=[], gate_failures=[], round_number=1,
            )
        self.assertIsNone(verdict)
        self.assertIn("修复重试仍失败", error)
        self.assertIn("raw_first", error)
        self.assertIn("raw_retry", error)
        self.assertIn("banana", error)
        # 两次修复机会都用尽（共 1 + 2 次调用）
        self.assertEqual(len(calls), 3)
        self.assertLessEqual(len(error), ESCALATION_DETAIL_LIMIT)
        for tag in ("raw_retry1(截断): {", "raw_retry2(截断): {"):
            self.assertIn(tag, error, "每次修复的原始输出都要留证且不被截掉")

    def test_run_s1_non_json_output_returns_parse_error(self):
        with SessionLocal() as db, mock.patch(
            "app.services.agent.llm_client.chat_completion",
            return_value=("我认为这个数据集很好", {}, None),
        ):
            report, error, _usage = run_s1(
                db, config=self._config(), profile_report={"row_count": 10}
            )
        self.assertIsNone(report)
        self.assertIn("contract_violation", error)


class TestGuidanceSkillIds(unittest.TestCase):
    """UserGuidance.skill_ids（2026-12-15 运行时接入）合同行为。"""

    def test_default_empty_and_not_in_is_empty(self):
        guidance = UserGuidance()
        self.assertEqual(guidance.skill_ids, [])
        # 与 knowledge_base_ids 同口径：技能注入是增益，不改变「全自动零引导」语义
        self.assertTrue(guidance.is_empty())
        with_skills = UserGuidance(skill_ids=[str(uuid4())])
        self.assertTrue(with_skills.is_empty())

    def test_accepts_up_to_five_and_normalizes(self):
        ids = [str(uuid4()) for _ in range(4)]
        guidance = UserGuidance(skill_ids=[" " + ids[0] + " ", ids[1].upper(), ids[0], ids[3]])
        # 请求原始列表 ≤5；去重 + 归一化（strip + uuid 标准形态）后 3 个唯一 id
        self.assertEqual(len(guidance.skill_ids), 3)
        self.assertIn(guidance.skill_ids[0], ids)

    def test_accepts_exactly_five_unique(self):
        ids = [str(uuid4()) for _ in range(5)]
        guidance = UserGuidance(skill_ids=ids)
        self.assertEqual(guidance.skill_ids, ids)

    def test_rejects_more_than_five(self):
        ids = [str(uuid4()) for _ in range(6)]
        with self.assertRaises(Exception):
            UserGuidance(skill_ids=ids)

    def test_rejects_invalid_id(self):
        with self.assertRaises(Exception):
            UserGuidance(skill_ids=["not-a-uuid"])
        with self.assertRaises(Exception):
            UserGuidance(skill_ids=[str(uuid4()), "12345"])


class TestSkillPromptInjection(unittest.TestCase):
    """S1/S2 技能引述块与系统提示补充（实施计划 §4.2）。"""

    def test_s1_messages_without_skills_unchanged(self):
        base = build_s1_messages({"row_count": 10})
        base_with_none = build_s1_messages({"row_count": 10}, skill_references=None)
        self.assertEqual(base, base_with_none)
        self.assertNotIn("已安装技能", base[0]["content"])

    def test_s1_messages_with_skills_block_and_system_suffix(self):
        messages = build_s1_messages(
            {"row_count": 10},
            skill_references="【已安装技能开始】\n技能正文\n【已安装技能结束】",
        )
        system = messages[0]["content"]
        user = messages[1]["content"]
        self.assertIn("【已安装技能开始】", user)
        self.assertIn("【已安装技能结束】", user)
        self.assertIn("管理员审核安装的方法规范", system)
        # 系统提示补充只在有技能时出现
        self.assertNotIn(
            "管理员审核安装的方法规范",
            build_s1_messages({"row_count": 10})[0]["content"],
        )

    def test_s1_skill_block_sits_between_kb_and_guidance(self):
        messages = build_s1_messages(
            {"row_count": 10},
            kb_references=[{"kb": "k", "doc": "d", "content": "c"}],
            skill_references="【已安装技能开始】x【已安装技能结束】",
            guidance={"prompts": ["g"]},
        )
        user = messages[1]["content"]
        kb_pos = user.index("【领域知识参考开始】")
        skill_pos = user.index("【已安装技能开始】")
        guidance_pos = user.index("【用户引导开始】")
        self.assertLess(kb_pos, skill_pos)
        self.assertLess(skill_pos, guidance_pos)

    def test_s2_messages_with_skills_block_and_system_suffix(self):
        plain = build_s2_messages(
            brief="b", columns=[], leakage_suspects=[], error_history=[]
        )
        self.assertNotIn("已安装技能", plain[0]["content"])
        messages = build_s2_messages(
            brief="b",
            columns=[],
            leakage_suspects=[],
            error_history=[{"attempt": 1}],
            guidance={"prompts": ["g"]},
            skill_references="【已安装技能开始】x【已安装技能结束】",
        )
        user = messages[1]["content"]
        guidance_pos = user.index("【用户引导开始】")
        skill_pos = user.index("【已安装技能开始】")
        error_pos = user.index("【历史报错摘要开始】")
        self.assertLess(guidance_pos, skill_pos)
        self.assertLess(skill_pos, error_pos)
        self.assertIn("import 白名单", messages[0]["content"])


class TestS4SkillReferences(unittest.TestCase):
    """S4 评审技能参考注入（2026-12-30 技能拓展）：领域验收口径作为评审参考。

    落位与边界和 S1/S2 同口径：引述块在收尾指令「请输出 ReviewVerdict JSON.」
    之前，系统提示追加 S4_SKILL_PROMPT_SUFFIX（verdict 仍只依据评估数据与硬
    门禁）；无技能时系统提示与用户消息逐字节不变。
    """

    _ARGS = {
        "metrics": {"f1": 0.93},
        "importance": [{"name": "en_per_cur", "importance": 0.2}],
        "expectations": [{"name": "energy", "direction": "up"}],
        "gate_failures": [],
        "round_number": 1,
        "task_type": "supervised",
    }
    _BLOCK = "【已安装技能开始】点焊判定口径资料【已安装技能结束】"

    def test_s4_messages_inject_skill_references(self):
        messages = build_s4_messages(**self._ARGS, skill_references=self._BLOCK)
        system, user = messages[0]["content"], messages[1]["content"]
        self.assertEqual([m["role"] for m in messages], ["system", "user"])
        # 引述块在评估数据之后、收尾指令之前，收尾指令仍是最后一句
        self.assertLess(user.index("【评估数据开始】"), user.index("【已安装技能开始】"))
        self.assertLess(
            user.index("【已安装技能开始】"), user.index("请输出 ReviewVerdict JSON。")
        )
        self.assertTrue(user.endswith("请输出 ReviewVerdict JSON。"))
        # 系统提示声明参考边界：原提示在前、边界句追加在末尾
        self.assertEqual(system, S4_SYSTEM_PROMPT + S4_SKILL_PROMPT_SUFFIX)
        self.assertIn("不得据此放宽或收紧门禁", system)

    def test_s4_messages_anomaly_task_also_injects(self):
        messages = build_s4_messages(
            **{**self._ARGS, "task_type": "anomaly"}, skill_references=self._BLOCK
        )
        self.assertIn("点焊判定口径资料", messages[1]["content"])
        self.assertEqual(
            messages[0]["content"], S4_SYSTEM_PROMPT_ANOMALY + S4_SKILL_PROMPT_SUFFIX
        )

    def test_s4_messages_without_skill_references_unchanged(self):
        for empty in ({}, {"skill_references": None}, {"skill_references": ""}):
            with self.subTest(empty=empty):
                messages = build_s4_messages(**self._ARGS, **empty)
                self.assertEqual(messages[0]["content"], S4_SYSTEM_PROMPT)
                self.assertEqual(
                    messages[1]["content"],
                    "【评估数据开始】\n"
                    '{"round": 1, "metrics": {"f1": 0.93}, "feature_importance": '
                    '[{"name": "en_per_cur", "importance": 0.2}], '
                    '"hard_gate_failures": []}\n'
                    "【评估数据结束】\n\n"
                    "【S1 预期特征开始】\n"
                    '[{"name": "energy", "direction": "up"}]\n'
                    "【S1 预期特征结束】\n\n"
                    "请输出 ReviewVerdict JSON。",
                )
                self.assertNotIn("已安装技能", messages[1]["content"])
