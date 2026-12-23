from datetime import datetime, timedelta, timezone

import uuid

from fastapi import APIRouter, Body, Depends, HTTPException, Request

from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm

import jwt
from jwt import InvalidTokenError

from app.services.password_hashing import PasswordHasher, UnknownHashError

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db

from app.models.user import User

from app.config import settings
from app.schemas.platform_audit import RegisterRequest
from app.services.platform_audit import (
    PlatformAuditIntent,
    record_failed_platform_event,
    record_platform_event,
)
from app.services.section_visibility import resolve_visible_views
from app.services.security import (
    LOGIN_ACCOUNT_LIMIT,
    LOGIN_IP_LIMIT,
    PASSWORD_POLICY_CODE,
    PASSWORD_POLICY_MESSAGE,
    RateLimitPolicy,
    REGISTRATION_LIMIT,
    client_ip,
    enforce_rate_limit,
    password_policy_error,
)



router = APIRouter(prefix="/api/auth", tags=["auth"])

pwd_context = PasswordHasher()

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

# 令牌调用双轨（2026-12-23 问答 API 访问令牌）：外部调用带 X-Inference-Api-Key
# 时无 JWT；auto_error=False 让缺失 Authorization 返回 None 而不是 401。
oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


def _client_key(request: Request) -> str:
    # A-06：经 nginx 时 request.client.host 恒为容器 IP（全站共享限流桶）；
    # client_ip 信任内网代理的 XFF/X-Real-IP 还原真实来源
    return client_ip(request)


def _normalize_username(value: str) -> str:
    """Treat usernames as case-insensitive identifiers and ignore copy/paste whitespace."""
    return value.strip()


def _verify_password(password: str, password_hash: str) -> bool:
    """Return false for malformed legacy hashes instead of turning login into a 500."""
    try:
        return pwd_context.verify(password, password_hash)
    except (UnknownHashError, TypeError, ValueError):
        return False





def create_access_token(data: dict):

    to_encode = data.copy()

    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)

    to_encode.update({"exp": expire})

    return jwt.encode(
        to_encode,
        settings.resolved_secret_key.get_secret_value(),
        algorithm=settings.algorithm,
    )





def get_current_user(

    token: str = Depends(oauth2_scheme),

    db: Session = Depends(get_db),

) -> User:

    try:

        payload = jwt.decode(
            token,
            settings.resolved_secret_key.get_secret_value(),
            algorithms=[settings.algorithm],
        )

        user_id = payload.get("sub")
        if not isinstance(user_id, str):
            raise ValueError("JWT subject must be a UUID string")
        user_id = uuid.UUID(user_id)

    except (InvalidTokenError, TypeError, ValueError, AttributeError):

        raise HTTPException(401, "Invalid token")

    user = db.query(User).filter(User.id == user_id).first()

    if user is None:

        raise HTTPException(401, "User not found")

    return user





def get_optional_user(

    token: str | None = Depends(oauth2_scheme_optional),

    db: Session = Depends(get_db),

) -> User | None:

    """JWT 可选版：无 Authorization 头返回 None；带了但无效仍 401（严格性不降）。"""

    if not token:

        return None

    try:

        payload = jwt.decode(
            token,
            settings.resolved_secret_key.get_secret_value(),
            algorithms=[settings.algorithm],
        )

        user_id = payload.get("sub")
        if not isinstance(user_id, str):
            raise ValueError("JWT subject must be a UUID string")
        user_id = uuid.UUID(user_id)

    except (InvalidTokenError, TypeError, ValueError, AttributeError):

        raise HTTPException(401, "Invalid token")

    user = db.query(User).filter(User.id == user_id).first()

    if user is None:

        raise HTTPException(401, "User not found")

    return user





@router.post("/login")
def login(
    request: Request,
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):

    client_key = _client_key(request)
    enforce_rate_limit(
        f"auth:login:ip:{client_key}",
        RateLimitPolicy(settings.login_ip_rate_limit_capacity, LOGIN_IP_LIMIT.window_seconds),
    )
    username = _normalize_username(form.username)
    enforce_rate_limit(
        f"auth:login:account:{username.casefold()}",
        RateLimitPolicy(settings.login_account_rate_limit_capacity, LOGIN_ACCOUNT_LIMIT.window_seconds),
    )

    user = db.query(User).filter(func.lower(User.username) == username.casefold()).first()

    if not user or not _verify_password(form.password, user.password_hash):
        record_platform_event(
            db,
            actor=None,
            request=request,
            intent=PlatformAuditIntent(
                action="auth.login.failed",
                resource_type="user",
                changes={"username": username},
            ),
            result="failed",
            error_code="INVALID_CREDENTIALS",
        )
        db.commit()
        raise HTTPException(401, "Invalid credentials")

    token = create_access_token({"sub": str(user.id)})
    if pwd_context.needs_update(user.password_hash):
        user.password_hash = pwd_context.hash(form.password)
    record_platform_event(
        db,
        actor=user,
        request=request,
        intent=PlatformAuditIntent(
            action="auth.login.success",
            resource_type="user",
            resource_id=str(user.id),
            changes={"username": user.username},
        ),
        result="success",
    )
    db.commit()

    return {"access_token": token, "token_type": "bearer", "user_id": str(user.id), "role": user.role,
            "visible_views": resolve_visible_views(db, user.role)}





@router.post("/register")
def register(
    data: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    enforce_rate_limit(f"auth:register:ip:{_client_key(request)}", REGISTRATION_LIMIT)
    # 口令组成策略（数字/大写/小写/符号至少 3 类）先于用户名查重：
    # 不合策略的请求不应探测用户名是否已存在
    policy_error = password_policy_error(data.password)
    if policy_error is not None:
        record_failed_platform_event(
            db,
            actor=None,
            request=request,
            intent=PlatformAuditIntent(
                action="auth.register.failed",
                resource_type="user",
                changes={"username": data.username},
            ),
            error_code=PASSWORD_POLICY_CODE,
        )
        raise HTTPException(
            400,
            {"code": PASSWORD_POLICY_CODE, "message": PASSWORD_POLICY_MESSAGE},
        )
    existing = db.query(User).filter(User.username == data.username).first()

    if existing:
        record_failed_platform_event(
            db,
            actor=None,
            request=request,
            intent=PlatformAuditIntent(
                action="auth.register.failed",
                resource_type="user",
                changes={"username": data.username},
            ),
            error_code="USERNAME_EXISTS",
        )
        raise HTTPException(400, {"code": "USERNAME_EXISTS"})

    user = User(
        username=data.username,
        password_hash=pwd_context.hash(data.password),
        role="engineer",
    )

    db.add(user)
    db.flush()
    record_platform_event(
        db,
        actor=user,
        request=request,
        intent=PlatformAuditIntent(
            action="auth.register",
            resource_type="user",
            resource_id=str(user.id),
            changes={"username": user.username},
        ),
        result="success",
    )
    db.commit()

    return {"message": "User created", "user_id": str(user.id)}




@router.get("/me")
def get_current_user_info(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return {
        "id": str(current_user.id),
        "username": current_user.username,
        "role": current_user.role,
        "created_at": current_user.created_at.isoformat() if current_user.created_at else None,
        # 板块可见性（技术方案 §7.1）：服务端按角色解析后返回；缺省六视图全量
        "visible_views": resolve_visible_views(db, current_user.role),
    }


@router.put("/change-password")
def change_password(
    old_password: str = Body(...),
    new_password: str = Body(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not pwd_context.verify(old_password, current_user.password_hash):
        raise HTTPException(400, "??????")
    current_user.password_hash = pwd_context.hash(new_password)
    db.commit()
    return {"message": "??????"}
