"""Chat tools expansion tests（2026-12-29 工具扩容 + 按角色差异化启用）。

覆盖三只新读工具（list_models / query_drift_reports / query_annotation_tasks）、
工具配置的角色附加禁用（PUT/GET role_disabled + 执行层按角色拒绝 + 编排目录
角色过滤）以及提示词模板 chat（对话人设）阶段的创建口径。
"""

import os
import sys
import uuid
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, ".")

# 本地直跑密封化：未显式设置 DATABASE_URL 时指向进程专属临时库
if not os.environ.get("DATABASE_URL"):
    _SEALED_DIR = Path("temp_test")
    _SEALED_DIR.mkdir(exist_ok=True)
    _SEALED_DB = _SEALED_DIR / f"chat-tools-expansion-{os.getpid()}-{uuid.uuid4().hex[:8]}.db"
    os.environ["DATABASE_URL"] = "sqlite:///" + _SEALED_DB.as_posix()

    def _cleanup_sealed_db():
        try:
            import app.database as _sealed_database

            _sealed_database.engine.dispose()
        except Exception:
            pass
        try:
            _SEALED_DB.unlink(missing_ok=True)
        except OSError:
            pass

    import atexit

    atexit.register(_cleanup_sealed_db)

os.environ.setdefault("LLM_MASTER_KEY", __import__(
    "cryptography.fernet", fromlist=["Fernet"]
).Fernet.generate_key().decode("ascii"))

from datetime import datetime, timedelta  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.api.auth import pwd_context  # noqa: E402
from app.main import app  # noqa: E402
from app.models.drift import DriftReport  # noqa: E402
from app.models.model_library import ModelLibrary  # noqa: E402
from app.models.platform_models import GenericAnnotationTask  # noqa: E402
from app.models.project import Project  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.chat_tools import execute_tool  # noqa: E402
from app.services.chat_tool_orchestrator import _enabled_tools  # noqa: E402

Base.metadata.create_all(bind=engine)
client = TestClient(app)


def _ensure_user(username: str, role: str, password: str = "pass12345") -> User:
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.username == username).one_or_none()
        if existing is not None:
            return existing
        user = User(username=username, password_hash=pwd_context.hash(password), role=role)
        db.add(user)
        db.commit()
        db.refresh(user)
        return user
    finally:
        db.close()


def _login(username: str, password: str) -> dict:
    r = client.post("/api/auth/login", data={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def _seed_project(owner_id) -> Project:
    db = SessionLocal()
    try:
        project = Project(name=f"chat-tools-exp-{uuid4().hex[:8]}", owner_id=owner_id)
        db.add(project)
        db.commit()
        db.refresh(project)
        return project
    finally:
        db.close()


_ADMIN = _ensure_user("admin", "admin", "admin123")
_ADMIN_HEADERS = _login("admin", "admin123")
_ENGINEER = _ensure_user("tools-eng", "engineer")
_VIEWER = _ensure_user("tools-viewer", "viewer")


def test_new_read_tools_execute_with_seeded_data():
    user = _ADMIN
    project = _seed_project(user.id)
    now = datetime.utcnow()
    db = SessionLocal()
    try:
        db.add(ModelLibrary(
            name="扭矩偏差冠军", owner_id=user.id, project_id=project.id,
            version="v3", framework="lightgbm", status="registered",
            metrics={"auc": 0.97},
        ))
        db.add(DriftReport(
            project_id=project.id, started_at=now - timedelta(hours=1), ended_at=now,
            level="high", sample_count=512,
        ))
        db.add(GenericAnnotationTask(
            project_id=project.id, dataset_version_id=uuid4(), label_schema_id=uuid4(),
            owner_id=user.id, name="顶盖缺陷标注", mode="automatic", status="executing",
        ))
        db.commit()

        models = execute_tool(db, user=user, tool="list_models", params={"project_id": str(project.id)})
        assert models["total"] == 1
        assert models["items"][0]["name"] == "扭矩偏差冠军"
        assert models["items"][0]["metrics"]["auc"] == 0.97

        drift = execute_tool(db, user=user, tool="query_drift_reports", params={"project_id": str(project.id)})
        assert drift["total"] == 1
        assert drift["items"][0]["level"] == "high"
        assert drift["items"][0]["sample_count"] == 512

        tasks = execute_tool(db, user=user, tool="query_annotation_tasks", params={"project_id": str(project.id)})
        assert tasks["total"] == 1
        assert tasks["items"][0]["name"] == "顶盖缺陷标注"
        assert tasks["items"][0]["mode"] == "automatic"
    finally:
        db.close()


def test_role_disabled_roundtrip_and_enforcement():
    project = _seed_project(_ADMIN.id)
    project_id = str(project.id)

    # PUT：角色附加禁用 viewer 的 list_models；未知角色/未知工具 422
    r = client.put(
        "/api/chat-tools/config",
        json={"disabled": [], "role_disabled": {"viewer": ["list_models"]}},
        headers=_ADMIN_HEADERS,
    )
    assert r.status_code == 200, r.text
    assert r.json()["role_disabled"] == {"viewer": ["list_models"]}

    r = client.put(
        "/api/chat-tools/config",
        json={"disabled": [], "role_disabled": {"superuser": ["list_models"]}},
        headers=_ADMIN_HEADERS,
    )
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "CHAT_TOOL_ROLE_UNKNOWN"

    r = client.put(
        "/api/chat-tools/config",
        json={"disabled": [], "role_disabled": {"viewer": ["no_such_tool"]}},
        headers=_ADMIN_HEADERS,
    )
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "CHAT_TOOL_UNKNOWN"

    # GET 回读
    r = client.get("/api/chat-tools/config", headers=_ADMIN_HEADERS)
    assert r.status_code == 200
    assert r.json()["role_disabled"] == {"viewer": ["list_models"]}

    # whitelist 端点按当前用户角色生效：viewer 见 list_models 停用、engineer 见启用
    viewer_headers = _login("tools-viewer", "pass12345")
    engineer_headers = _login("tools-eng", "pass12345")
    r = client.get("/api/chat-tools/whitelist", headers=viewer_headers)
    viewer_tools = {item["tool"]: item["enabled"] for item in r.json()["all"]}
    assert viewer_tools["list_models"] is False
    assert viewer_tools["list_datasets"] is True
    r = client.get("/api/chat-tools/whitelist", headers=engineer_headers)
    engineer_tools = {item["tool"]: item["enabled"] for item in r.json()["all"]}
    assert engineer_tools["list_models"] is True

    # 执行层按角色拒绝：viewer 拒、engineer 放行
    r = client.post(
        "/api/chat-tools/execute",
        json={"tool": "list_models", "params": {"project_id": project_id}},
        headers=viewer_headers,
    )
    assert r.status_code == 200
    assert r.json()["status"] == "rejected"
    assert r.json()["code"] == "CHAT_TOOL_DISABLED_BY_ADMIN"

    r = client.post(
        "/api/chat-tools/execute",
        json={"tool": "list_models", "params": {"project_id": project_id}},
        headers=engineer_headers,
    )
    assert r.status_code == 200
    assert r.json()["status"] == "success"

    # 编排目录同口径：viewer 的可选工具不含 list_models，engineer 包含
    db = SessionLocal()
    try:
        viewer_enabled = _enabled_tools(db, _VIEWER)
        engineer_enabled = _enabled_tools(db, _ENGINEER)
        assert "list_models" not in viewer_enabled
        assert "list_models" in engineer_enabled
    finally:
        db.close()

    # 清理角色配置，避免影响其它用例
    client.put(
        "/api/chat-tools/config",
        json={"disabled": [], "role_disabled": {}},
        headers=_ADMIN_HEADERS,
    )


def test_prompt_template_chat_stage_accepted():
    r = client.post(
        "/api/prompt-templates",
        json={"name": "对话人设-点焊质量专家", "stage": "chat", "content": "你是点焊产线质量分析专家……"},
        headers=_ADMIN_HEADERS,
    )
    assert r.status_code == 201, r.text
    assert r.json()["stage"] == "chat"

    r = client.post(
        "/api/prompt-templates",
        json={"name": "非法阶段", "stage": "bogus", "content": "x"},
        headers=_ADMIN_HEADERS,
    )
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "PROMPT_TEMPLATE_STAGE_INVALID"

    # 清理测试模板
    db = SessionLocal()
    try:
        from app.models.prompt_template import PromptTemplate

        db.query(PromptTemplate).filter(PromptTemplate.stage == "chat").delete()
        db.commit()
    finally:
        db.close()


def test_enabled_tools_without_user_only_applies_global():
    # _enabled_tools 无用户时（旧调用方兼容）只吃全局停用
    db = SessionLocal()
    try:
        enabled = _enabled_tools(db)
        assert "list_models" in enabled
        assert "create_automl_task" in enabled  # 页面指引类也在编排目录里
    finally:
        db.close()
