"""API management model for platform APIs."""
import uuid
import sqlalchemy as sa
from sqlalchemy import Column, String, Text, Integer, DateTime, JSON, Boolean, ForeignKey, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base


class PlatformAPI(Base):
    __tablename__ = "platform_apis"
    __table_args__ = (
        UniqueConstraint(
            "source_kind",
            "source_id",
            "version",
            name="uq_platform_api_source_version",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(256), nullable=False)
    api_type = Column(String(32), default="model")  # model, orchestration, chat, custom
    algorithm_type = Column(String(64), default="")
    endpoint = Column(String(512), default="")
    method = Column(String(16), default="POST")
    version = Column(String(32), default="v1")
    status = Column(String(16), default="published")  # published, offline, failed
    source_kind = Column(String(32), default="custom", nullable=False)
    source_id = Column(UUID(as_uuid=True), nullable=True)
    model_id = Column(UUID(as_uuid=True), ForeignKey("model_library.id", ondelete="SET NULL"), nullable=True)
    workflow_id = Column(UUID(as_uuid=True), ForeignKey("workflows.id", ondelete="SET NULL"), nullable=True)
    description = Column(Text, default="")
    request_schema = Column(JSON, default=dict)
    response_schema = Column(JSON, default=dict)
    total_calls = Column(Integer, default=0)
    success_calls = Column(Integer, default=0)
    failed_calls = Column(Integer, default=0)
    # 编排 API 实时大屏留痕：报错回流/告警计数 + 事件流与重训任务引用。
    # nullable/server_default 须与 20261015_70 迁移一致，否则 schema 漂移
    # 检测（require_current_schema）会拒绝启动。
    error_calls = Column(Integer, nullable=False, server_default=sa.text("0"))
    alert_calls = Column(Integer, nullable=False, server_default=sa.text("0"))
    showcase_state = Column(JSON, default=dict)
    owner_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    is_public = Column(Boolean, default=False)
    # 对话 API（2026-12-23）：绑定的大模型档案（空=走平台默认解析链）与
    # 联合发布的知识库列表（单库条目为 [source_id]；多库条目 source_id 为空）
    llm_profile_id = Column(
        UUID(as_uuid=True),
        ForeignKey("llm_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    kb_ids = Column(JSON, nullable=True)
    # 对话 API 生成参数（2026-12-24 用户需求：思考档位/温度/最大输出可配置；
    # 空 = 全跟随档案与全局缺省）
    gen_params = Column(JSON, nullable=True)
    # 对话 API 技能绑定（2026-12-30 用户需求：技能拓展到服务化对话 API）：
    # 发布条目绑定的技能 id 列表（≤5），invoke 时注入技能文档；空 = 不带技能
    skill_ids = Column(JSON, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, onupdate=func.now())
    published_at = Column(DateTime, nullable=True)
    last_error = Column(Text, nullable=True)
