"""LLM 阶段调用断线重连测试。

合同（2026-11-08 定稿）：网络类断连（含 ReadError/Errno 104 连接重置——
长生成被中间设备掐断的典型形态）与空回复自动重连——最多 5 次、每次间隔
60s，全部失败才返回错误；非网络类错误立即返回不重连；契约失败发生在
调用成功之后，不属于重连层。
"""

import os
import unittest
from unittest import mock

os.environ.setdefault("LLM_MASTER_KEY", __import__(
    "cryptography.fernet", fromlist=["Fernet"]
).Fernet.generate_key().decode("ascii"))

from app.services.agent import llm_client  # noqa: E402


class _FakeHttpxError(Exception):
    """以 httpx 异常类名伪装，命中 _TRANSIENT_NETWORK_ERRORS 名单。"""


def _patch_sleep():
    return mock.patch("time.sleep", lambda *_: None)


class TestChatCompletionWithRetry(unittest.TestCase):
    def _call(self, side_effects, **kwargs):
        calls = {"n": 0}

        def fake_chat_completion(db, **_kwargs):
            calls["n"] += 1
            outcome = side_effects[min(calls["n"], len(side_effects)) - 1]
            if isinstance(outcome, Exception):
                raise outcome
            return outcome, {"total_tokens": 10}, None

        with mock.patch.object(llm_client, "chat_completion", fake_chat_completion), _patch_sleep():
            reply, usage, error = llm_client.chat_completion_with_retry(
                db=None,
                config=mock.Mock(),
                messages=[{"role": "user", "content": "hi"}],
                temperature=0.2,
                max_tokens=100,
                purpose="test",
                **kwargs,
            )
        return reply, usage, error, calls["n"]

    def test_read_error_reconnected_until_success(self):
        # Errno 104 连接重置形态：第 1 次被掐，第 2 次重连成功
        error = _FakeHttpxError("[Errno 104] Connection reset by peer")
        error.__class__.__name__ = "ReadError"
        reply, _usage, err, calls = self._call([error, "ok"])
        self.assertEqual(err, None)
        self.assertEqual(reply, "ok")
        self.assertEqual(calls, 2)

    def test_empty_completion_reconnected_then_success(self):
        # 上游负载空回复：暂态，重连可救
        reply, _usage, err, calls = self._call([None, "fine"])
        self.assertEqual(err, None)
        self.assertEqual(reply, "fine")
        self.assertEqual(calls, 2)

    def test_transient_exhausted_after_all_reconnects(self):
        # 调参策略（2026-12-01 用户裁定）：最多 30 次重连全部失败才放弃
        # （间隔 10s）；连续同形态失败会触发出口探测——mock 探测成功以
        # 覆盖全次数路径
        error = _FakeHttpxError("reset")
        error.__class__.__name__ = "ReadError"
        with mock.patch.object(llm_client, "_probe_egress", return_value=True):
            reply, _usage, err, calls = self._call([error] * 30)
        self.assertIsNone(reply)
        self.assertIn("ReadError", err)
        self.assertIn("30 reconnect attempts, 10s interval", err)
        self.assertEqual(calls, 30)

    def test_reconnect_interval_is_ten_seconds(self):
        # 每次重连间隔固定 10s（非递增退避）
        sleeps = []
        with mock.patch("time.sleep", lambda s, *_: sleeps.append(s)):
            with mock.patch.object(llm_client, "_probe_egress", return_value=True):
                with mock.patch.object(llm_client, "chat_completion",
                                       side_effect=_conn_reset()):
                    llm_client.chat_completion_with_retry(
                        db=None, config=mock.Mock(),
                        messages=[{"role": "user", "content": "hi"}],
                        temperature=0.2, max_tokens=100, purpose="test",
                    )
        self.assertEqual(sleeps, [10] * 29)

    def test_empty_exhausted_reports_empty(self):
        reply, _usage, err, calls = self._call([None] * 30)
        self.assertIsNone(reply)
        self.assertIn("llm_empty_completion", err)
        self.assertIn("30 reconnect attempts", err)
        self.assertEqual(calls, 30)

    def test_egress_probe_failure_abandons_early(self):
        """连续 5 次同形态失败 + 出口探测失败 → 提前放弃（不再挂满墙钟）。

        用户实测场景：上游/出口级挂死重试无意义，挂满 1h 纯浪费。"""
        error = _FakeHttpxError("reset")
        error.__class__.__name__ = "ReadError"
        with mock.patch.object(llm_client, "_probe_egress", return_value=False):
            reply, _usage, err, calls = self._call([error] * 10)
        self.assertIsNone(reply)
        self.assertIn("egress probe failed", err)
        self.assertLess(calls, 10)

    def test_egress_probe_success_resets_streak(self):
        """出口探测成功（网络恢复）→ 连续计数重置，继续重试而非放弃。"""
        error = _FakeHttpxError("reset")
        error.__class__.__name__ = "ReadError"
        effects = [error] * 5 + ["ok"]  # 5 次同形态失败触发探测，探测成功
        with mock.patch.object(llm_client, "_probe_egress", return_value=True) as probe:
            reply, _usage, err, calls = self._call(effects)
        self.assertIsNone(err)
        self.assertEqual(reply, "ok")
        self.assertEqual(calls, 6)
        self.assertEqual(probe.call_count, 1)

    def test_non_transient_fails_immediately(self):
        # 确定性失败（认证/契约类，无暂态特征）不重试立即返回
        error = _FakeHttpxError("401 unauthorized: invalid api key")
        error.__class__.__name__ = "HTTPStatusError"
        reply, _usage, err, calls = self._call([error, "ok"])
        self.assertIsNone(reply)
        self.assertIn("HTTPStatusError", err)
        self.assertEqual(calls, 1)  # 非暂态不重连

    def test_internal_error_5xx_retried(self):
        # 内部错误（上游 5xx）也是暂态——同策略重连（用户定稿）
        error = _FakeHttpxError("Server error '500 Internal Server Error'")
        error.__class__.__name__ = "HTTPStatusError"
        reply, _usage, err, calls = self._call([error, "ok"])
        self.assertEqual(err, None)
        self.assertEqual(reply, "ok")
        self.assertEqual(calls, 2)

    def test_internal_error_429_retried(self):
        error = _FakeHttpxError("429 rate limit exceeded, retry later")
        error.__class__.__name__ = "HTTPStatusError"
        reply, _usage, err, calls = self._call([error, "fine"])
        self.assertEqual(err, None)
        self.assertEqual(calls, 2)

    def test_wall_clock_guard_abandons_after_budget(self):
        # 总进展护栏：累计无进展超预算（1h）即放弃，不再等下一轮
        error = _FakeHttpxError("reset")
        error.__class__.__name__ = "ReadError"
        # 单次失败耗时 950s 的极端场景：3 轮后累计 ~2850s，第 4 轮前
        # elapsed(2850)+60 >= 3600 触发护栏放弃（远早于跑满 5 次）
        timings = iter([950, 950, 950, 950, 950])

        def fake_sleep(seconds):
            pass

        fake_clock = {"now": 0.0}

        def fake_chat_completion(db, **_kwargs):
            fake_clock["now"] += next(timings)
            raise error

        import app.services.agent.llm_client as lc

        with mock.patch.object(lc, "chat_completion", fake_chat_completion), \
                mock.patch("time.sleep", fake_sleep), \
                mock.patch("time.monotonic", lambda: fake_clock["now"]):
            reply, _usage, err = lc.chat_completion_with_retry(
                db=None, config=mock.Mock(),
                messages=[{"role": "user", "content": "hi"}],
                temperature=0.2, max_tokens=100, purpose="test",
            )
        self.assertIsNone(reply)
        self.assertIn("no progress", err)
        self.assertIn("budget", err)

    def test_run_s2_uses_reconnect_path(self):
        # S2 网络错误应重连而非直接失败
        error = _FakeHttpxError("reset")
        error.__class__.__name__ = "ReadError"
        responses = iter([error, '{"script": "return df", "description": "demo"}'])

        def fake_chat_completion(db, **kwargs):
            outcome = next(responses)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome, {}, None

        with mock.patch.object(llm_client, "chat_completion", fake_chat_completion), _patch_sleep():
            script, err, _usage = llm_client.run_s2(
                db=None, config=mock.Mock(), brief="b", columns=[{"name": "c", "dtype": "float64"}],
                leakage_suspects=[], error_history=[], meta_hint=False, guidance=None,
            )
        self.assertIsNone(err)


def _conn_reset():
    error = _FakeHttpxError("reset")
    error.__class__.__name__ = "ReadError"
    while True:
        yield error


if __name__ == "__main__":
    unittest.main()
