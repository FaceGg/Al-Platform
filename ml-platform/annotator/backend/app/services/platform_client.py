import httpx
import jwt
import secrets
from datetime import datetime, timedelta, timezone
from app.config import settings

# 显式超时（连接 5s / 读写共享总上限 internal_timeout_seconds）：httpx 默认
# 5s 对回传等慢端点会把「平台已受理」误报成 502 failed。
_TIMEOUT = httpx.Timeout(settings.internal_timeout_seconds, connect=5.0)

class PlatformClientError(RuntimeError):
    def __init__(self, message: str, *, status_code: int = 502, detail: dict | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.detail = detail or {"code": "PORTAL_PLATFORM_UNAVAILABLE", "message": message}

class PlatformClient:
    def __init__(self, base_url: str | None = None):
        self.base_url = base_url or settings.api_origin

    async def resolve_portal_session(self, token: str, *, viewer: str = "annotator", cookie_name: str = "portal_session") -> dict:
        try:
            async with httpx.AsyncClient(base_url=self.base_url, timeout=_TIMEOUT) as client:
                response = await client.get(
                    "/portal/auth/me",
                    cookies={cookie_name: token},
                    headers={"X-Portal-Viewer": viewer},
                )
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise PlatformClientError("portal session could not be resolved") from error

    def _service_token(
        self,
        *,
        subject_id: str | None,
        scopes: list[str],
        admin_user_id: str | None = None,
    ) -> str:
        now = datetime.now(timezone.utc)
        payload = {
            "iss": settings.service_issuer,
            "aud": settings.service_audience,
            "sub": "annotator-portal",
            "project_id": "*",
            "scope": " ".join(sorted(set(scopes))),
            "nonce": secrets.token_urlsafe(16),
            "iat": now,
            "exp": now + timedelta(seconds=60),
        }
        if subject_id is not None:
            payload["annotator_subject_id"] = subject_id
        if admin_user_id is not None:
            payload["admin_user_id"] = admin_user_id
        return jwt.encode(payload, settings.service_secret, algorithm="HS256")

    async def internal_request(
        self,
        method: str,
        path: str,
        *,
        subject_id: str | None = None,
        scope: str,
        admin_user_id: str | None = None,
        **kwargs,
    ) -> dict:
        headers = dict(kwargs.pop("headers", {}))
        headers["Authorization"] = f"Bearer {self._service_token(subject_id=subject_id, scopes=[scope], admin_user_id=admin_user_id)}"
        try:
            async with httpx.AsyncClient(base_url=self.base_url, timeout=_TIMEOUT) as client:
                response = await client.request(method, path, headers=headers, **kwargs)
            response.raise_for_status()
            return response.json() if response.content else {}
        except httpx.HTTPStatusError as error:
            if error.response.status_code in {400, 403, 404, 409, 422}:
                try:
                    payload = error.response.json()
                except ValueError:
                    payload = None
                detail = payload.get("detail") if isinstance(payload, dict) else None
                if isinstance(detail, dict) and isinstance(detail.get("code"), str):
                    raise PlatformClientError(
                        "internal portal request rejected",
                        status_code=error.response.status_code,
                        detail=detail,
                    ) from error
            raise PlatformClientError("internal portal request failed") from error
        except (httpx.HTTPError, ValueError) as error:
            raise PlatformClientError("internal portal request failed") from error
