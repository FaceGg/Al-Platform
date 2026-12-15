"""Chat API integration tests."""
import sys, os, unittest
sys.path.insert(0, ".")

from fastapi.testclient import TestClient
from app.main import app
from app.database import Base, engine
from tests.auth_test_support import ensure_admin

Base.metadata.create_all(bind=engine)
client = TestClient(app)


def login():
    r = client.post("/api/auth/login", data={"username": "admin", "password": "admin123"})
    return {"Authorization": "Bearer " + r.json()["access_token"]}


class TestChatAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Ensure admin exists for fresh DB
        ensure_admin()
        cls.h = login()

    def test_01_chat_status(self):
        r = client.get("/api/chat/status")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertIn("configured", data)
        self.assertIn("model", data)

    def test_02_chat_without_api_key(self):
        """Chat should return error message when LLM not configured."""
        r = client.post("/api/chat", json={"message": "Hello"}, headers=self.h)
        self.assertIn(r.status_code, [200, 201])
        data = r.json()
        self.assertIn("type", data)
        self.assertEqual(data["type"], "error")

    def test_03_chat_with_system_prompt(self):
        r = client.post("/api/chat", json={
            "message": "What is spot welding?",
            "system_prompt": "You are an expert in welding manufacturing.",
        }, headers=self.h)
        self.assertIn(r.status_code, [200, 201])

    def test_04_chat_empty_message(self):
        r = client.post("/api/chat", json={"message": ""}, headers=self.h)
        self.assertIn(r.status_code, [200, 201, 422])

    def test_05_chat_requires_auth(self):
        r = client.post("/api/chat", json={"message": "Hello"})
        self.assertEqual(r.status_code, 401)

    def test_06_chat_status_no_auth(self):
        r = client.get("/api/chat/status")
        self.assertEqual(r.status_code, 200)

    def test_07_chat_long_message(self):
        long_msg = "Tell me about " + "welding " * 200
        r = client.post("/api/chat", json={"message": long_msg}, headers=self.h)
        self.assertIn(r.status_code, [200, 201])

    def _create_kb_with_doc(self, name):
        r = client.post("/api/knowledge/bases", json={"name": name, "description": "chat kb test"}, headers=self.h)
        self.assertIn(r.status_code, [200, 201])
        kb_id = r.json()["id"]
        r = client.post(
            f"/api/knowledge/bases/{kb_id}/documents",
            data={"content": "点焊是一种电阻焊。点焊质量取决于焊接电流与电极压力。"},
            headers=self.h,
        )
        self.assertIn(r.status_code, [200, 201])
        return kb_id

    def test_08_chat_with_kb_returns_sources_even_without_llm_key(self):
        from app.config import settings
        if settings.llm_api_key:
            self.skipTest("LLM_API_KEY configured in this environment")
        kb_id = self._create_kb_with_doc("ChatKBBound")
        try:
            r = client.post("/api/chat", json={
                "message": "点焊质量取决于什么？",
                "kb_id": kb_id,
                "top_k": 3,
            }, headers=self.h)
            self.assertEqual(r.status_code, 200)
            data = r.json()
            # Retrieval happens before the LLM call, so sources are present
            # even though the reply itself is the not-configured error.
            self.assertEqual(data["type"], "error")
            self.assertIsInstance(data.get("sources"), list)
            self.assertGreaterEqual(len(data["sources"]), 1)
            self.assertIn("点焊", data["sources"][0]["content"])
            self.assertEqual(data["kb"]["id"], kb_id)
            self.assertTrue(data["kb"]["name"])
        finally:
            client.delete(f"/api/knowledge/bases/{kb_id}", headers=self.h)

    def test_09_chat_with_unknown_kb_404(self):
        r = client.post("/api/chat", json={
            "message": "hello",
            "kb_id": "00000000-0000-0000-0000-000000000000",
        }, headers=self.h)
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json()["detail"]["code"], "KNOWLEDGE_BASE_NOT_FOUND")

    def test_10_chat_stream_with_kb_emits_sources_first(self):
        from app.config import settings
        if settings.llm_api_key:
            self.skipTest("LLM_API_KEY configured in this environment")
        kb_id = self._create_kb_with_doc("ChatKBStream")
        try:
            with client.stream("POST", "/api/chat/stream", json={
                "message": "点焊质量取决于什么？",
                "kb_id": kb_id,
            }, headers=self.h) as response:
                self.assertEqual(response.status_code, 200)
                body = "".join(chunk for chunk in response.iter_text())
            self.assertIn("sources", body)
            self.assertIn("点焊", body)
            self.assertIn("LLM not configured", body)
        finally:
            client.delete(f"/api/knowledge/bases/{kb_id}", headers=self.h)

    def test_11_chat_without_kb_unchanged_contract(self):
        r = client.post("/api/chat", json={"message": "Hello", "kb_id": None}, headers=self.h)
        self.assertIn(r.status_code, [200, 201])
        data = r.json()
        self.assertIn("type", data)
        self.assertNotIn("kb", data)
        self.assertNotIn("sources", data)

    def test_12_chat_with_empty_kb_degrades_to_plain_llm(self):
        """KB with no documents yields no sources: warning set, LLM still called."""
        r = client.post("/api/knowledge/bases", json={"name": "ChatKBEmpty", "description": ""}, headers=self.h)
        self.assertIn(r.status_code, [200, 201])
        kb_id = r.json()["id"]
        try:
            r = client.post("/api/chat", json={"message": "hello", "kb_id": kb_id}, headers=self.h)
            self.assertEqual(r.status_code, 200)
            data = r.json()
            self.assertEqual(data["type"], "error")  # LLM key absent in test env
            self.assertEqual(data.get("sources"), [])
            self.assertTrue(data.get("kb_warning"))
        finally:
            client.delete(f"/api/knowledge/bases/{kb_id}", headers=self.h)

    def test_13_chat_attachments_invalid_kind_rejected(self):
        """附件契约：kind 不在 image/text → 422，不静默丢弃。"""
        r = client.post("/api/chat", json={
            "message": "hello",
            "attachments": [{"name": "a.exe", "kind": "binary", "data": "xx"}],
        }, headers=self.h)
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["detail"]["code"], "ATTACHMENT_INVALID")

    def test_14_chat_attachments_image_requires_data_url(self):
        """图片附件必须是 data:image/* data URL。"""
        r = client.post("/api/chat", json={
            "message": "hello",
            "attachments": [{"name": "a.png", "kind": "image", "data": "http://example.com/a.png"}],
        }, headers=self.h)
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["detail"]["code"], "ATTACHMENT_INVALID")

    def test_15_chat_attachments_text_too_large_rejected(self):
        r = client.post("/api/chat", json={
            "message": "hello",
            "attachments": [{"name": "big.txt", "kind": "text", "data": "x" * 80001}],
        }, headers=self.h)
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["detail"]["code"], "ATTACHMENT_TOO_LARGE")


class TestAssembleMessagesAttachments(unittest.TestCase):
    """附件组装：文本拼进问题、图片走 OpenAI 多模态 content 数组。"""

    def _assemble(self, attachments):
        from app.api.chat import _assemble_messages
        return _assemble_messages("sys", "问题", None, None, attachments)

    def test_text_attachment_quoted_into_question(self):
        messages = self._assemble([{"name": "note.txt", "kind": "text", "data": "扭矩数据异常"}])
        self.assertEqual(len(messages), 2)
        content = messages[-1]["content"]
        self.assertIsInstance(content, str)
        self.assertIn("[附件 note.txt]", content)
        self.assertIn("扭矩数据异常", content)
        self.assertIn("问题", content)

    def test_image_attachment_builds_multimodal_content(self):
        data_url = "data:image/png;base64,aGVsbG8="
        messages = self._assemble([{"name": "weld.png", "kind": "image", "data": data_url}])
        content = messages[-1]["content"]
        self.assertIsInstance(content, list)
        self.assertEqual(content[0], {"type": "text", "text": "问题"})
        self.assertEqual(content[1], {"type": "image_url", "image_url": {"url": data_url}})

    def test_mixed_attachments_keep_order_and_text_join(self):
        messages = self._assemble([
            {"name": "a.txt", "kind": "text", "data": "AAA"},
            {"name": "b.png", "kind": "image", "data": "data:image/png;base64,Qg=="},
            {"name": "c.txt", "kind": "text", "data": "CCC"},
        ])
        content = messages[-1]["content"]
        self.assertIsInstance(content, list)
        self.assertIn("[附件 a.txt]\nAAA", content[0]["text"])
        self.assertIn("[附件 c.txt]\nCCC", content[0]["text"])
        self.assertEqual(content[1]["type"], "image_url")

    def test_no_attachments_keeps_plain_string(self):
        messages = self._assemble([])
        self.assertEqual(messages[-1]["content"], "问题")


class TestAssembleMessagesSkills(unittest.TestCase):
    """_assemble_messages 技能块（2026-12-15 运行时接入，实施计划 §4.3）。"""

    def _assemble(self, attachments=None, skill_block=None, system_prompt=""):
        from app.api.chat import _assemble_messages

        return _assemble_messages(
            system_prompt, "问题", None, None, attachments, skill_block
        )

    def test_no_skill_block_unchanged(self):
        plain = self._assemble()
        with_none = self._assemble(skill_block=None)
        self.assertEqual(plain, with_none)
        # 空 system 且无技能 → 不发 system 消息（既有口径）
        self.assertEqual(plain, [{"role": "user", "content": "问题"}])

    def test_skill_block_appended_to_system_end(self):
        messages = self._assemble(system_prompt="你是助手", skill_block="【已安装技能开始】X【已安装技能结束】")
        self.assertEqual(messages[0]["role"], "system")
        content = messages[0]["content"]
        self.assertIn("你是助手", content)
        # 技能块排在 system 末尾
        self.assertGreater(content.index("【已安装技能开始】"), content.index("你是助手"))

    def test_skill_block_alone_creates_system_message(self):
        """空系统提示词 + 技能：system 只含技能块（仍发 system 消息）。"""
        messages = self._assemble(skill_block="【已安装技能开始】X【已安装技能结束】")
        self.assertEqual(messages[0]["role"], "system")
        self.assertIn("已安装技能", messages[0]["content"])
        self.assertEqual(messages[1]["role"], "user")

    def test_skill_block_after_rag_appendix(self):
        from app.api.chat import _assemble_messages

        messages = _assemble_messages(
            "sys", "问题", "参考内容", None, None, "【已安装技能开始】X【已安装技能结束】"
        )
        system = messages[0]["content"]
        self.assertLess(system.index("参考资料附录" if "参考资料附录" in system else "sys"),
                        system.index("【已安装技能开始】"))


class TestChatSkillInjection(unittest.TestCase):
    """端点级技能注入：/api/chat skills 回传、use_count 递增、缺省零变化。"""

    @classmethod
    def setUpClass(cls):
        ensure_admin()
        cls.h = login()

    def setUp(self):
        from uuid import uuid4

        from app.database import SessionLocal
        from app.models.agent_skill import AgentSkill

        self._db = SessionLocal()
        suffix = uuid4().hex[:6]
        self.base = AgentSkill(
            name=f"chat-dep-base-{suffix}",
            description="对话测试依赖技能",
            version="v1.0.0",
            skill_md="---\nname: base\nversion: v1.0.0\n---\n\n依赖基础正文",
        )
        self.child = AgentSkill(
            name=f"chat-dep-child-{suffix}",
            description="对话测试子技能",
            version="v2.0.0",
            skill_md=(
                f"---\nname: child\nversion: v2.0.0\ndependencies:\n  - {self.base.name}\n---\n\n子技能正文"
            ),
        )
        self._db.add_all([self.base, self.child])
        self._db.commit()
        self._extra_ids: list = []  # 单个用例临时建的技能，随 _cleanup 一并删除
        self.addCleanup(self._cleanup)

    def _skill(self, tag: str, description: str):
        """建一个独立技能（无依赖），登记到清理列表。"""
        from uuid import uuid4

        from app.models.agent_skill import AgentSkill

        skill = AgentSkill(
            name=f"chat-{tag}-{uuid4().hex[:6]}",
            description=description,
            version="v1.0.0",
            skill_md=f"---\nname: {tag}\nversion: v1.0.0\n---\n\n{description}",
        )
        self._db.add(skill)
        self._db.commit()
        self._extra_ids.append(skill.id)
        return skill

    def _cleanup(self):
        from app.models.agent_skill import AgentSkill

        self._db.query(AgentSkill).filter(
            AgentSkill.id.in_([self.base.id, self.child.id, *self._extra_ids])
        ).delete(synchronize_session=False)
        self._db.commit()
        self._db.close()

    def _post_chat(self, payload, headers):
        from types import SimpleNamespace
        from unittest import mock

        captured = {}

        def fake_completion(db, *, config, messages, **kwargs):
            captured["messages"] = messages
            return ("测试回复", {"prompt_tokens": 1, "completion_tokens": 1}, None)

        profile = SimpleNamespace(
            api_key="sk-test", api_url="https://example.com/v1",
            model_id="test-model", provider="openai_compatible",
            timeout_seconds=30, profile_id="p1", profile_name="chat-skill-test",
        )
        with mock.patch("app.api.chat.resolve_profile", return_value=profile), mock.patch(
            "app.api.chat.chat_completion", side_effect=fake_completion
        ):
            response = client.post("/api/chat", json=payload, headers=headers)
        return response, captured

    def test_skill_ids_inject_block_and_report_skills(self):
        from app.models.agent_skill import AgentSkill

        response, captured = self._post_chat(
            {"message": "解释一下", "skill_ids": [str(self.child.id)]}, self.h
        )
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["type"], "success")
        skills = data.get("skills") or []
        self.assertEqual([s["name"] for s in skills], [self.base.name, self.child.name])
        sources = {s["name"]: s["source"] for s in skills}
        self.assertEqual(sources[self.child.name], "selected")
        self.assertEqual(sources[self.base.name], "dependency")
        self.assertEqual(skills[0]["version"], "v1.0.0")
        # system 消息含技能引述块
        system = captured["messages"][0]["content"]
        self.assertIn("【已安装技能开始】", system)
        self.assertIn(self.child.name, system)
        # 使用统计 +1
        self._db.expire_all()
        row = self._db.get(AgentSkill, self.child.id)
        self.assertGreaterEqual(row.use_count, 1)

    def test_bogus_skill_id_yields_no_skills_key(self):
        response, captured = self._post_chat(
            {"message": "解释一下", "skill_ids": ["00000000-0000-0000-0000-000000000000"]},
            self.h,
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("skills", response.json())
        self.assertNotIn("【已安装技能开始】", captured["messages"][0]["content"])

    def test_skill_auto_matches_by_message(self):
        response, captured = self._post_chat(
            {"message": f"请讲讲 {self.child.name} 怎么用", "skill_auto": True}, self.h
        )
        self.assertEqual(response.status_code, 200)
        skills = response.json().get("skills") or []
        self.assertTrue(any(s["name"] == self.child.name for s in skills))
        self.assertTrue(any(s["source"] == "auto" for s in skills))
        self.assertIn("【已安装技能开始】", captured["messages"][0]["content"])

    def test_selected_and_auto_take_union(self):
        """复审 C1（用户裁定取并集）：手选技能与自动匹配同时生效，手选在前。"""
        response, captured = self._post_chat(
            {
                "message": f"请讲讲 {self.child.name} 怎么用",
                "skill_ids": [str(self.base.id)],
                "skill_auto": True,
            },
            self.h,
        )
        self.assertEqual(response.status_code, 200, response.text)
        skills = response.json().get("skills") or []
        names = [s["name"] for s in skills]
        sources = {s["name"]: s["source"] for s in skills}
        self.assertIn(self.base.name, names)
        self.assertIn(self.child.name, names)
        self.assertEqual(sources[self.base.name], "selected")
        self.assertEqual(sources[self.child.name], "auto")
        # 手选在前、自动匹配在后：响应顺序与引述块内顺序一致
        self.assertLess(names.index(self.base.name), names.index(self.child.name))
        system = captured["messages"][0]["content"]
        self.assertLess(system.index(self.base.name), system.index(self.child.name))

    def test_union_does_not_duplicate_selected_skill(self):
        """同一技能既是手选（或其依赖）又被自动匹配命中：只注入一次，来源保留手选侧。"""
        response, _captured = self._post_chat(
            {
                "message": f"请讲讲 {self.child.name} 怎么用",
                "skill_ids": [str(self.child.id)],
                "skill_auto": True,
            },
            self.h,
        )
        skills = response.json().get("skills") or []
        names = [s["name"] for s in skills]
        self.assertEqual(names.count(self.child.name), 1)
        self.assertEqual(names.count(self.base.name), 1)
        sources = {s["name"]: s["source"] for s in skills}
        self.assertEqual(sources[self.child.name], "selected")
        self.assertEqual(sources[self.base.name], "dependency")

    def test_union_caps_total_at_five(self):
        """合计最多 5 个：手选闭包 3 个 → 自动匹配只补 2 个（自动匹配自身 ≤3）。"""
        selected_extra = self._skill("sel", "手选的独立技能")
        candidates = [self._skill(f"auto{i}", f"自动匹配候选 {i}") for i in range(4)]
        message = "请讲讲 " + " ".join(skill.name for skill in candidates) + " 怎么用"
        response, _captured = self._post_chat(
            {
                "message": message,
                "skill_ids": [str(self.child.id), str(selected_extra.id)],
                "skill_auto": True,
            },
            self.h,
        )
        self.assertEqual(response.status_code, 200, response.text)
        skills = response.json().get("skills") or []
        sources = [s["source"] for s in skills]
        self.assertEqual(len(skills), 5)
        self.assertEqual(sources.count("selected"), 2)  # child + 手选的独立技能
        self.assertEqual(sources.count("dependency"), 1)  # base（child 的依赖）
        self.assertEqual(sources.count("auto"), 2)
        self.assertNotIn("skills_warning", response.json())

    def test_skill_usage_not_counted_when_llm_call_fails(self):
        """使用次数在模型调用成功后才计：调用失败不计数（复审 C4）。"""
        from types import SimpleNamespace
        from unittest import mock

        from app.models.agent_skill import AgentSkill

        profile = SimpleNamespace(
            api_key="sk-test", api_url="https://example.com/v1",
            model_id="test-model", provider="openai_compatible",
            timeout_seconds=30, profile_id="p1", profile_name="chat-skill-test",
        )
        with mock.patch("app.api.chat.resolve_profile", return_value=profile), mock.patch(
            "app.api.chat.chat_completion", side_effect=RuntimeError("upstream down")
        ):
            response = client.post(
                "/api/chat",
                json={"message": "解释一下", "skill_ids": [str(self.child.id)]},
                headers=self.h,
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["type"], "error")
        self.assertNotIn("skills", response.json())
        self._db.expire_all()
        self.assertEqual(self._db.get(AgentSkill, self.child.id).use_count, 0)
        self.assertEqual(self._db.get(AgentSkill, self.base.id).use_count, 0)

    def test_skill_warning_returned_for_missing_dependency(self):
        """声明的依赖未安装：技能照常注入，并回传「少注入了什么」（复审 C5）。"""
        from uuid import uuid4

        from app.models.agent_skill import AgentSkill

        orphan = AgentSkill(
            name=f"chat-orphan-{uuid4().hex[:6]}",
            description="依赖未安装的对话技能",
            version="v1.0.0",
            skill_md=(
                "---\nname: orphan\nversion: v1.0.0\ndependencies:\n"
                "  - chat-not-installed-dep\n---\n\n正文"
            ),
        )
        self._db.add(orphan)
        self._db.commit()
        self._extra_ids.append(orphan.id)
        response, _captured = self._post_chat(
            {"message": "解释一下", "skill_ids": [str(orphan.id)]}, self.h
        )
        data = response.json()
        self.assertEqual([s["name"] for s in data["skills"]], [orphan.name])
        self.assertIn("chat-not-installed-dep", data["skills_warning"])
        # 没有告警的请求不带该键（契约零变化）
        response2, _captured2 = self._post_chat(
            {"message": "解释一下", "skill_ids": [str(self.child.id)]}, self.h
        )
        self.assertNotIn("skills_warning", response2.json())

    def test_no_skill_params_keeps_response_unchanged(self):
        """缺省（无 skill_ids/skill_auto）→ 响应无 skills 键（契约零变化）。"""
        response, captured = self._post_chat({"message": "纯聊天"}, self.h)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("skills", response.json())
        self.assertNotIn("【已安装技能开始】", captured["messages"][0]["content"])

    def test_tool_orchestration_branch_skips_skills(self):
        """工具编排分支：答复是工具结果汇报——不注入、不回传技能。"""
        from types import SimpleNamespace
        from unittest import mock

        from app.services.chat_tool_orchestrator import ToolOrchestration

        outcome = ToolOrchestration(
            "done", "工具结果", {"tool": "list_datasets", "status": "done", "ok": True},
        )
        profile = SimpleNamespace(
            api_key="sk-test", api_url="https://example.com/v1",
            model_id="test-model", provider="openai_compatible",
            timeout_seconds=30, profile_id="p1", profile_name="chat-skill-test",
        )
        with mock.patch(
            "app.services.chat_tool_orchestrator.orchestrate", return_value=outcome,
        ), mock.patch("app.api.chat.resolve_profile", return_value=profile):
            response = client.post(
                "/api/chat",
                json={"message": "查一下数据集", "skill_ids": [str(self.child.id)]},
                headers=self.h,
            )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["type"], "success")
        self.assertNotIn("skills", data)


if __name__ == "__main__":
    unittest.main()
