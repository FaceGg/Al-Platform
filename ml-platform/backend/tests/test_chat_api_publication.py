"""Published chat API tests: knowledge-base publication, remote invoke, lifecycle."""
import sys, os, unittest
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

        fake = mock.Mock()
        fake.raise_for_status = mock.Mock()
        fake.json.return_value = {
            "choices": [{"message": {"content": "点焊飞溅与电流过大有关 [1]。"}}],
            "usage": {"prompt_tokens": 42, "completion_tokens": 7},
        }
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


def _fake_llm():
    fake = mock.Mock()
    fake.raise_for_status = mock.Mock()
    fake.json.return_value = {
        "choices": [{"message": {"content": "令牌调用回答 [1]."}}],
        "usage": {"prompt_tokens": 5, "completion_tokens": 3},
    }
    return fake


def _mock_llm_call():
    from app.services import llm_gateway as gateway_module

    return mock.patch.object(gateway_module._HTTP_CLIENT, "post", return_value=_fake_llm())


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


if __name__ == "__main__":
    unittest.main()
