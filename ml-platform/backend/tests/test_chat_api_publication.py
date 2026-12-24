"""Published chat API tests: knowledge-base publication, remote invoke, lifecycle."""
import sys, os, json, unittest, uuid
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, ".")

from fastapi.testclient import TestClient
from app.main import app
from app.database import Base, engine
from app.services.security import rate_limiter
from tests.auth_test_support import ensure_admin

Base.metadata.create_all(bind=engine)
client = TestClient(app)


def login(username="admin", password="admin123"):
    # Direct unittest runs do not load conftest, so keep the IP limiter clear.
    rate_limiter().clear()
    r = client.post("/api/auth/login", data={"username": username, "password": password})
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def create_kb(h, name):
    r = client.post("/api/knowledge/bases", json={"name": name, "description": "chat api test"}, headers=h)
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def upload_doc(h, kb_id, content, filename="doc.txt"):
    r = client.post(
        f"/api/knowledge/bases/{kb_id}/documents",
        data={"content": content},
        files={"file": (filename, content.encode("utf-8"), "text/plain")},
        headers=h,
    )
    assert r.status_code in (200, 201), r.text
    return r.json()


class TestChatAPIPublication(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ensure_admin()
        ensure_admin("chatpub_other", "chatpub_other_pw")
        cls.h = login()
        cls.other = login(username="chatpub_other", password="chatpub_other_pw")

    def setUp(self):
        self.kb_id = create_kb(self.h, f"ChatPubKB-{self._testMethodName}")

    def tearDown(self):
        client.delete(f"/api/knowledge/bases/{self.kb_id}", headers=self.h)

    def test_01_publish_idempotent_and_listed_in_market(self):
        first = client.post(f"/api/platform/apis/publish/chat/{self.kb_id}", headers=self.h)
        self.assertIn(first.status_code, [200, 201])
        body = first.json()
        self.assertEqual(body["api_type"], "chat")
        self.assertEqual(body["source_kind"], "chat")
        self.assertEqual(body["status"], "published")
        self.assertTrue(body["endpoint"].endswith(f"/chat/{self.kb_id}/invoke"))

        second = client.post(f"/api/platform/apis/publish/chat/{self.kb_id}", headers=self.h)
        self.assertIn(second.status_code, [200, 201])
        self.assertEqual(second.json()["id"], body["id"])

        market = client.get("/api/platform/apis", headers=self.h)
        self.assertEqual(market.status_code, 200)
        items = market.json() if isinstance(market.json(), list) else market.json().get("items", [])
        self.assertTrue(any(a["id"] == body["id"] for a in items))

    def test_02_publish_requires_kb_ownership(self):
        r = client.post(f"/api/platform/apis/publish/chat/{self.kb_id}", headers=self.other)
        self.assertEqual(r.status_code, 404)

    def test_03_invoke_before_publish_404(self):
        r = client.post(f"/api/platform/apis/chat/{self.kb_id}/invoke", json={"message": "hi"}, headers=self.h)
        self.assertEqual(r.status_code, 404)

    def test_04_offline_invoke_409(self):
        client.post(f"/api/platform/apis/publish/chat/{self.kb_id}", headers=self.h)
        off = client.post(f"/api/platform/apis/publish/chat/{self.kb_id}/offline", headers=self.h)
        self.assertEqual(off.status_code, 200)
        r = client.post(f"/api/platform/apis/chat/{self.kb_id}/invoke", json={"message": "hi"}, headers=self.h)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["detail"]["code"], "CHAT_API_OFFLINE")

    def test_05_invoke_invalid_message_422(self):
        client.post(f"/api/platform/apis/publish/chat/{self.kb_id}", headers=self.h)
        r = client.post(f"/api/platform/apis/chat/{self.kb_id}/invoke", json={"message": "   "}, headers=self.h)
        self.assertEqual(r.status_code, 422)

    def test_06_invoke_non_owner_404(self):
        client.post(f"/api/platform/apis/publish/chat/{self.kb_id}", headers=self.h)
        r = client.post(f"/api/platform/apis/chat/{self.kb_id}/invoke", json={"message": "hi"}, headers=self.other)
        self.assertEqual(r.status_code, 404)

    def test_07_invoke_llm_unconfigured_503_with_failed_stats(self):
        from app.config import settings
        if settings.llm_api_key:
            self.skipTest("LLM_API_KEY configured in this environment")
        client.post(f"/api/platform/apis/publish/chat/{self.kb_id}", headers=self.h)
        r = client.post(f"/api/platform/apis/chat/{self.kb_id}/invoke", json={"message": "点焊飞溅原因？"}, headers=self.h)
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.json()["detail"]["code"], "CHAT_LLM_NOT_CONFIGURED")
        detail = client.get("/api/platform/apis", headers=self.h)
        items = detail.json() if isinstance(detail.json(), list) else detail.json().get("items", [])
        row = next(a for a in items if a["source_kind"] == "chat" and a["source_id"] == self.kb_id)
        self.assertGreaterEqual(row["total_calls"], 1)
        self.assertGreaterEqual(row["failed_calls"], 1)

    def test_08_invoke_success_mocked_llm_returns_sources_and_counts(self):
        from app.config import settings
        upload_doc(self.h, self.kb_id, "点焊是一种电阻焊。点焊质量取决于焊接电流与电极压力。", filename="process.txt")
        published = client.post(f"/api/platform/apis/publish/chat/{self.kb_id}", headers=self.h)
        api_id = published.json()["id"]

        fake = _fake_llm("点焊飞溅与电流过大有关 [1]。", 42, 7)
        # A-15：出站调用改走网关共享客户端（连接复用），mock 目标同步
        from app.services import llm_gateway as gateway_module

        with mock.patch.object(
            gateway_module._HTTP_CLIENT, "post", return_value=fake,
        ) as llm_call, \
                mock.patch.object(settings, "llm_api_key", "test-key"):
            r = client.post(
                f"/api/platform/apis/chat/{self.kb_id}/invoke",
                json={"message": "点焊飞溅的原因？", "top_k": 3},
                headers=self.h,
            )
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["reply"], "点焊飞溅与电流过大有关 [1]。")
        self.assertIn("点焊", llm_call.call_args.kwargs["json"]["messages"][1]["content"])
        self.assertEqual(body["usage"]["prompt_tokens"], 42)
        self.assertIsInstance(body["sources"], list)
        self.assertGreaterEqual(len(body["sources"]), 1)

        listing = client.get("/api/platform/apis", headers=self.h)
        items = listing.json() if isinstance(listing.json(), list) else listing.json().get("items", [])
        row = next(a for a in items if a["id"] == api_id)
        self.assertGreaterEqual(row["total_calls"], 1)
        self.assertGreaterEqual(row["success_calls"], 1)

    def test_09_delete_kb_takes_chat_api_offline_and_market_delete_allowed(self):
        published = client.post(f"/api/platform/apis/publish/chat/{self.kb_id}", headers=self.h)
        api_id = published.json()["id"]
        deleted = client.delete(f"/api/knowledge/bases/{self.kb_id}", headers=self.h)
        self.assertIn(deleted.status_code, [200, 204])

        def _row():
            listing = client.get("/api/platform/apis", headers=self.h)
            items = listing.json() if isinstance(listing.json(), list) else listing.json().get("items", [])
            return next(a for a in items if a["id"] == api_id)

        self.assertEqual(_row()["status"], "offline")
        r = client.post(f"/api/platform/apis/chat/{self.kb_id}/invoke", json={"message": "hi"}, headers=self.h)
        self.assertEqual(r.status_code, 409)

        market_delete = client.delete(f"/api/platform/apis/{api_id}", headers=self.h)
        self.assertEqual(market_delete.status_code, 200)

        # Recreate for tearDown cleanup path
        self.kb_id = create_kb(self.h, f"ChatPubKB-cleanup-{self._testMethodName}")


from types import SimpleNamespace


class _FakeLimiter:
    """令牌限流桩：与 RedisTokenBucket.consume 的决策字段对齐。"""

    def __init__(self, allowed=True, retry_after_seconds=3):
        self.allowed = allowed
        self.retry_after_seconds = retry_after_seconds
        self.keys = []

    def consume(self, key, *, capacity, refill_per_second):
        self.keys.append(key)
        return SimpleNamespace(allowed=self.allowed, retry_after_seconds=self.retry_after_seconds)


def _patch_chat_limiter(limiter):
    # chat invoke 函数内 import 工厂：patch 模块属性即可生效
    return mock.patch(
        "app.api.inference_production._default_rate_limiter", lambda: limiter,
    )


def _fake_llm(content="令牌调用回答 [1].", prompt=5, completion=3):
    """网关 chat_completion(stream=False) 以 `with post(...) as response` 消费——
    fake 须同时是上下文管理器（__enter__ 返回自身）。"""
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


def _mock_llm_call(content="令牌调用回答 [1]."):
    from app.services import llm_gateway as gateway_module

    return mock.patch.object(gateway_module._HTTP_CLIENT, "post", return_value=_fake_llm(content))


class TestChatAPITokens(unittest.TestCase):
    """对话 API 访问令牌（2026-12-23）：发放→外部调用→轮换→吊销全生命周期。

    TestClient 级用例——令牌校验/事务提交/错误映射只有过 HTTP 才测得到
    （服务层直调假绿教训）。
    """

    @classmethod
    def setUpClass(cls):
        ensure_admin()
        ensure_admin("chatpub_other", "chatpub_other_pw")
        cls.h = login()
        cls.other = login(username="chatpub_other", password="chatpub_other_pw")

    def setUp(self):
        self.kb_id = create_kb(self.h, f"ChatTokenKB-{self._testMethodName}")
        published = client.post(f"/api/platform/apis/publish/chat/{self.kb_id}", headers=self.h)
        assert published.status_code in (200, 201), published.text

    def tearDown(self):
        client.delete(f"/api/knowledge/bases/{self.kb_id}", headers=self.h)

    def _create_key(self):
        r = client.post(
            f"/api/platform/apis/chat/{self.kb_id}/api-keys",
            json={"scopes": ["chat.invoke"]}, headers=self.h,
        )
        assert r.status_code == 201, r.text
        return r.json()

    def _token_invoke(self, token, kb_id=None):
        return client.post(
            f"/api/platform/apis/chat/{kb_id or self.kb_id}/invoke",
            json={"message": "点焊飞溅的原因？"},
            headers={"X-Inference-Api-Key": token},
        )

    def test_01_create_list_owner_only_and_scope_locked(self):
        created = self._create_key()
        self.assertTrue(created["plaintext"].startswith("mli_"))
        self.assertEqual(len(created["prefix"]), 12)
        self.assertEqual(created["scopes"], ["chat.invoke"])

        listing = client.get(f"/api/platform/apis/chat/{self.kb_id}/api-keys", headers=self.h)
        self.assertEqual(listing.status_code, 200)
        self.assertGreaterEqual(listing.json()["total"], 1)

        # 非所有者：列表/发放都 404 隐藏（与发布口径一致）
        self.assertEqual(
            client.get(f"/api/platform/apis/chat/{self.kb_id}/api-keys", headers=self.other).status_code,
            404,
        )
        self.assertEqual(
            client.post(f"/api/platform/apis/chat/{self.kb_id}/api-keys", json={}, headers=self.other).status_code,
            404,
        )
        # scope 只允许 chat.invoke
        r = client.post(
            f"/api/platform/apis/chat/{self.kb_id}/api-keys",
            json={"scopes": ["project.read"]}, headers=self.h,
        )
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["detail"]["code"], "INFERENCE_API_KEY_SCOPE_INVALID")

    def test_02_token_invoke_success_and_accounted(self):
        token = self._create_key()["plaintext"]
        from app.config import settings

        with _patch_chat_limiter(_FakeLimiter()), \
                mock.patch.object(settings, "llm_api_key", "test-key"), \
                _mock_llm_call():
            r = self._token_invoke(token)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["reply"], "令牌调用回答 [1].")

        listing = client.get("/api/platform/apis", headers=self.h)
        items = listing.json() if isinstance(listing.json(), list) else listing.json().get("items", [])
        row = next(a for a in items if a["source_kind"] == "chat" and a["source_id"] == self.kb_id)
        self.assertGreaterEqual(row["total_calls"], 1)
        self.assertGreaterEqual(row["success_calls"], 1)

    def test_03_invoke_without_credentials_401(self):
        # 既无 JWT 也无令牌 → 401（此前无凭据路径不存在）
        r = client.post(f"/api/platform/apis/chat/{self.kb_id}/invoke", json={"message": "hi"})
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["detail"]["code"], "CHAT_API_UNAUTHORIZED")
        # 无效 JWT / 无效令牌 → 401
        r = client.post(
            f"/api/platform/apis/chat/{self.kb_id}/invoke", json={"message": "hi"},
            headers={"Authorization": "Bearer not-a-jwt"},
        )
        self.assertEqual(r.status_code, 401)
        r = self._token_invoke("mli_not-a-real-token-value")
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["detail"]["code"], "INFERENCE_API_KEY_INVALID")

    def test_04_non_owner_jwt_still_404_hidden(self):
        r = client.post(
            f"/api/platform/apis/chat/{self.kb_id}/invoke", json={"message": "hi"},
            headers=self.other,
        )
        self.assertEqual(r.status_code, 404)

    def test_05_foreign_kb_token_401(self):
        token = self._create_key()["plaintext"]
        other_kb = create_kb(self.h, f"ChatTokenKB-other-{self._testMethodName}")
        try:
            client.post(f"/api/platform/apis/publish/chat/{other_kb}", headers=self.h)
            from app.config import settings

            with _patch_chat_limiter(_FakeLimiter()), \
                    mock.patch.object(settings, "llm_api_key", "test-key"):
                r = self._token_invoke(token, kb_id=other_kb)
            self.assertEqual(r.status_code, 401)
            self.assertEqual(r.json()["detail"]["code"], "INFERENCE_API_KEY_INVALID")
        finally:
            client.delete(f"/api/knowledge/bases/{other_kb}", headers=self.h)

    def test_06_rotate_new_key_works_old_in_grace(self):
        old = self._create_key()["plaintext"]
        from app.config import settings

        keys = client.get(f"/api/platform/apis/chat/{self.kb_id}/api-keys", headers=self.h).json()["items"]
        key_id = keys[0]["id"]
        with _patch_chat_limiter(_FakeLimiter()), \
                mock.patch.object(settings, "llm_api_key", "test-key"), \
                _mock_llm_call():
            rotated = client.post(f"/api/inference-api-keys/{key_id}/rotate", headers=self.h)
        self.assertEqual(rotated.status_code, 200, rotated.text)
        new_plaintext = rotated.json()["plaintext"]
        self.assertNotEqual(new_plaintext, old)

        with _patch_chat_limiter(_FakeLimiter()), \
                mock.patch.object(settings, "llm_api_key", "test-key"), \
                _mock_llm_call():
            self.assertEqual(self._token_invoke(new_plaintext).status_code, 200)
            # 旧 Key 默认 24h 宽限期内仍可验证
            self.assertEqual(self._token_invoke(old).status_code, 200)

    def test_07_revoke_then_401(self):
        token = self._create_key()["plaintext"]
        keys = client.get(f"/api/platform/apis/chat/{self.kb_id}/api-keys", headers=self.h).json()["items"]
        key_id = keys[0]["id"]
        revoked = client.post(f"/api/inference-api-keys/{key_id}/revoke", headers=self.h)
        self.assertEqual(revoked.status_code, 200)
        self.assertIsNotNone(revoked.json()["revoked_at"])
        from app.config import settings

        with _patch_chat_limiter(_FakeLimiter()), \
                mock.patch.object(settings, "llm_api_key", "test-key"):
            r = self._token_invoke(token)
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["detail"]["code"], "INFERENCE_API_KEY_REVOKED")

    def test_08_rate_limited_429_with_retry_after(self):
        token = self._create_key()["plaintext"]
        from app.config import settings

        with _patch_chat_limiter(_FakeLimiter(allowed=False, retry_after_seconds=7)), \
                mock.patch.object(settings, "llm_api_key", "test-key"):
            r = self._token_invoke(token)
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r.json()["detail"]["code"], "CHAT_API_RATE_LIMITED")
        self.assertEqual(r.headers.get("Retry-After"), "7")

    def test_09_rate_backend_unavailable_503_fail_closed(self):
        token = self._create_key()["plaintext"]
        from app.config import settings

        with _patch_chat_limiter(None), \
                mock.patch.object(settings, "llm_api_key", "test-key"):
            r = self._token_invoke(token)
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.json()["detail"]["code"], "RATE_LIMIT_BACKEND_UNAVAILABLE")


class TestChatApiMultiKbAndProfile(unittest.TestCase):
    """多知识库联合发布 + 大模型档案绑定（2026-12-23 用户需求两项）。"""

    @classmethod
    def setUpClass(cls):
        ensure_admin()
        ensure_admin("chatpub_other", "chatpub_other_pw")
        cls.h = login()
        cls.other = login(username="chatpub_other", password="chatpub_other_pw")

    def setUp(self):
        self.kb_ids = [
            create_kb(self.h, f"MultiKB-A-{self._testMethodName}"),
            create_kb(self.h, f"MultiKB-B-{self._testMethodName}"),
        ]
        upload_doc(self.h, self.kb_ids[0], "点焊工艺要求焊接电流稳定。", filename="spot.txt")
        upload_doc(self.h, self.kb_ids[1], "螺接工艺要求扭矩受控。", filename="bolt.txt")

    def tearDown(self):
        for kb_id in self.kb_ids:
            client.delete(f"/api/knowledge/bases/{kb_id}", headers=self.h)

    def _publish(self, kb_ids=None, profile_id=None, headers=None):
        payload: dict = {"kb_ids": kb_ids or self.kb_ids}
        if profile_id:
            payload["llm_profile_id"] = profile_id
        r = client.post("/api/platform/apis/publish/chat", json=payload, headers=headers or self.h)
        assert r.status_code in (200, 201), r.text
        return r.json()

    def _make_profile(self, enabled=True):
        from cryptography.fernet import Fernet
        from pydantic import SecretStr

        from app.config import settings
        from app.database import SessionLocal
        from app.models.llm_profile import LLMProfile
        from app.services.llm_profile_crypto import encrypt_llm_api_key

        settings.llm_master_key = SecretStr(Fernet.generate_key().decode("ascii"))
        profile = LLMProfile(
            name=f"combo-profile-{uuid.uuid4().hex[:6]}",
            provider="openai_compatible", deployment="cloud",
            api_url="https://profile.example.invalid/v1", model_id="profile-model",
            api_key_encrypted=encrypt_llm_api_key("sk-profile", settings.llm_master_key),
            enabled=enabled, temperature=0.2, timeout_seconds=12,
        )
        with SessionLocal() as profile_db:
            profile_db.add(profile)
            profile_db.commit()
            return str(profile.id)

    def _invoke(self, entry, headers=None):
        from app.config import settings

        with _mock_llm_call(), mock.patch.object(settings, "llm_api_key", "test-key"):
            return client.post(
                entry["endpoint"], json={"message": "点焊和螺接的工艺要点？"},
                headers=headers or self.h,
            )

    def test_01_multi_kb_publish_merged_invoke_and_idempotent(self):
        from types import SimpleNamespace
        from app.services import llm_gateway as gateway_module

        entry = self._publish()
        self.assertEqual(entry["api_type"], "chat")
        self.assertIsNone(entry["source_id"])
        self.assertEqual(sorted(entry["kb_ids"]), sorted(self.kb_ids))
        self.assertIn("/chat-api/", entry["endpoint"])
        self.assertIn("+", entry["name"])

        fake = _fake_llm("联合回答 [1]", 9, 4)
        with mock.patch.object(gateway_module._HTTP_CLIENT, "post", return_value=fake) as llm_call, \
                mock.patch("app.config.settings.llm_api_key", "test-key", create=True):
            r = client.post(entry["endpoint"], json={"message": "电流和扭矩的要求？"}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        sent = llm_call.call_args.kwargs["json"]["messages"][1]["content"]
        self.assertIn("焊接电流稳定", sent)
        self.assertIn("扭矩受控", sent, "两库内容都应进入上下文")
        kb_names = {source.get("kb_name") for source in body["sources"] if source.get("kb_name")}
        self.assertGreaterEqual(len(kb_names), 1)
        self.assertEqual(len(body["kb_names"]), 2)

        # 幂等：同集合再发布 → 同一条目；不同集合 → 新条目
        again = self._publish()
        self.assertEqual(again["id"], entry["id"])
        single = self._publish(kb_ids=[self.kb_ids[0]])
        self.assertNotEqual(single["id"], entry["id"])
        self.assertEqual(single["source_id"], self.kb_ids[0])
        self.assertTrue(single["name"].startswith("MultiKB-A-"))
        self.assertTrue(single["name"].endswith(" 对话"))

    def test_02_profile_binding_drives_outbound_call(self):
        from types import SimpleNamespace
        from app.services import llm_gateway as gateway_module

        profile_id = self._make_profile()
        entry = self._publish(profile_id=profile_id)
        self.assertEqual(entry["llm_profile_id"], profile_id)
        self.assertIsNotNone(entry["llm_profile_name"])

        fake = _fake_llm("档案回答", 5, 2)
        with mock.patch.object(gateway_module._HTTP_CLIENT, "post", return_value=fake) as llm_call, \
                mock.patch("app.config.settings.llm_api_key", "test-key", create=True):
            r = client.post(entry["endpoint"], json={"message": "要点？"}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["model"], "profile-model")
        # api_url 走位置参数（openai_compatible 会被规范化补 /chat/completions 尾）；
        # body model/temperature 采用档案口径
        self.assertTrue(
            str(llm_call.call_args.args[0]).startswith("https://profile.example.invalid/v1"),
            llm_call.call_args.args[0],
        )
        self.assertEqual(llm_call.call_args.kwargs["json"]["model"], "profile-model")
        self.assertEqual(llm_call.call_args.kwargs["json"]["temperature"], 0.2)

    def test_03_cross_owner_and_token_scope_guards(self):
        # 他人知识库混入组合 → 404 隐藏
        other_kb = create_kb(self.other, f"MultiKB-OTHER-{self._testMethodName}")
        try:
            r = client.post("/api/platform/apis/publish/chat", json={
                "kb_ids": [self.kb_ids[0], other_kb],
            }, headers=self.h)
            self.assertEqual(r.status_code, 404)
            # 他人 JWT 调组合 → 404 隐藏
            entry = self._publish()
            self.assertEqual(client.post(
                entry["endpoint"], json={"message": "hi"}, headers=self.other,
            ).status_code, 404)
            # 令牌权限单位=知识库：A 库令牌可调含 A 的组合；仅含 B 的组合 401
            token_r = client.post(
                f"/api/platform/apis/chat/{self.kb_ids[0]}/api-keys",
                json={"scopes": ["chat.invoke"]}, headers=self.h,
            )
            self.assertEqual(token_r.status_code, 201, token_r.text)
            token = token_r.json()["plaintext"]
            from types import SimpleNamespace
            from app.services import llm_gateway as gateway_module
            from app.config import settings

            fake = _fake_llm("ok")
            combo_only_b = self._publish(kb_ids=[self.kb_ids[1]])
            with mock.patch.object(gateway_module._HTTP_CLIENT, "post", return_value=fake), \
                    mock.patch.object(settings, "llm_api_key", "test-key", create=True), \
                    _patch_chat_limiter(_FakeLimiter()):
                ok = client.post(entry["endpoint"], json={"message": "hi"},
                                 headers={"X-Inference-Api-Key": token})
                denied = client.post(combo_only_b["endpoint"], json={"message": "hi"},
                                     headers={"X-Inference-Api-Key": token})
            self.assertEqual(ok.status_code, 200, ok.text)
            self.assertEqual(denied.status_code, 401)
        finally:
            client.delete(f"/api/knowledge/bases/{other_kb}", headers=self.other)

    def test_04_disabled_profile_fails_closed_503(self):
        profile_id = self._make_profile(enabled=False)
        entry = self._publish(profile_id=profile_id)
        r = self._invoke(entry)
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.json()["detail"]["code"], "CHAT_LLM_NOT_CONFIGURED")

    def test_05_too_many_kbs_422(self):
        r = client.post("/api/platform/apis/publish/chat", json={
            "kb_ids": [str(uuid.uuid4()) for _ in range(11)],
        }, headers=self.h)
        # 入口契约（schema max_length=10）先行 422；服务层 TOO_MANY_KBS 兜底内部调用
        self.assertEqual(r.status_code, 422)

    def test_07_gen_params_configurable(self):
        """生成参数可配置（2026-12-24 用户需求「应该支持配置」）：
        发布持久化 → 出站按条目参数应用（思考档位/温度/最大输出）→ 空对象清空。"""
        from app.services import llm_gateway as gateway_module
        from app.config import settings

        # 发布时携带生成参数
        entry = self._publish()
        r = client.post("/api/platform/apis/publish/chat", json={
            "kb_ids": self.kb_ids,
            "gen_params": {"thinking_level": "disabled", "temperature": 0.1, "max_tokens": 500},
        }, headers=self.h)
        self.assertEqual(r.status_code in (200, 201), True, r.text)
        entry = r.json()
        self.assertEqual(entry["gen_params"], {
            "thinking_level": "disabled", "temperature": 0.1, "max_tokens": 500,
        })

        # 出站请求体应用条目参数：max_tokens=500（正文预算）、temperature=0.1、
        # 思考档位 disabled 经档案映射进请求体（无映射的档案则不注入——不造假）
        fake = _fake_llm("参数化回答")
        with mock.patch.object(gateway_module._HTTP_CLIENT, "post", return_value=fake) as llm_call, \
                mock.patch("app.config.settings.llm_api_key", "test-key", create=True):
            r = client.post(entry["endpoint"], json={"message": "要点？"}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        body = llm_call.call_args.kwargs["json"]
        self.assertEqual(body["temperature"], 0.1)
        # max_tokens 语义=正文字数预算；网关自动 ×4 思考余量（500×4=2000，
        # 推理型空回复根修——截断思考会导致空回复）
        self.assertEqual(body["max_tokens"], 2000)

        # 请求体显式温度优先于条目配置
        fake2 = _fake_llm("ok")
        with mock.patch.object(gateway_module._HTTP_CLIENT, "post", return_value=fake2) as llm_call2, \
                mock.patch("app.config.settings.llm_api_key", "test-key", create=True):
            client.post(entry["endpoint"], json={"message": "hi", "temperature": 0.9}, headers=self.h)
        self.assertEqual(llm_call2.call_args.kwargs["json"]["temperature"], 0.9)

        # 空对象发布 = 清空为跟随默认
        r = client.post("/api/platform/apis/publish/chat", json={
            "kb_ids": self.kb_ids, "gen_params": {},
        }, headers=self.h)
        self.assertEqual(r.status_code in (200, 201), True, r.text)
        self.assertIn(r.json()["gen_params"], (None, {}))

    def test_06_online_offline_toggle_single_and_combo(self):
        """上线/下线开关（2026-12-24 用户报障根修）：单库上线曾因旧签名 500、
        组合下线曾 KNOWLEDGE_BASE_NOT_FOUND。"""
        from types import SimpleNamespace
        from app.services import llm_gateway as gateway_module
        from app.config import settings

        combo = self._publish()
        single = self._publish(kb_ids=[self.kb_ids[0]])

        # 单库组合各自下线
        off_combo = client.post(f"/api/platform/apis/{combo['id']}/offline", headers=self.h)
        self.assertEqual(off_combo.status_code, 200, off_combo.text)
        self.assertEqual(off_combo.json()["status"], "offline")
        off_single = client.post(f"/api/platform/apis/{single['id']}/offline", headers=self.h)
        self.assertEqual(off_single.status_code, 200, off_single.text)

        # 各自再上线（组合曾 404、单库曾 500）→ 复用同一条目且恢复发布
        fake = _fake_llm("ok")
        with mock.patch.object(gateway_module._HTTP_CLIENT, "post", return_value=fake), \
                mock.patch.object(settings, "llm_api_key", "test-key", create=True):
            on_combo = client.post(f"/api/platform/apis/{combo['id']}/online", headers=self.h)
            on_single = client.post(f"/api/platform/apis/{single['id']}/online", headers=self.h)
        self.assertEqual(on_combo.status_code, 200, on_combo.text)
        self.assertEqual(on_combo.json()["status"], "published")
        self.assertEqual(on_combo.json()["id"], combo["id"])
        self.assertEqual(on_single.status_code, 200, on_single.text)
        self.assertEqual(on_single.json()["id"], single["id"])

        # 组合调用恢复可用
        with mock.patch.object(gateway_module._HTTP_CLIENT, "post", return_value=fake), \
                mock.patch.object(settings, "llm_api_key", "test-key", create=True), \
                _patch_chat_limiter(_FakeLimiter()):
            r = client.post(combo["endpoint"], json={"message": "hi"}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)


if __name__ == "__main__":
    unittest.main()
