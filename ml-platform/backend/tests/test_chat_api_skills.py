"""对话 API 技能绑定测试（2026-12-30 技能拓展）：发布绑定校验/序列化/
invoke 技能注入与使用计数。镜像 test_chat_api_publication 样板。"""
import sys, os, json, unittest, uuid
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, ".")

from fastapi.testclient import TestClient
from app.main import app
from app.database import Base, SessionLocal, engine
from app.models.agent_skill import AgentSkill
from app.services.security import rate_limiter
from tests.auth_test_support import ensure_admin

Base.metadata.create_all(bind=engine)
client = TestClient(app)


def login(username="admin", password="admin123"):
    rate_limiter().clear()
    r = client.post("/api/auth/login", data={"username": username, "password": password})
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def create_kb(h, name):
    r = client.post("/api/knowledge/bases", json={"name": name, "description": "chat api skills test"}, headers=h)
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def _fake_llm(content="技能注入回答。", prompt=5, completion=3):
    """网关 chat_completion(stream=False) 以 `with post(...) as response` 消费。"""
    fake = mock.Mock()
    fake.__enter__ = mock.Mock(return_value=fake)
    fake.__exit__ = mock.Mock(return_value=False)
    fake.raise_for_status = mock.Mock()
    fake.status_code = 200
    payload = {
        "choices": [{"message": {"content": content}}],
        "usage": {"prompt_tokens": prompt, "completion_tokens": completion},
    }
    fake.json.return_value = payload
    fake.text = json.dumps(payload)
    return fake


class TestChatAPISkills(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ensure_admin()
        cls.h = login()

    def setUp(self):
        self.kb_id = create_kb(self.h, f"ChatSkillKB-{self._testMethodName}")
        db = SessionLocal()
        try:
            self.skill_enabled = AgentSkill(
                name=f"skill-{uuid.uuid4().hex[:8]}",
                description="点焊质量判定口径：先结论后依据",
                skill_md="---\nname: x\n---\n点焊质量判定口径资料。",
                enabled=True,
            )
            self.skill_disabled = AgentSkill(
                name=f"skill-off-{uuid.uuid4().hex[:8]}",
                description="已停用技能",
                skill_md="---\nname: y\n---\n",
                enabled=False,
            )
            db.add_all([self.skill_enabled, self.skill_disabled])
            db.commit()
            db.refresh(self.skill_enabled)
            db.refresh(self.skill_disabled)
        finally:
            db.close()

    def tearDown(self):
        client.delete(f"/api/knowledge/bases/{self.kb_id}", headers=self.h)
        db = SessionLocal()
        try:
            for row in (self.skill_enabled, self.skill_disabled):
                cached = db.get(AgentSkill, row.id)
                if cached is not None:
                    db.delete(cached)
            db.commit()
        finally:
            db.close()

    def _publish(self, skill_ids=None):
        payload = {"kb_ids": [self.kb_id]}
        if skill_ids is not None:
            payload["skill_ids"] = skill_ids
        return client.post("/api/platform/apis/publish/chat", json=payload, headers=self.h)

    def test_01_publish_with_skills_persists_and_serializes(self):
        r = self._publish([str(self.skill_enabled.id)])
        self.assertEqual(r.status_code, 201, r.text)
        body = r.json()
        self.assertEqual(body["skill_ids"], [str(self.skill_enabled.id)])
        listing = client.get("/api/platform/apis", headers=self.h)
        items = listing.json() if isinstance(listing.json(), list) else listing.json().get("items", [])
        row = next(a for a in items if a["id"] == body["id"])
        self.assertEqual(row["skill_ids"], [str(self.skill_enabled.id)])

    def test_02_publish_rejects_unknown_disabled_and_too_many(self):
        r = self._publish([str(uuid.uuid4())])
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["detail"]["code"], "CHAT_SKILL_INVALID")

        r = self._publish([str(self.skill_disabled.id)])
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["detail"]["code"], "CHAT_SKILL_INVALID")

        r = self._publish([str(uuid.uuid4()) for _ in range(6)])
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["detail"]["code"], "CHAT_SKILL_TOO_MANY")

    def test_03_publish_empty_list_clears_binding(self):
        first = self._publish([str(self.skill_enabled.id)])
        self.assertEqual(first.status_code, 201)
        second = self._publish([])
        self.assertEqual(second.status_code, 201)
        self.assertEqual(second.json().get("skill_ids", []), [])

    def test_04_invoke_injects_skill_block_and_marks_used(self):
        upload = client.post(
            f"/api/knowledge/bases/{self.kb_id}/documents",
            data={"content": "点焊是一种电阻焊。"},
            files={"file": ("doc.txt", "点焊是一种电阻焊。".encode("utf-8"), "text/plain")},
            headers=self.h,
        )
        assert upload.status_code in (200, 201), upload.text
        published = self._publish([str(self.skill_enabled.id)])
        api_id = published.json()["id"]

        fake = _fake_llm("技能注入回答。", 42, 7)
        from app.config import settings
        from app.services import llm_gateway as gateway_module

        with mock.patch.object(
            gateway_module._HTTP_CLIENT, "post", return_value=fake,
        ) as llm_call, \
                mock.patch.object(settings, "llm_api_key", "test-key"):
            r = client.post(
                f"/api/platform/apis/chat/{self.kb_id}/invoke",
                json={"message": "点焊质量怎么判定？", "top_k": 3},
                headers=self.h,
            )
        self.assertEqual(r.status_code, 200, r.text)
        system_content = llm_call.call_args.kwargs["json"]["messages"][0]["content"]
        # 技能文档进 system：技能名与正文资料可见
        self.assertIn(self.skill_enabled.name, system_content)
        self.assertIn("点焊质量判定口径", system_content)

        db = SessionLocal()
        try:
            row = db.get(AgentSkill, self.skill_enabled.id)
            self.assertGreaterEqual(row.use_count, 1)
            self.assertIsNotNone(row.last_used_at)
        finally:
            db.close()

    def test_05_invoke_without_skills_has_no_block(self):
        published = self._publish([])
        api_id = published.json()["id"]
        fake = _fake_llm("普通回答。")
        from app.config import settings
        from app.services import llm_gateway as gateway_module

        with mock.patch.object(
            gateway_module._HTTP_CLIENT, "post", return_value=fake,
        ) as llm_call, \
                mock.patch.object(settings, "llm_api_key", "test-key"):
            r = client.post(
                f"/api/platform/apis/chat/{self.kb_id}/invoke",
                json={"message": "点焊质量怎么判定？"},
                headers=self.h,
            )
        self.assertEqual(r.status_code, 200, r.text)
        system_content = llm_call.call_args.kwargs["json"]["messages"][0].get("content") or ""
        self.assertNotIn(self.skill_enabled.name, system_content)
