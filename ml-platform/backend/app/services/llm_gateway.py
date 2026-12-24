"""LLM gateway service (AutoML Agent plan, Tasks A1.2/A1.3).

Single access point for large-language-model calls: profile resolution,
SSRF-hardened URL validation (spec v0.9 §14.1/§17.1), masked reads,
connectivity probing, egress audit and env-variable bootstrap of the built-in
default profile. All consumer call sites must resolve endpoints through this
module — request-level endpoint overrides were removed (§14.1 收口).
"""

from __future__ import annotations

import ipaddress
import json
import logging
import threading
import time
import urllib.parse
from contextlib import contextmanager
from dataclasses import dataclass
from types import SimpleNamespace
from uuid import UUID

import httpx
import logging
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.models.llm_profile import LLMProfile
from app.services.agent_action_audit import audited_llm_call
from app.services.llm_profile_crypto import (
    LLMCredentialError,
    decrypt_llm_api_key,
    encrypt_llm_api_key,
)

logger = logging.getLogger(__name__)

# 模块级共享 HTTP 客户端：连接池复用，避免每次调用重新建立 TCP/TLS。
# 每次请求仍带各自的超时参数（timeout=...），不改任何超时语义。
_HTTP_CLIENT = httpx.Client(
    limits=httpx.Limits(max_keepalive_connections=20, max_connections=100),
)

_CLIENT_LOCK = threading.Lock()


def reset_http_client() -> None:
    """关闭并重建共享出网 client（celery prefork 子进程初始化时调用）。

    httpx.Client 不是 fork 安全的：MainProcess 建立的连接池被 fork 出的
    worker 子进程继承后，父子进程共用同一批底层 socket，请求会静默返回
    空响应/卡死（2026-11-23 KG 深度抽取全量 empty_completion 实证）。
    子进程初始化时强制重建连接池即可根治。
    """
    global _HTTP_CLIENT
    with _CLIENT_LOCK:
        try:
            _HTTP_CLIENT.close()
        except Exception:  # noqa: BLE001
            pass
        _HTTP_CLIENT = httpx.Client(
            limits=httpx.Limits(max_keepalive_connections=20, max_connections=100),
        )

# 流式调用并发上限：多个长流式 SSE 下载（每个持续数分钟、数 MB）同时在
# 途时互相挤占出网带宽，单连接被摊薄成涓流直至断流（2026-11-17 实测：
# 并行任务完成、带宽释放后，原本断流的任务立刻恢复）。信号量把同时在途
# 的流式调用封顶（默认 2，env 兜底+平台「大模型管理」页运行时可调），其余
# 在门上排队等待——每个调用独占带宽快速完成，排队的由调用方的重连/预算
# 机制管理。容量可动态调整（BoundedSemaphore 不支持改容量 → 自实现条件变量门；
# 多进程（backend/worker）各自持门，每次流式调用前从 PlatformOption 刷新）。
import os as _os
import threading as _threading

LLM_STREAM_CONCURRENCY = int(_os.environ.get("LLM_STREAM_CONCURRENCY", "2"))
# 平台选项键（系统管理→大模型管理 页写入；未设置时用 env 兜底值）
LLM_STREAM_CONCURRENCY_OPTION_KEY = "llm_stream_concurrency"
STREAM_CONCURRENCY_MIN = 1
STREAM_CONCURRENCY_MAX = 16


class _StreamGate:
    """容量可动态调整的流式并发门。set_capacity 只改上限，不干预在途调用
    （已持门的继续用完；调小后新调用按新上限排队）。"""

    def __init__(self, capacity: int):
        self._cond = _threading.Condition()
        self._in_flight = 0
        self._capacity = max(1, int(capacity))

    @property
    def capacity(self) -> int:
        return self._capacity

    def set_capacity(self, value: int) -> None:
        value = max(STREAM_CONCURRENCY_MIN, min(STREAM_CONCURRENCY_MAX, int(value)))
        with self._cond:
            self._capacity = value
            self._cond.notify_all()

    def acquire(self) -> None:
        with self._cond:
            while self._in_flight >= self._capacity:
                self._cond.wait()
            self._in_flight += 1

    def release(self) -> None:
        with self._cond:
            self._in_flight = max(0, self._in_flight - 1)
            self._cond.notify_all()


_STREAM_GATE = _StreamGate(LLM_STREAM_CONCURRENCY)


def refresh_stream_gate(db) -> int:
    """从平台选项刷新流式并发容量（多进程各自生效：每个进程的下一次流式
    调用都会读到最新值）。读取/校验失败静默保持当前容量。返回当前容量。"""
    try:
        from app.models.platform_option import get_option

        stored = get_option(db, LLM_STREAM_CONCURRENCY_OPTION_KEY)
        if stored is not None:
            _STREAM_GATE.set_capacity(int(stored))
    except Exception:  # noqa: BLE001 - 配置读取失败不影响调用主链路
        pass
    return _STREAM_GATE.capacity


@contextmanager
def _stream_slot():
    """流式调用槽位：acquire/release 包裹整个 SSE 读取期。排队中的调用由
    各自调用方的重连/预算机制管理（门本身无限等待）。"""
    _STREAM_GATE.acquire()
    try:
        yield
    finally:
        _STREAM_GATE.release()

# 推理型思考余量系数（自动预算隔离，零配置）：请求体 max_tokens 按此倍数
# 放大——思考与正文共享上游生成预算，推理型模型的思考通常 2-4 倍于正文
# 长度；不放大则思考吃光预算、正文空/截断（deepseek-flash S1 实测根因）。
# 非推理型模型生成完自然停，多给的余量无副作用。
REASONING_TOKEN_HEADROOM = 4

# DeepSeek Files API 的 PDF 引用缓存：内容哈希 → file_id（不设过期=永久
# 有效），容量上限后淘汰最旧——避免同一 PDF 反复上传解析（解析同步耗时
# 可达分钟级）。
_DEEPSEEK_FILE_CACHE: dict[str, str] = {}
_DEEPSEEK_FILE_CACHE_LIMIT = 128


def _upload_pdf_to_deepseek_files(pdf_bytes: bytes, api_key: str) -> str | None:
    """把 PDF 上传到 DeepSeek Files API（rich_layout_recognition：文字+图表
    一起交给模型），返回 file_id；失败返回 None（调用方降级为不发送）。"""
    import hashlib
    import time as _time

    digest = hashlib.sha256(pdf_bytes).hexdigest()
    cached = _DEEPSEEK_FILE_CACHE.get(digest)
    if cached:
        return cached
    try:
        files = {"file": ("document.pdf", pdf_bytes, "application/pdf")}
        data = [("purpose", "rich_layout_recognition")]  # purpose 必须在 file 之前
        response = _HTTP_CLIENT.post(
            "https://api.deepseek.com/files",
            headers={"Authorization": f"Bearer {api_key}"},
            data=data,
            files=files,
            timeout=150.0,
        )
        if response.status_code != 200:
            logger.warning(
                "deepseek files upload failed: %s %s",
                response.status_code,
                response.text[:200],
            )
            return None
        file_id = str(response.json().get("id") or "")
        if not file_id:
            return None
        if len(_DEEPSEEK_FILE_CACHE) >= _DEEPSEEK_FILE_CACHE_LIMIT:
            _DEEPSEEK_FILE_CACHE.clear()  # 简单容量保护（进程级缓存，可重建）
        _DEEPSEEK_FILE_CACHE[digest] = file_id
        return file_id
    except Exception:  # noqa: BLE001 - 上传失败降级，不阻断对话
        logger.warning("deepseek files upload error", exc_info=True)
        return None


def _convert_pdf_attachments_for_deepseek(messages: list[dict], api_key: str) -> list[dict]:
    """把消息中 document_url 形态的 PDF 块（data:application/pdf;base64）
    转换为 DeepSeek file 内容块（file_id 引用）；其余块原样保留。"""
    import base64 as _base64
    import hashlib as _hashlib

    converted: list[dict] = []
    changed = False
    for message in messages:
        content = message.get("content")
        if not isinstance(content, list) or not any(
            isinstance(block, dict) and block.get("type") == "document_url"
            for block in content
        ):
            converted.append(message)
            continue
        new_blocks: list[dict] = []
        for block in content:
            if not isinstance(block, dict):
                new_blocks.append(block)
                continue
            url = (block.get("document_url") or {}).get("url") or ""
            if block.get("type") == "document_url" and url.startswith("data:application/pdf;base64,"):
                pdf_bytes = _base64.b64decode(url.split(",", 1)[1])
                digest = _hashlib.sha256(pdf_bytes).hexdigest()
                file_id = _DEEPSEEK_FILE_CACHE.get(digest)
                if not file_id:
                    file_id = _upload_pdf_to_deepseek_files(pdf_bytes, api_key)
                if file_id:
                    new_blocks.append({"type": "file", "file_id": file_id})
                    changed = True
                else:
                    logger.warning("deepseek pdf attachment dropped: upload failed")
            else:
                new_blocks.append(block)
        converted.append({**message, "content": new_blocks})
    if changed:
        logger.info("deepseek pdf attachments converted to file blocks")
    return converted

# 流卡死看门狗：首个增量（正文/思考）到达后，超过该秒数无新数据即判上游流
# 卡死、立即断开交给重连。健康流的增量间隔是亚秒级；此前只能干等整段读
# 超时（智能体阶段 240s）+ 重连间隔 60s，单次卡死白丢约 5 分钟（2026-11-10
# 实测出网链路不稳时段 S1 连卡 3 次、S2 一次尝试耗尽 5 次重连）。首字之前的
# 静默（推理型隐藏思考、私有部署长 prefill）仍由读超时兜底，不受影响。
STREAM_STALL_SECONDS = 60

# 单次流式尝试总时长上限：防上游「涓流」（连接存活、持续掉字节但生成极慢）
# 无限占用——涓流不触发断流看门狗也不触发读超时。正常生成 ≤5 分钟（压缩
# 输出 + max_tokens 3000），10 分钟上限只拦病态慢的尝试，超时即断开走重连。
STREAM_ATTEMPT_WALL_SECONDS = 600


class LLMStreamStalled(httpx.ReadTimeout):
    """流中途卡死（已开始出字后长时间无新数据）——归为传输层超时，走重连。"""


class LLMStreamOverran(httpx.ReadTimeout):
    """单次流式尝试超过总时长上限（含涓流形态）——归为传输层超时，走重连。"""


class _StallGuardedLines:
    """逐行读取 SSE；``armed`` 置位（首个增量到达）后按 stall_seconds 看门，
    整体受 wall_seconds 总时长约束。阻塞读放在后台线程，消费方按超时取行：
    卡死/超时即抛 LLMStreamStalled/LLMStreamOverran，由外层 stream 上下文关闭
    连接；后台线程最迟随该连接的读超时退出。"""

    def __init__(self, response, stall_seconds: float,
                 wall_seconds: float | None = None):
        import time as _time

        self._response = response
        self._stall_seconds = stall_seconds
        self._wall_seconds = wall_seconds
        self._monotonic = _time.monotonic
        self.armed = False

    def __iter__(self):
        import queue
        import threading
        import time

        lines: queue.Queue = queue.Queue()
        end = object()

        def pump() -> None:
            try:
                for line in self._response.iter_lines():
                    lines.put(line)
            except Exception as error:  # noqa: BLE001 - 交给消费方原样抛出
                lines.put(error)
            finally:
                lines.put(end)

        threading.Thread(target=pump, daemon=True, name="llm-stream-pump").start()
        deadline = (
            time.monotonic() + self._wall_seconds
            if self._wall_seconds else None
        )
        while True:
            timeout = self._stall_seconds if self.armed else None
            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise LLMStreamOverran(
                        f"stream attempt exceeded {self._wall_seconds:.0f}s wall "
                        "limit (slow trickle upstream)"
                    )
                timeout = remaining if timeout is None else min(timeout, remaining)
            try:
                item = lines.get(timeout=timeout)
            except queue.Empty:
                # timeout 是 stall 与墙限剩余时间的较小者：墙限先到必须报
                # Overran（涓流形态的兜底路径），不能误报成 Stalled。
                if (
                    deadline is not None
                    and self._monotonic() >= deadline
                ):
                    raise LLMStreamOverran(
                        f"stream attempt exceeded {self._wall_seconds:.0f}s wall "
                        "limit (slow trickle upstream)"
                    ) from None
                raise LLMStreamStalled(
                    f"upstream stream stalled: no data for {self._stall_seconds:.0f}s "
                    "after output began"
                ) from None
            if item is end:
                return
            if isinstance(item, Exception):
                raise item
            yield item


class LLMProfileNotFoundError(LookupError):
    """Explicit profile_id does not resolve to an existing profile.

    ``code`` 区分子类语义：LLM_PROFILE_NOT_FOUND（不存在）/
    LLM_PROFILE_DISABLED（存在但已停用——启用开关的服务端兜底）。"""

    def __init__(self, code: str = "LLM_PROFILE_NOT_FOUND") -> None:
        super().__init__(code)
        self.code = code


def llm_base_url(api_url: str) -> str:
    """剥掉已知协议后缀，存库/展示用裸 base（对齐 ZCode 模型设置习惯：
    Base URL 存 https://api.deepseek.com/anthropic，协议路径调用时内部拼接）。
    无已知后缀则原样返回（含去尾斜杠）。"""
    url = (api_url or "").strip()
    if not url:
        return url
    base = url.rstrip("/")
    for suffix in ("/v1/messages", "/chat/completions", "/responses"):
        if base.endswith(suffix):
            return base[: -len(suffix)]
    return base


def normalize_llm_endpoint(api_url: str, provider: str) -> str:
    """按 API 格式补全端点后缀（调用时内部拼接）：裸 base 与完整端点都接受，
    返回可直接 POST 的完整端点。已带任一已知后缀则原样返回（换格式时避免
    把旧完整端点二次加尾巴）。"""
    url = (api_url or "").strip()
    if not url:
        return url
    base = url.rstrip("/")
    suffixes = {
        "anthropic": "/v1/messages",
        "openai_compatible": "/chat/completions",
        "responses": "/responses",
    }
    if any(base.endswith(known) for known in suffixes.values()):
        return url
    suffix = suffixes.get(provider)
    if not suffix:
        return url
    return base + suffix


def _env_fallback_config() -> GatewayLLMConfig:
    return GatewayLLMConfig(
        api_url=settings.llm_api_url,
        api_key=settings.llm_api_key,
        model_id=settings.llm_model,
        temperature=None,
        timeout_seconds=60,
        profile_id=None,
        profile_name="env",
    )


@dataclass(frozen=True)
class GatewayLLMConfig:
    """Resolved endpoint configuration handed to consumers."""

    api_url: str
    api_key: str
    model_id: str
    temperature: float | None
    timeout_seconds: int
    profile_id: str | None
    profile_name: str
    # API 格式（openai_compatible=Chat Completions / responses / anthropic）；
    # 默认值保证既有构造点（测试/env fallback）行为不变。
    provider: str = "openai_compatible"
    # ZCode 风格模型配置（上下文窗口/最大输出/推理等级与映射等）；可空
    model_config: dict | None = None
    # 「最大输出 Token」（编辑模型配置）——调用方未显式指定 max_tokens 时
    # 网关用它作为请求输出预算（此前只存档案从未消费，实测缺口）
    max_tokens: int | None = None


def resolve_profile(
    db: Session, *, profile_id: str | None = None, purpose: str = "chat"
) -> GatewayLLMConfig:
    """Resolve a profile (explicit id → default → env fallback).

    The env fallback keeps deployments without any profile working; once the
    first profile exists, env settings no longer participate in resolution.
    """
    profile: LLMProfile | None = None
    if profile_id:
        try:
            pid = UUID(str(profile_id))
        except (TypeError, ValueError) as error:
            raise LLMProfileNotFoundError("LLM_PROFILE_NOT_FOUND") from error
        profile = db.get(LLMProfile, pid)
        if profile is None:
            raise LLMProfileNotFoundError("LLM_PROFILE_NOT_FOUND")
        # 停用的档案不可用（启用开关的服务端兜底）：显式指定已停用档案时
        # 拒绝——前端下拉过滤是第一层，这里保证绕过前端也无法调用。
        if profile.enabled is False:
            raise LLMProfileNotFoundError("LLM_PROFILE_DISABLED")
    else:
        # 默认解析只取启用档案：默认优先，无默认则取最老的启用档案
        # （默认档案被停用时不至于无 LLM 可用；全停 → env fallback）
        profile = (
            db.query(LLMProfile)
            .filter(LLMProfile.enabled.is_not(False))
            .order_by(LLMProfile.is_default.desc(), LLMProfile.created_at.asc())
            .first()
        )
    if profile is None:
        return _env_fallback_config()
    try:
        api_key = profile_api_key(profile)
    except LLMCredentialError:
        # Profile keys are unreadable without the master key (LLM_MASTER_KEY
        # unset or rotated): degrade to env fallback instead of crashing every
        # consumer surface. Production startup validates the key separately.
        return _env_fallback_config()
    return GatewayLLMConfig(
        api_url=normalize_llm_endpoint(profile.api_url, profile.provider or "openai_compatible"),
        api_key=api_key,
        model_id=profile.model_id,
        temperature=profile.temperature,
        timeout_seconds=profile.timeout_seconds or 60,
        profile_id=str(profile.id),
        profile_name=profile.name,
        provider=profile.provider or "openai_compatible",
        model_config=getattr(profile, "model_config_json", None),
        max_tokens=profile.max_tokens,
    )


def _data_url_parts(url: str) -> tuple[str, str] | None:
    """data:image/png;base64,xxxx → (media_type, base64)；非图像 data URL 返回 None。"""
    if not url.startswith("data:"):
        return None
    header, _, data = url.partition(",")
    media_type = header[5:].split(";", 1)[0]
    if not media_type.startswith("image/") or not data:
        return None
    return media_type, data


def _anthropic_content(content) -> str | list:
    """OpenAI 多模态 content 数组 → anthropic content 块（text/image/pdf）。"""
    if not isinstance(content, list):
        return content or ""
    blocks = []
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text":
            blocks.append({"type": "text", "text": block.get("text") or ""})
        elif block.get("type") == "image_url":
            parts = _data_url_parts((block.get("image_url") or {}).get("url") or "")
            if parts:
                blocks.append({
                    "type": "image",
                    "source": {"type": "base64", "media_type": parts[0], "data": parts[1]},
                })
        elif block.get("type") == "document_url":
            # PDF 附件（前端 document_url 形态 data:application/pdf;base64,...）
            # → anthropic 官方 document 块（PDF 输入；openai 系无此块，由
            #   上传侧按所选模型 provider 过滤，不造假发送）
            url = (block.get("document_url") or {}).get("url") or ""
            if url.startswith("data:application/pdf;base64,"):
                blocks.append({
                    "type": "document",
                    "source": {
                        "type": "base64",
                        "media_type": "application/pdf",
                        "data": url.split(",", 1)[1],
                    },
                })
    return blocks or ""


def _responses_content(content) -> str | list:
    """OpenAI 多模态 content 数组 → Responses 协议 input 块（input_text/input_image）。"""
    if not isinstance(content, list):
        return content or ""
    parts = []
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text":
            parts.append({"type": "input_text", "text": block.get("text") or ""})
        elif block.get("type") == "image_url":
            url = (block.get("image_url") or {}).get("url") or ""
            if url.startswith("data:image/"):
                parts.append({"type": "input_image", "image_url": url})
    return parts or ""


def _content_chars(content) -> int:
    """payload 大小审计：content 数组按块内文本/图像 data 长度累计。"""
    if isinstance(content, list):
        total = 0
        for block in content:
            if isinstance(block, dict):
                if block.get("type") == "text":
                    total += len(block.get("text") or "")
                else:
                    total += len(str((block.get("image_url") or {}).get("url") or ""))
        return total
    return len(content or "")


def _system_message_supported(config) -> bool:
    """模型是否支持对话中系统消息（「编辑模型配置」的模型能力勾选）。

    capabilities 缺省（旧档案）= 支持（保持历史行为不回归）；显式给出
    capabilities 数组时以是否含 system_message 为准——文档能力为空的
    模型（如智谱）不带 system 角色，系统提示词降级并入首条用户消息。"""
    model_cfg = getattr(config, "model_config", None) or {}
    capabilities = model_cfg.get("capabilities")
    if not isinstance(capabilities, list):
        return True
    return "system_message" in capabilities


def _strip_system_messages(messages: list[dict]) -> list[dict]:
    """把 system 消息从对话中移除，内容并入第一条用户消息（保功能不保角色）。

    纯文本 content 直接前缀拼接；多模态 content 数组拼进首个 text 块
    （无 text 块则新建）。无 system 或无用户消息时原样返回。"""
    system_parts = [
        str(message.get("content") or "")
        for message in messages
        if message.get("role") == "system" and isinstance(message.get("content"), str)
    ]
    if not system_parts:
        return messages
    prefix = "[System]\n" + "\n\n".join(part for part in system_parts if part) + "\n\n"
    rest: list[dict] = []
    injected = False
    for message in messages:
        if message.get("role") == "system":
            continue
        if not injected and message.get("role") == "user":
            content = message.get("content")
            if isinstance(content, str):
                message = {**message, "content": prefix + content}
            elif isinstance(content, list):
                blocks = list(content)
                text_index = next(
                    (i for i, block in enumerate(blocks)
                     if isinstance(block, dict) and block.get("type") == "text"),
                    None,
                )
                if text_index is None:
                    blocks.insert(0, {"type": "text", "text": prefix})
                else:
                    blocks[text_index] = {
                        **blocks[text_index],
                        "text": prefix + str(blocks[text_index].get("text") or ""),
                    }
                message = {**message, "content": blocks}
            injected = True
        rest.append(message)
    return rest if injected else messages


def _build_llm_request(
    config, messages: list[dict], temperature: float, max_tokens: int,
    thinking_level: str | None = None, response_json: bool = False,
    web_search: bool | None = None,
) -> tuple[str, dict, dict]:
    """按 API 格式构造请求（url/headers/body）。三格式均走 SSE 流式。

    - openai_compatible：POST {url}/chat/completions（用户填完整端点）
    - responses：POST {url}/responses（OpenAI Responses 协议）
    - anthropic：POST {url}/v1/messages（x-api-key + anthropic-version）
    thinking_level 按格式映射：anthropic → thinking.budget_tokens；responses →
    reasoning.effort；chat completions 无标准参数则忽略（不造假）。模型配置
    （model_config_json.reasoning_mapping）存在时优先按映射表达式求值并合并
    进请求体——映射来自「编辑模型配置」弹窗，与模型能力绑定。
    多模态 content 数组（附件图片）按 provider 映射：openai 原样透传、
    anthropic → image/base64 块、responses → input_image 块；system 恒为纯文本。
    模型能力「对话中系统消息」（capabilities.system_message）：未勾选的模型
    不发 system 角色——系统提示词降级并入首条用户消息（capabilities 缺省的
    旧档案视为支持，行为不回归）。
    """
    if not _system_message_supported(config):
        messages = _strip_system_messages(messages)
    provider = config.provider or "openai_compatible"
    model_cfg = getattr(config, "model_config", None) or {}
    reasoning_mapping = model_cfg.get("reasoning_mapping")
    mapped_params = (
        apply_reasoning_mapping(reasoning_mapping, thinking_level)
        if thinking_level else None
    )
    # 模型能力（「编辑模型配置」勾选，缺省=无）：
    # - web_search「原生联网搜索」：anthropic/responses 注入官方 server
    #   tool（模型按需触发搜索）；chat completions 无统一标准不注入（不造假）
    # - structured_output「结构化输出」+ response_json 调用标志：openai 系
    #   格式注入 response_format json_object（智能体 JSON 合同调用启用）
    capabilities = model_cfg.get("capabilities") if isinstance(model_cfg.get("capabilities"), list) else []
    # web_search 三态：None=按档案 capabilities（默认，调用方不传时行为不变）；
    # True=强制注入；False=强制不注入（KG 深度抽取等结构化批任务——注入联网
    # 工具会让模型行为飘忽/输出空，2026-11-23 实测）。仅 anthropic/responses
    # 格式有官方 server tool，其余格式不注入。
    if web_search is False:
        wants_web_search = False
    elif web_search is True:
        wants_web_search = provider in ("anthropic", "responses")
    else:
        wants_web_search = (
            "web_search" in capabilities and provider in ("anthropic", "responses")
        )
    wants_json = response_json and "structured_output" in capabilities and provider in ("openai_compatible", "responses")
    if provider == "anthropic":
        system_text = "\n\n".join(
            message.get("content") or ""
            for message in messages
            if message.get("role") == "system" and isinstance(message.get("content"), str)
        )
        chat_messages = [
            {"role": message["role"], "content": _anthropic_content(message.get("content"))}
            for message in messages
            if message.get("role") != "system"
        ]
        headers = {"anthropic-version": "2023-06-01"}
        if config.api_key:
            headers["x-api-key"] = config.api_key
        body = {
            "model": config.model_id,
            "messages": chat_messages,
            "max_tokens": max_tokens or 4096,  # Anthropic 必填
            "stream": True,
        }
        if system_text:
            body["system"] = system_text
        if temperature is not None:
            body["temperature"] = temperature
        if thinking_level in ("low", "medium", "high"):
            body["thinking"] = {
                "type": "enabled",
                "budget_tokens": {"low": 4096, "medium": 8192, "high": 16384}[thinking_level],
            }
        if mapped_params:
            body.update(mapped_params)
        if wants_web_search:
            body["tools"] = [{"type": "web_search_20250305", "name": "web_search"}]
        return config.api_url, headers, body
    if provider == "responses":
        headers = (
            {"Authorization": f"Bearer {config.api_key}"} if config.api_key else {}
        )
        body = {
            "model": config.model_id,
            "input": [
                {"role": message.get("role") or "user", "content": _responses_content(message.get("content"))}
                for message in messages
            ],
            "stream": True,
        }
        if temperature is not None:
            body["temperature"] = temperature
        if max_tokens:
            body["max_output_tokens"] = max_tokens
        if thinking_level in ("low", "medium", "high"):
            body["reasoning"] = {"effort": thinking_level}
        if mapped_params:
            body.update(mapped_params)
        if wants_web_search:
            body["tools"] = [{"type": "web_search_preview"}]
        if wants_json:
            body["text"] = {"format": {"type": "json_object"}}
        return config.api_url, headers, body
    # 默认：Chat Completions（存量路径行为不变）
    headers = (
        {"Authorization": f"Bearer {config.api_key}"} if config.api_key else {}
    )
    # PDF 附件（document_url 块）→ DeepSeek Files API 上传解析 → file 内容块
    # 引用（官方三协议均支持；此前 openai 系直接不发送，用户上传的 PDF 对
    # OpenAI 协议档案静默失效）。仅 DeepSeek 端点适用；上传同步完成解析
    # （官方：解析期间不发送数据，120s 超时），按内容哈希缓存 file_id
    # （不设过期=永久有效）避免重复上传；失败降级为不发送该块。
    if provider == "openai_compatible" and "deepseek" in (config.api_url or "").lower():
        messages = _convert_pdf_attachments_for_deepseek(messages, config.api_key)
    body = {
        "model": config.model_id,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if wants_json:
        body["response_format"] = {"type": "json_object"}
    # 「原生联网搜索」（2026-11-17 文档核对补接）：DeepSeek Chat Completions
    # 已支持官方扩展工具 deepseek_web_search（服务端执行搜索，工具调用结果
    # 以 deltas 内嵌返回，无需客户端回传）——模型能力勾选「联网搜索」且
    # 档案指向 DeepSeek 时注入。此前该开关仅对 anthropic/responses 生效，
    # DeepSeek 主力 openai_compatible 档案勾了等于没勾（缺口实测确认）。
    if (
        wants_web_search
        and provider == "openai_compatible"
        and "deepseek" in (config.api_url or "").lower()
    ):
        body["tools"] = [{"type": "deepseek_web_search"}]
    return config.api_url, headers, body


def _parse_llm_stream_event(provider: str, event: dict) -> tuple[str | None, dict | None, str | None]:
    """从 SSE 事件里解出 (文本增量, usage, 思考增量)。三格式增量位置不同：
    - chat completions: choices[0].delta.content / 思考 delta.reasoning_content
      （DeepSeek 系推理模型的思考通道；正文预算隔离的关键——思考不计入
      调用方 max_tokens 语义，收集后随响应返回供留档）
    - responses: type=response.output_text.delta → delta；思考
      response.reasoning_summary_text.delta
    - anthropic: type=content_block_delta → delta.text；思考块
      content_block_delta.delta.thinking
    """
    if provider == "anthropic":
        if event.get("type") == "content_block_delta":
            block_delta = event.get("delta") or {}
            delta = block_delta.get("text")
            thinking = block_delta.get("thinking")
            if delta:
                return (delta, None, None)
            if thinking:
                return (None, None, thinking)
            return (None, None, None)
        if event.get("type") == "message_start":
            # 输入 token 只在 message_start（message.usage）给出；官方协议的
            # message_delta 只带累计 output_tokens——两段合并才是完整用量
            usage_event = (event.get("message") or {}).get("usage") or {}
            return None, {
                "prompt_tokens": usage_event.get("input_tokens"),
                "completion_tokens": usage_event.get("output_tokens"),
            }, None
        if event.get("type") == "message_delta":
            usage_event = event.get("usage") or {}
            return None, {
                "prompt_tokens": usage_event.get("input_tokens"),
                "completion_tokens": usage_event.get("output_tokens"),
            }, None
        return None, None, None
    if provider == "responses":
        if event.get("type") == "response.output_text.delta":
            delta = event.get("delta")
            return (delta, None, None) if delta else (None, None, None)
        if event.get("type") == "response.reasoning_summary_text.delta":
            thinking = event.get("delta")
            return (None, None, thinking) if thinking else (None, None, None)
        if event.get("type") == "response.completed":
            response = event.get("response") or {}
            usage_event = response.get("usage") or {}
            return None, {
                "prompt_tokens": usage_event.get("input_tokens"),
                "completion_tokens": usage_event.get("output_tokens"),
            }, None
        return None, None, None
    # Chat Completions
    choices = event.get("choices") or []
    delta = None
    reasoning = None
    if choices:
        message_delta = choices[0].get("delta") or {}
        delta = message_delta.get("content")
        reasoning = message_delta.get("reasoning_content") or message_delta.get("reasoning")
    if delta or reasoning or event.get("usage"):
        return (delta, event.get("usage"), reasoning)
    return (None, None, None)


def _provider_headers(provider: str, api_key: str | None) -> dict[str, str]:
    """按 API 格式选认证头：anthropic 用 x-api-key + anthropic-version
    （真机 DeepSeek anthropic 端点对 Bearer-only 探测回 404/401），其余 Bearer。"""
    if not api_key:
        return {}
    if provider == "anthropic":
        return {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
    return {"Authorization": f"Bearer {api_key}"}


def _mapping_skip_ws(text: str, pos: int) -> int:
    while pos < len(text) and text[pos] in " \t\r\n":
        pos += 1
    return pos


def _mapping_string(text: str, pos: int) -> tuple[str, int]:
    """解析单/双引号字符串（含 \\" 转义），返回 (值, 下一位置)。"""
    quote = text[pos]
    pos += 1
    out: list[str] = []
    while pos < len(text):
        char = text[pos]
        if char == "\\" and pos + 1 < len(text):
            out.append(text[pos + 1])
            pos += 2
            continue
        if char == quote:
            return "".join(out), pos + 1
        out.append(char)
        pos += 1
    raise ValueError("unterminated string")


def _mapping_skip_ws(text: str, pos: int) -> int:
    while pos < len(text) and text[pos] in " \t\r\n":
        pos += 1
    return pos


def _mapping_string(text: str, pos: int) -> tuple[str, int]:
    """解析单/双引号字符串（含反斜杠转义），返回 (值, 下一位置)。"""
    quote = text[pos]
    pos += 1
    out: list[str] = []
    while pos < len(text):
        char = text[pos]
        if char == "\\" and pos + 1 < len(text):
            out.append(text[pos + 1])
            pos += 2
            continue
        if char == quote:
            return "".join(out), pos + 1
        out.append(char)
        pos += 1
    raise ValueError("unterminated string")


def _mapping_level_atom(text: str, pos: int, level: str):
    """解析 reasoningLevel 原子：裸标识符（→ 等级名）或 ==/!= 字符串比较（→ 布尔）。"""
    probe = _mapping_skip_ws(text, pos)
    if text.startswith("==", probe):
        pos = _mapping_skip_ws(text, probe + 2)
        if pos >= len(text) or text[pos] not in "\"'":
            raise ValueError("comparison needs a string literal")
        literal, pos = _mapping_string(text, pos)
        return any(level == v for v in (literal, literal.lower(), literal.upper())), pos
    if text.startswith("!=", probe):
        pos = _mapping_skip_ws(text, probe + 2)
        if pos >= len(text) or text[pos] not in "\"'":
            raise ValueError("comparison needs a string literal")
        literal, pos = _mapping_string(text, pos)
        return not any(level == v for v in (literal, literal.lower(), literal.upper())), pos
    return level, pos


def _parse_mapping_value(text: str, pos: int, level: str):
    """递归下降解析映射值：JSON 子集 + 内嵌 reasoningLevel 三元/逻辑运算（不 eval）。

    支持：对象/数组/单双引号字符串/数字/true/false/null、裸 ``reasoningLevel``
    （→ 等级名）、``reasoningLevel ==/!= "x"``（→ 布尔）、``&&``/``||`` 逻辑
    （左结合短路）、``条件 ? 值 : 值`` 三元（右结合）。其余标识符一律拒绝——
    安全求值，不执行任意代码。返回 (值, 下一位置)；语法非法抛 ValueError。"""
    pos = _mapping_skip_ws(text, pos)
    if pos >= len(text):
        raise ValueError("unexpected end")
    char = text[pos]
    if char == "{":
        pos += 1
        obj: dict = {}
        pos = _mapping_skip_ws(text, pos)
        if pos < len(text) and text[pos] == "}":
            return obj, pos + 1
        while True:
            pos = _mapping_skip_ws(text, pos)
            if pos >= len(text) or text[pos] not in "\"'":
                raise ValueError("object key must be a string")
            key, pos = _mapping_string(text, pos)
            pos = _mapping_skip_ws(text, pos)
            if pos >= len(text) or text[pos] != ":":
                raise ValueError("expected ':'")
            value, pos = _parse_mapping_value(text, pos + 1, level)
            obj[key] = value
            pos = _mapping_skip_ws(text, pos)
            if pos < len(text) and text[pos] == ",":
                pos += 1
                continue
            if pos < len(text) and text[pos] == "}":
                return obj, pos + 1
            raise ValueError("expected ',' or '}'")
    if char == "[":
        pos += 1
        arr: list = []
        pos = _mapping_skip_ws(text, pos)
        if pos < len(text) and text[pos] == "]":
            return arr, pos + 1
        while True:
            value, pos = _parse_mapping_value(text, pos, level)
            arr.append(value)
            pos = _mapping_skip_ws(text, pos)
            if pos < len(text) and text[pos] == ",":
                pos += 1
                continue
            if pos < len(text) and text[pos] == "]":
                return arr, pos + 1
            raise ValueError("expected ',' or ']'")
    if char in "\"'":
        value, pos = _mapping_string(text, pos)
        return value, pos
    if char.isdigit() or char == "-":
        start = pos
        pos += 1
        while pos < len(text) and (text[pos].isdigit() or text[pos] in ".eE+-"):
            # 简易数字消费：指数/小数足够映射场景
            if text[pos] in "+-" and text[pos - 1] not in "eE":
                break
            pos += 1
        literal = text[start:pos]
        try:
            return (int(literal), pos) if literal.lstrip("-").isdigit() else (float(literal), pos)
        except ValueError as error:
            raise ValueError("bad number") from error
    # 标识符/布尔原子（reasoningLevel 比较、true/false/null），&&/|| 逻辑，三元
    if not char.isalpha():
        raise ValueError(f"unexpected char {char!r}")
    start = pos
    while pos < len(text) and (text[pos].isalnum() or text[pos] == "_"):
        pos += 1
    ident = text[start:pos]
    if ident in ("true", "false", "null"):
        value = {"true": True, "false": False, "null": None}[ident]
    elif ident == "reasoningLevel":
        value, pos = _mapping_level_atom(text, pos, level)
    else:
        raise ValueError(f"unknown identifier {ident!r}")
    # 逻辑连接（左结合短路）：&& / ||
    while True:
        probe = _mapping_skip_ws(text, pos)
        if text.startswith("&&", probe):
            pos = _mapping_skip_ws(text, probe + 2)
            right, pos = _mapping_level_compare_operand(text, pos, level)
            value = bool(value) and bool(right)
            continue
        if text.startswith("||", probe):
            pos = _mapping_skip_ws(text, probe + 2)
            right, pos = _mapping_level_compare_operand(text, pos, level)
            value = bool(value) or bool(right)
            continue
        break
    # 三元（右结合）：cond ? A : B
    probe = _mapping_skip_ws(text, pos)
    if text.startswith("?", probe):
        branch_true, pos2 = _parse_mapping_value(text, probe + 1, level)
        pos2 = _mapping_skip_ws(text, pos2)
        if pos2 >= len(text) or text[pos2] != ":":
            raise ValueError("ternary needs ':'")
        branch_false, pos = _parse_mapping_value(text, pos2 + 1, level)
        return (branch_true if value else branch_false), pos
    return value, pos


def _mapping_level_compare_operand(text: str, pos: int, level: str):
    """&&/|| 的右侧操作数：reasoningLevel 比较/bool 字面量（不支持嵌套对象）。"""
    pos = _mapping_skip_ws(text, pos)
    if pos >= len(text):
        raise ValueError("unexpected end")
    if not text[pos].isalpha():
        raise ValueError("logical operand must be an identifier")
    start = pos
    while pos < len(text) and (text[pos].isalnum() or text[pos] == "_"):
        pos += 1
    ident = text[start:pos]
    if ident in ("true", "false"):
        return (ident == "true"), pos
    if ident == "reasoningLevel":
        return _mapping_level_atom(text, pos, level)
    raise ValueError(f"unknown identifier {ident!r}")


def apply_reasoning_mapping(mapping: str | None, level: str | None) -> dict | None:
    """按映射表达式求出该推理等级的请求参数（不执行任意代码）。

    支持两种形态（供应商文档原样粘贴即可用）：
    1. 顶层三元链（平台前端生成）：``reasoningLevel == "low" ? {json} : {...}``
       ——按等值比较定位分支，取其后第一个配平 JSON 对象；
    2. 对象内嵌三元/裸等级/纯 JSON（各供应商文档形态）：
       ``{"thinking": {"type": reasoningLevel == "enabled" ? "enabled" : "disabled"}}``、
       ``{"output_config": {"effort": reasoningLevel}}``、``{"enable_thinking": true}``
       ——递归下降安全求值（不 eval，未知标识符拒绝）。
    无映射返回 None；有映射但解析失败/等级无匹配分支返回 {}（不造假参数）。"""
    if not mapping or not level:
        return None
    level_variants = (level, level.lower(), level.upper())
    for variant in level_variants:
        marker = f'reasoningLevel == "{variant}"'
        position = mapping.find(marker)
        while position != -1:
            question = mapping.find("?", position + len(marker))
            if question == -1:
                break
            open_brace = mapping.find("{", question + 1)
            if open_brace == -1:
                break
            depth = 0
            end = open_brace
            in_string = False
            escape = False
            for index in range(open_brace, len(mapping)):
                char = mapping[index]
                if escape:
                    escape = False
                elif char == "\\" and in_string:
                    escape = True
                elif char == '"':
                    in_string = not in_string
                elif not in_string:
                    if char == "{":
                        depth += 1
                    elif char == "}":
                        depth -= 1
                        if depth == 0:
                            end = index + 1
                            break
            import json as _json

            try:
                return _json.loads(mapping[open_brace:end])
            except ValueError:
                position = mapping.find(marker, end)
                continue
    # 顶层三元链无匹配分支：尝试整段安全求值（对象内嵌三元/裸等级/纯 JSON）
    try:
        value, end_pos = _parse_mapping_value(mapping, 0, level)
        if isinstance(value, dict) and not mapping[end_pos:].strip():
            return value
    except ValueError:
        pass
    # 有映射但等级无匹配分支：按三元链兜底语义返回空参数（不造假）
    return {}


def list_upstream_models(
    api_url: str, api_key: str | None, provider: str
) -> list[str]:
    """拉上游模型列表（「获取」按钮的后端代理）。

    由聊天端点推导列表端点（/chat/completions→/models、/responses→/models、
    /v1/messages→/v1/models）。URL 先过 validate_llm_api_url 的 SSRF 校验
    （https-only、拒私网/环回）。仅 http/https。"""
    validate_llm_api_url(api_url)
    normalized = normalize_llm_endpoint(api_url, provider)
    stripped = normalized.rstrip("/")
    candidates: list[str] = []
    for suffix, list_path in (
        ("/chat/completions", "/models"),
        ("/responses", "/models"),
        ("/messages", "/models"),
    ):
        if stripped.endswith(suffix):
            candidates.append(stripped[: -len(suffix)] + list_path)
            break
    else:
        candidates.append(stripped + "/models")
    # 派生路径 404 时回退源站根 /models：部分供应商的兼容端点不含模型目录
    # （真机 DeepSeek：/anthropic/v1/models 404，原生 /models 存在）
    parts = api_url.split("/", 3)
    if len(parts) >= 3:
        origin = parts[0] + "//" + parts[2]
        if origin + "/models" not in candidates:
            candidates.append(origin + "/models")
    headers = _provider_headers(provider, api_key)
    response: httpx.Response | None = None
    for list_url in candidates:
        response = _HTTP_CLIENT.get(list_url, headers=headers, timeout=15)
        if response.status_code != 404:
            break
    if response is None:
        return []
    response.raise_for_status()
    data = response.json()
    if provider == "anthropic":
        items = data.get("data") or []
        return [str(item.get("id")) for item in items if item.get("id")]
    # OpenAI 系（chat completions / responses 同构）：{data: [{id}]}
    items = data.get("data") or []
    return [str(item.get("id")) for item in items if item.get("id")]


@audited_llm_call
def chat_completion(
    db: Session,
    *,
    config: GatewayLLMConfig,
    messages: list[dict],
    temperature: float | None = None,
    max_tokens: int | None = None,
    purpose: str = "chat",
    actor=None,
    request=None,
    timeout_floor: float | None = None,
    thinking_level: str | None = None,
    response_json: bool = False,
    stream: bool = True,
    web_search: bool | None = None,
) -> tuple[str | None, dict, str | None]:
    """Synchronous completion through the resolved config, with egress audit.

    Audit records destination metadata only — profile, purpose, model and
    payload size — never message content (spec v0.9 §17.1). Network failures
    propagate to the caller's existing error handling.

    ``timeout_floor`` raises the effective HTTP timeout for callers whose
    completions legitimately run long (the agent's S1/S2/S4 stages emit
    multi-thousand-token JSON and routinely exceed the 60s profile default
    tuned for chat).

    返回 ``(reply, usage, reasoning)``：reasoning 为推理型模型的思考文本
    （chat completions 的 reasoning_content / anthropic thinking 块 /
    responses reasoning_summary），非推理型为 None——自动探测，无需用户
    配置映射。max_tokens 自动加思考余量（REASONING_TOKEN_HEADROOM×）：
    思考与正文共享上游预算，调用方给的 max_tokens 语义是「正文字数」，
    推理型不放大必然挤占正文（实测空回复/截断根因）。
    """
    from app.services.platform_audit import PlatformAuditIntent, record_platform_event

    resolved_temperature = (
        temperature
        if temperature is not None
        else (config.temperature if config.temperature is not None else 0.7)
    )
    # 推理型思考余量（自动，零配置）：请求体 max_tokens 放大为正文预算×4
    # ——思考通常 2-4 倍于正文长度；非推理型多给的余量不产出额外正文
    # （生成完自然停），无副作用。REASONING_TOKEN_HEADROOM 见常量定义。
    # 调用方未显式指定时用档案「最大输出 Token」（此前只存档案从未消费），
    # 仍缺省 2000。
    max_tokens = max_tokens if max_tokens is not None else (config.max_tokens or 2000)
    requested_max_tokens = max_tokens
    amplified_max_tokens = (
        int(max_tokens) * REASONING_TOKEN_HEADROOM if max_tokens else max_tokens
    )
    effective_timeout = (
        max(config.timeout_seconds, timeout_floor)
        if timeout_floor is not None
        else config.timeout_seconds
    )
    payload_chars = sum(_content_chars(message.get("content")) for message in messages)
    started = time.perf_counter()
    # 流式接收（SSE）：非流式长生成在静默等待整个响应期会被网络中间设备
    # 按"空闲连接"掐断（实测 Errno 104 Connection reset，60-200s 静默窗口，
    # 短请求测试调用则完全正常——极具迷惑性）。流式让字节持续回流规避
    # 空闲超时；对调用方语义不变（仍是完整文本 + usage）。
    # 三种 API 格式共用同一流式框架：构造器/解析器按 provider 分派
    # （openai_compatible=Chat Completions / responses / anthropic）。
    url, headers, body = _build_llm_request(
        config, messages, resolved_temperature, amplified_max_tokens, thinking_level,
        response_json=response_json,
        web_search=web_search,
    )
    reply_parts: list[str] = []
    reasoning_parts: list[str] = []
    usage: dict = {}
    status_code: int = 0
    data: dict = {}
    # 非流式通道（stream=False）：一次性 POST 等完整 JSON。当网络出口对
    # SSE 流式连接干扰严重（200 头到达后 body 卡死，LLMStreamStalled 大面积
    # 出现——2026-11-23 KG 深度抽取实测）时，批处理类调用方（KG 深度抽取等）
    # 可传 stream=False 走本通道。非流式等待整响应，超时保底 240s（推理型
    # 思考+生成超过档案默认 60s）。三格式响应归一为 choices/usage 形态后
    # 复用下方既有审计与解析收尾。
    if not stream:
        body = {**body, "stream": False}
        nonstream_timeout = max(effective_timeout, 240)
    try:
        # 进入流式槽位前按平台选项刷新并发容量（多进程各自生效；主键查询
        # 微秒级，相对分钟级流式调用可忽略）
        refresh_stream_gate(db)
        if not stream:
            with _stream_slot():
                response = _HTTP_CLIENT.post(
                    url,
                    headers=headers,
                    json=body,
                    timeout=nonstream_timeout,
                )
                status_code = response.status_code
                if status_code != 200:
                    data = {"raw": response.text[:500]}
                else:
                    raw = response.json()
                    if config.provider == "anthropic":
                        blocks = raw.get("content") or []
                        content_text = "".join(
                            b.get("text", "") for b in blocks if b.get("type") == "text"
                        )
                        reasoning_text = "".join(
                            b.get("thinking", "") for b in blocks if b.get("type") == "thinking"
                        )
                        if not content_text and reasoning_text:
                            # 推理型模型（deepseek anthropic 实测）可能把最终答案
                            # 写进 thinking 且 text 块为空——用 thinking 全文兜底，
                            # 调用方的 JSON 解析自带裸 {...} 截取
                            content_text = reasoning_text
                        raw_usage = raw.get("usage") or {}
                        usage = {
                            "prompt_tokens": raw_usage.get("input_tokens"),
                            "completion_tokens": raw_usage.get("output_tokens"),
                        }
                        data = {
                            "choices": [{
                                "message": {
                                    "content": content_text,
                                    "reasoning_content": reasoning_text or None,
                                },
                            }],
                            "usage": usage,
                        }
                    elif config.provider == "responses":
                        output_text = raw.get("output_text") or ""
                        usage = raw.get("usage") or {}
                        data = {
                            "choices": [{"message": {"content": output_text}}],
                            "usage": usage,
                        }
                    else:
                        choice = (raw.get("choices") or [{}])[0]
                        message = choice.get("message") or {}
                        # 2026-12-23 修复：openai_compatible 非流式分支漏赋外层
                        # usage——返回恒空字典、审计缺 token 计数（含问答 API 与
                        # 所有 stream=False 消费方）
                        usage = raw.get("usage") or {}
                        data = {"choices": [{"message": message}], "usage": usage}
        else:
          with _stream_slot(), _HTTP_CLIENT.stream(
            "POST",
            url,
            headers=headers,
            json=body,
            timeout=effective_timeout,
        ) as response:
            status_code = response.status_code
            if status_code != 200:
                error_body = response.read().decode("utf-8", errors="replace")
                try:
                    data = json.loads(error_body)
                except ValueError:
                    data = {"raw": error_body[:500]}
            else:
                lines = _StallGuardedLines(
                    response, STREAM_STALL_SECONDS, STREAM_ATTEMPT_WALL_SECONDS
                )
                for line in lines:
                    if not line.startswith("data:") and not line.startswith("event:"):
                        continue
                    if line.startswith("event:"):
                        continue
                    chunk_text = line[len("data:"):].strip()
                    if not chunk_text or chunk_text == "[DONE]":
                        continue
                    try:
                        event = json.loads(chunk_text)
                    except ValueError:
                        continue
                    delta, event_usage, reasoning_delta = _parse_llm_stream_event(
                        config.provider, event
                    )
                    if delta or reasoning_delta:
                        lines.armed = True
                    if delta:
                        reply_parts.append(delta)
                    if reasoning_delta:
                        reasoning_parts.append(reasoning_delta)
                    if event_usage:
                        # 分段合并（Anthropic 输入在 message_start、输出在
                        # message_delta），后到的非空值覆盖先到的
                        usage.update({
                            key: value for key, value in event_usage.items()
                            if value is not None
                        })
    except httpx.HTTPError:
        # 传输层异常统一归一为非 200 形态，走下方既有的失败审计路径
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        changes = {
            "purpose": purpose,
            "model": config.model_id,
            "chars": payload_chars,
            "status_code": 0,
            "latency_ms": latency_ms,
        }
        if config.profile_id:
            changes["profile"] = config.profile_name
            if request is None:
                request = SimpleNamespace(state=SimpleNamespace(request_id=None), client=None)
            try:
                record_platform_event(
                    db,
                    actor=actor,
                    request=request,
                    intent=PlatformAuditIntent(
                        action="llm_gateway.egress",
                        resource_type="llm_profile",
                        resource_id=config.profile_id,
                        changes=changes,
                    ),
                    result="failed",
                    error_code="LLM_TRANSPORT_ERROR",
                )
            except Exception:  # noqa: BLE001
                pass
        raise
    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    if status_code == 200:
        # Anthropic/Responses 归一后只有 prompt/completion 两项：补 total_tokens
        # （智能体 runner 按它累计任务 token 用量，缺它任务详情恒为 0）
        if usage.get("total_tokens") is None and (
            usage.get("prompt_tokens") is not None
            or usage.get("completion_tokens") is not None
        ):
            usage["total_tokens"] = (
                int(usage.get("prompt_tokens") or 0)
                + int(usage.get("completion_tokens") or 0)
            )
        # 流式模式：从 SSE delta 缓冲重建响应；非流式模式：data 已由
        # 非流式分支直接构造（reply_parts 为空缓冲，覆盖会丢内容）
        if stream:
            message_content: dict = {"content": "".join(reply_parts)}
            # 思考文本随响应带出（截断留档 8k 字符——审计/任务档案可见推理过程；
            # 调用方不读不影响，S1/S2/S4 由 llm_client 写入 run memory）
            reasoning_text = "".join(reasoning_parts)
            if reasoning_text:
                message_content["reasoning_content"] = reasoning_text[:8000]
            data = {
            "choices": [{"message": message_content}],
            "usage": usage,
        }
    reply = (
        data.get("choices", [{}])[0].get("message", {}).get("content", "") or None
    )
    reasoning_out = (
        data.get("choices", [{}])[0].get("message", {}).get("reasoning_content") or None
    )
    changes = {
        "purpose": purpose,
        "model": config.model_id,
        "chars": payload_chars,
        "status_code": status_code,
        "latency_ms": latency_ms,
    }
    # tokens 用量随审计落库（使用统计页的数据源）。三格式 usage 已归一为
    # prompt_tokens/completion_tokens；上游未回 usage（部分兼容端点）则缺省。
    if usage:
        prompt_tokens = usage.get("prompt_tokens")
        completion_tokens = usage.get("completion_tokens")
        if prompt_tokens is not None or completion_tokens is not None:
            changes["prompt_tokens"] = int(prompt_tokens or 0)
            changes["completion_tokens"] = int(completion_tokens or 0)
            changes["total_tokens"] = (
                int(prompt_tokens or 0) + int(completion_tokens or 0)
            )
    if config.profile_id:
        changes["profile"] = config.profile_name
        if request is None:
            # Non-HTTP callers (agent runner, scripts): synthesize the minimal
            # request shape audit_request_context reads.
            request = SimpleNamespace(state=SimpleNamespace(request_id=None), client=None)
        try:
            record_platform_event(
                db,
                actor=actor,
                request=request,
                intent=PlatformAuditIntent(
                    action="llm_gateway.egress",
                    resource_type="llm_profile",
                    resource_id=config.profile_id,
                    changes=changes,
                ),
                result="success" if reply else "failed",
                error_code=None if reply else "LLM_EMPTY_COMPLETION",
            )
        except Exception:  # noqa: BLE001 - audit must not break the answer path
            pass
    # 思考文本随返回值带出（推理型模型的思考通道；非推理型为 None）。
    # 三元为稳定契约：调用方按需解包，行为差异只在第三个返回值。
    return reply, usage, reasoning_out


class LLMApiUrlError(ValueError):
    """Raised when a profile URL fails the egress hardening rules."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def validate_llm_api_url(url: str) -> str:
    """Enforce spec v0.9 §14.1: https only, no loopback/private/metadata hosts.

    The connectivity probe makes server-side requests to this URL, so it is a
    ready-made SSRF vector — validation happens before any outbound call.
    """
    parsed = urllib.parse.urlsplit(url or "")
    if parsed.scheme != "https":
        raise LLMApiUrlError("LLM_API_URL_REQUIRES_HTTPS")
    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise LLMApiUrlError("LLM_API_URL_MISSING_HOST")
    if hostname == "localhost" or hostname.endswith(".localhost"):
        raise LLMApiUrlError("LLM_API_URL_PRIVATE_HOST")
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        return url
    if (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_unspecified
        or address.is_reserved
    ):
        raise LLMApiUrlError("LLM_API_URL_PRIVATE_HOST")
    return url


def mask_llm_api_key(api_key: str | None) -> str | None:
    if not api_key:
        return None
    return "***" + api_key[-4:]


def profile_api_key(profile: LLMProfile) -> str:
    return decrypt_llm_api_key(profile.api_key_encrypted, settings.llm_master_key)


def _post_chat(
    api_url: str,
    api_key: str,
    model_id: str,
    timeout_seconds: int,
    provider: str = "openai_compatible",
) -> tuple[int, float, str]:
    """Single outbound probe call, kept trivially monkeypatchable."""
    started = time.perf_counter()
    response = _HTTP_CLIENT.post(
        api_url,
        json={
            "model": model_id,
            "messages": [{"role": "user", "content": "ping"}],
            "max_tokens": 1,
        },
        headers=_provider_headers(provider, api_key),
        timeout=timeout_seconds,
    )
    latency_ms = (time.perf_counter() - started) * 1000
    return response.status_code, latency_ms, ""


def test_connectivity(db: Session, profile: LLMProfile) -> dict:
    validate_llm_api_url(normalize_llm_endpoint(profile.api_url, profile.provider or "openai_compatible"))
    try:
        status_code, latency_ms, error = _post_chat(
            normalize_llm_endpoint(profile.api_url, profile.provider or "openai_compatible"),
            profile_api_key(profile),
            profile.model_id,
            profile.timeout_seconds or 60,
            provider=profile.provider,
        )
    except httpx.HTTPError as error:
        return {"ok": False, "status_code": None, "latency_ms": None, "error": type(error).__name__}
    return {
        "ok": 200 <= status_code < 300,
        "status_code": status_code,
        "latency_ms": round(latency_ms, 1),
        "error": error or None,
    }


def bootstrap_default_llm_profile(session_factory: sessionmaker) -> bool:
    """Migrate legacy ``llm_api_url/key/model`` env settings into a profile.

    Idempotent: runs only when no profile exists. Operator-configured env URLs
    are inserted without the https/private validation — they are deployment
    settings, not user input — and always create a single default profile.
    """
    with session_factory() as db:
        if db.query(LLMProfile).count():
            return False
        api_url = (settings.llm_api_url or "").strip()
        api_key = (settings.llm_api_key or "").strip()
        model_id = (settings.llm_model or "").strip()
        if not api_url and not api_key:
            return False
        profile = LLMProfile(
            name="内置默认档案",
            provider="openai_compatible",
            api_url=api_url or "https://api.openai.com/v1/chat/completions",
            api_key_encrypted=(
                encrypt_llm_api_key(api_key, settings.llm_master_key) if api_key else None
            ),
            model_id=model_id or "gpt-3.5-turbo",
            is_default=True,
            deployment="cloud",
            purpose_tags=["chat", "agent"],
        )
        db.add(profile)
        try:
            db.commit()
        except Exception:
            # Multi-worker startup race on the unique profile name: another
            # worker won the bootstrap — treat as "already bootstrapped".
            db.rollback()
            return False
        return True
