"""流式端点 /api/chat/stream2 测试（编排前置/参数校验/事件协议）。"""
import json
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


def parse_sse(text: str) -> list[dict]:
    events = []
    for line in text.splitlines():
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if not data or data == "[DONE]":
            continue
        try:
            events.append(json.loads(data))
        except ValueError:
            pass
    return events


class TestChatStream2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ensure_admin()
        cls.h = login()

    def test_01_requires_auth(self):
        r = client.post("/api/chat/stream2", json={"message": "hi"})
        self.assertEqual(r.status_code, 401)

    def test_02_invalid_attachment_rejected(self):
        r = client.post("/api/chat/stream2", json={
            "message": "hi",
            "attachments": [{"name": "a.bin", "kind": "binary", "data": "xx"}],
        }, headers=self.h)
        self.assertEqual(r.status_code, 422)

    def test_03_no_key_yields_error_event_then_done(self):
        """无可用 LLM key → error 事件（含可读信息）+ [DONE] 哨兵。"""
        from app.config import settings
        if settings.llm_api_key:
            self.skipTest("LLM_API_KEY configured in this environment")
        r = client.post("/api/chat/stream2", json={"message": "hello"}, headers=self.h)
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/event-stream", r.headers.get("content-type", ""))
        events = parse_sse(r.text)
        kinds = [e.get("type") for e in events]
        self.assertIn("error", kinds)
        self.assertTrue(r.text.rstrip().endswith("[DONE]"))

    def test_04_tool_orchestration_short_circuits_as_reply_event(self):
        """编排命中 → 一次性 reply 事件（带 tool_call），无 delta。"""
        from unittest import mock

        from app.services.chat_tool_orchestrator import ToolOrchestration

        outcome = ToolOrchestration(
            "done", "测试摘要", {"tool": "list_datasets", "status": "done", "ok": True},
        )
        # patch 使用方命名空间（chat_stream 模块级绑定的引用）
        with mock.patch(
            "app.services.chat_tool_orchestrator.orchestrate", return_value=outcome,
        ), mock.patch(
            "app.api.chat_stream.resolve_profile",
        ) as profile_mock:
            profile_mock.side_effect = lambda db, **kw: mock.MagicMock(
                api_key="sk-test", provider="openai_compatible", timeout_seconds=30,
            )
            r = client.post("/api/chat/stream2", json={"message": "查点焊项目的数据集"}, headers=self.h)
        self.assertEqual(r.status_code, 200)
        events = parse_sse(r.text)
        reply_events = [e for e in events if e.get("type") == "reply"]
        self.assertEqual(len(reply_events), 1)
        self.assertEqual(reply_events[0]["text"], "测试摘要")
        self.assertEqual(reply_events[0]["tool_call"]["tool"], "list_datasets")
        self.assertNotIn("delta", [e.get("type") for e in events])
        self.assertTrue(r.text.rstrip().endswith("[DONE]"))

    @classmethod
    def _make_skill(cls):
        """全局库造一个种子技能（流式事件用例共用），返回技能名与 id。"""
        from uuid import uuid4

        from app.database import SessionLocal
        from app.models.agent_skill import AgentSkill

        db = SessionLocal()
        skill = AgentSkill(
            name=f"stream-skill-{uuid4().hex[:6]}",
            description="流式技能注入测试：拧紧质量分析方法规范",
            version="v1.2.0",
            skill_md="---\nname: stream\nversion: v1.2.0\n---\n\n流式技能正文",
        )
        db.add(skill)
        db.commit()
        payload = {"id": str(skill.id), "name": skill.name}
        db.close()
        return payload

    @staticmethod
    def _cleanup_skill(skill_id: str) -> None:
        import uuid as _uuid

        from app.database import SessionLocal
        from app.models.agent_skill import AgentSkill

        with SessionLocal() as db:
            db.query(AgentSkill).filter(
                AgentSkill.id == _uuid.UUID(skill_id)
            ).delete(synchronize_session=False)
            db.commit()

    class _FakeStream:
        """模拟上游 SSE 响应（openai_compatible delta 形态）。"""

        status_code = 200

        def __init__(self, lines):
            self._lines = lines

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def iter_lines(self):
            return iter(self._lines)

        def read(self):
            return b""

    def test_05_skills_event_precedes_first_delta(self):
        """技能注入：skills 事件在首个 delta 之前；无 skill_ids 时无该事件。"""
        import json as _json
        from unittest import mock

        skill = self._make_skill()
        self.addCleanup(self._cleanup_skill, skill["id"])
        upstream = self._FakeStream([
            'data: ' + _json.dumps({"choices": [{"delta": {"content": "你好"}}]}),
            "data: [DONE]",
        ])
        profile = mock.MagicMock(
            api_key="sk-test", provider="openai_compatible", timeout_seconds=30,
            model_id="test-model", api_url="https://example.com/v1",
            profile_id="p1", profile_name="stream-test", max_tokens=500,
        )
        with mock.patch(
            "app.api.chat_stream.resolve_profile", return_value=profile,
        ), mock.patch(
            "app.api.chat_stream._HTTP_CLIENT.stream", return_value=upstream,
        ):
            r = client.post(
                "/api/chat/stream2",
                json={"message": "解释拧紧质量", "skill_ids": [skill["id"]]},
                headers=self.h,
            )
        self.assertEqual(r.status_code, 200)
        events = parse_sse(r.text)
        types = [e.get("type") for e in events]
        self.assertIn("skills", types)
        self.assertIn("delta", types)
        self.assertLess(types.index("skills"), types.index("delta"))
        skills_event = next(e for e in events if e.get("type") == "skills")
        self.assertEqual(skills_event["skills"][0]["id"], skill["id"])
        self.assertEqual(skills_event["skills"][0]["version"], "v1.2.0")
        self.assertEqual(skills_event["skills"][0]["source"], "selected")

        # 缺省（无 skill_ids）→ 无 skills 事件
        with mock.patch(
            "app.api.chat_stream.resolve_profile", return_value=profile,
        ), mock.patch(
            "app.api.chat_stream._HTTP_CLIENT.stream", return_value=upstream,
        ):
            r2 = client.post("/api/chat/stream2", json={"message": "纯聊天"}, headers=self.h)
        events2 = parse_sse(r2.text)
        self.assertNotIn("skills", [e.get("type") for e in events2])

    def test_06_skills_event_skipped_in_tool_branch(self):
        """工具编排命中：一次性 reply——不注入、不下发 skills 事件。"""
        import json as _json
        from unittest import mock

        from app.services.chat_tool_orchestrator import ToolOrchestration

        skill = self._make_skill()
        self.addCleanup(self._cleanup_skill, skill["id"])
        outcome = ToolOrchestration(
            "done", "工具摘要", {"tool": "list_datasets", "status": "done", "ok": True},
        )
        profile = mock.MagicMock(
            api_key="sk-test", provider="openai_compatible", timeout_seconds=30,
        )
        with mock.patch(
            "app.services.chat_tool_orchestrator.orchestrate", return_value=outcome,
        ), mock.patch(
            "app.api.chat_stream.resolve_profile", return_value=profile,
        ), mock.patch(
            "app.api.chat_stream._HTTP_CLIENT.stream",
            return_value=self._FakeStream(['data: ' + _json.dumps({"choices": [{"delta": {"content": "x"}}]}), "data: [DONE]"]),
        ):
            r = client.post(
                "/api/chat/stream2",
                json={"message": "查一下数据集列表", "skill_ids": [skill["id"]]},
                headers=self.h,
            )
        events = parse_sse(r.text)
        self.assertEqual([e.get("type") for e in events if e.get("type") == "reply"], ["reply"])
        self.assertNotIn("skills", [e.get("type") for e in events])
        self.assertNotIn("delta", [e.get("type") for e in events])


class TestExtractCache(unittest.TestCase):
    """三种供应商 usage 形态的缓存命中提取；anthropic 分母含缓存读+写。"""

    def test_deepseek_openai_form(self):
        from app.api.chat_stream import _extract_cache

        out = _extract_cache({
            "prompt_tokens": 1000, "completion_tokens": 50,
            "prompt_cache_hit_tokens": 640, "prompt_cache_miss_tokens": 360,
        })
        self.assertEqual(out, {"hit": 640, "prompt": 1000})

    def test_openai_details_form(self):
        from app.api.chat_stream import _extract_cache

        out = _extract_cache({
            "prompt_tokens": 500, "completion_tokens": 20,
            "prompt_tokens_details": {"cached_tokens": 128},
        })
        self.assertEqual(out, {"hit": 128, "prompt": 500})

    def test_anthropic_form_denominator_includes_cache(self):
        """input_tokens 不含缓存读/写：分母 = hit + creation + input。
        （976% 荒谬值根因：曾只拿 input 当分母）"""
        from app.api.chat_stream import _extract_cache

        out = _extract_cache({
            "input_tokens": 354, "output_tokens": 200,
            "cache_read_input_tokens": 3540, "cache_creation_input_tokens": 100,
        })
        self.assertEqual(out, {"hit": 3540, "prompt": 3994})

    def test_hit_clamped_to_total(self):
        from app.api.chat_stream import _extract_cache

        out = _extract_cache({"prompt_tokens": 100, "prompt_cache_hit_tokens": 300})
        self.assertEqual(out["hit"], 100)

    def test_no_cache_fields_returns_none(self):
        from app.api.chat_stream import _extract_cache

        self.assertIsNone(_extract_cache({"prompt_tokens": 10, "completion_tokens": 2}))
        self.assertIsNone(_extract_cache("not-a-dict"))


if __name__ == "__main__":
    unittest.main()
