import uuid
import time

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.auth import get_current_user
from app.database import Base, get_db
from app.main import app
from app.models.labeling import AnnotationStrategyArtifact, AnnotationStrategyDecision, AnnotationTaskLabel, LabelColumn, LabelSchema
from app.models.artifact import Artifact
from app.models.data_version import DatasetSample, DatasetSchemaColumn, DatasetVersion
from app.models.model_library import ModelLibrary
from app.models.model_registry import ModelVersion, RegisteredModel
from app.models.project import Project
from app.models.platform_models import AnnotationTaskScopeSample, GenericAnnotationTask, AnnotationTaskPreview
from app.models.user import User
from app.models.access import ProjectMember


def test_technical_annotation_task_routes_are_exposed():
    paths = app.openapi()["paths"]
    assert "post" in paths["/api/annotation-tasks/{task_id}/publish"]
    assert "post" in paths["/api/annotation-tasks/{task_id}/pause"]
    assert "post" in paths["/api/annotation-tasks/{task_id}/reopen"]
    assert "patch" in paths["/api/annotation-tasks/{task_id}/assignments/{assignment_id}"]


@pytest.mark.parametrize("role,expected_status", [("editor", 201), ("viewer", 403), ("outsider", 404)])
def test_annotation_draft_creation_uses_project_permission(role, expected_status):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    owner = User(username=f"draft-owner-{uuid.uuid4().hex}", password_hash="hash")
    member = User(username=f"draft-member-{uuid.uuid4().hex}", password_hash="hash")
    db.add_all([owner, member])
    db.flush()
    project = Project(name="Draft permissions", owner_id=owner.id)
    db.add(project)
    db.flush()
    if role != "outsider":
        db.add(ProjectMember(project_id=project.id, user_id=member.id, role=role, created_by=owner.id))
    version = DatasetVersion(
        project_id=project.id, operator_id=owner.id, version=1,
        row_count=1, column_count=1, content_hash="sha256:data", schema_hash="sha256:schema",
    )
    schema = LabelSchema(project_id=project.id, name="draft-labels", version=1, status="active")
    db.add_all([version, schema])
    db.flush()
    db.add_all([
        DatasetSchemaColumn(dataset_version_id=version.id, name="feature", position=0, dtype="float", nullable=False),
        DatasetSample(dataset_version_id=version.id, sample_id="s-1", row_index=0, values={"feature": 1.0}),
        LabelColumn(schema_id=schema.id, machine_key="label", display_name="Label", ordinal=0, value_type="string"),
    ])
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: member
    try:
        request_id = str(uuid.uuid4())
        response = TestClient(app).post(
            "/api/annotation-tasks",
            headers={"X-Request-ID": request_id, "Idempotency-Key": f"draft-{request_id}"},
            json={"project_id": str(project.id), "dataset_version_id": str(version.id),
                  "label_schema_id": str(schema.id), "mode": "manual"},
        )
        assert response.status_code == expected_status, response.text
        if expected_status == 201:
            created = db.get(GenericAnnotationTask, uuid.UUID(response.json()["id"]))
            assert created.status == "draft"
            assert created.owner_id == member.id
            assert created.project_id == project.id
        else:
            assert db.query(GenericAnnotationTask).count() == 0
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


@pytest.fixture(autouse=True)
def isolate_preview_dispatch(monkeypatch):
    monkeypatch.setattr("app.api.annotation_task_state.enqueue_annotation_preview", lambda *args: None)


def test_local_preview_dispatch_completes_with_independent_session(monkeypatch, tmp_path):
    from app.tasks import annotation_preview_tasks as workers
    from app.services.annotation_task_state import create_annotation_preview
    from app.models.operation import DurableOperation

    engine = create_engine(f"sqlite:///{(tmp_path / 'preview.db').as_posix()}")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(workers, "SessionLocal", sessions)
    monkeypatch.setattr(workers.settings, "task_backend", "local")
    try:
        with sessions() as db:
            user = User(username="local-preview-owner", password_hash="hash")
            db.add(user)
            db.flush()
            project = Project(name="Local preview", owner_id=user.id)
            db.add(project)
            db.flush()
            schema = LabelSchema(project_id=project.id, name="labels", version=1, status="active")
            db.add(schema)
            db.flush()
            task = GenericAnnotationTask(
                project_id=project.id, dataset_version_id=uuid.uuid4(),
                label_schema_id=schema.id, owner_id=user.id, mode="manual",
                status="draft", task_revision=0, sample_scope={"kind": "all", "sample_count": 0},
                task_snapshot={"sample_ids": [], "visible_columns": [], "label_schema": {"columns": []}},
            )
            db.add(task)
            db.commit()
            preview = create_annotation_preview(db, task.id, 0, "sha256:local", user.id)
            preview_id, operation_id = preview.id, preview.operation_id
            dispatch = workers.enqueue_annotation_preview(task.id, preview_id, user.id)
            assert dispatch is not None, "local preview must dispatch instead of staying queued"
            assert dispatch.id == str(preview_id)
        deadline = time.monotonic() + 10
        while True:
            with sessions() as db:
                operation = db.get(DurableOperation, operation_id)
                if operation.state in {"completed", "failed"}:
                    assert operation.state == "completed"
                    assert db.get(AnnotationTaskPreview, preview_id).progress == 100
                    # Manual preview completion publishes the task automatically.
                    assert db.get(GenericAnnotationTask, task.id).status == "awaiting_annotation"
                    break
            assert time.monotonic() < deadline, "local worker did not complete"
            time.sleep(0.02)
    finally:
        engine.dispose()


class _SessionContext:
    def __init__(self, session):
        self.session = session

    def __enter__(self):
        return self.session

    def __exit__(self, *_):
        return False


def _enabled_annotation_model(db, project, user, *, columns=None):
    columns = columns or [
        {"name": "result", "dtype": "object", "task": "classification"},
        {"name": "score", "dtype": "int64", "task": "classification"},
    ]
    source = Artifact(
        project_id=project.id,
        name=f"annotation-source-{uuid.uuid4().hex}.joblib",
        type="model",
        storage_path="annotation-source.joblib",
        format="joblib",
    )
    converted = Artifact(
        project_id=project.id,
        name=f"annotation-source-{uuid.uuid4().hex}.onnx",
        type="model",
        storage_path="annotation-source.onnx",
        format="onnx",
    )
    library = ModelLibrary(
        name=f"annotation-library-{uuid.uuid4().hex[:8]}",
        project_id=project.id,
        owner_id=user.id,
        status="completed",
        format="joblib",
        model_artifact_id=source.id,
    )
    model = RegisteredModel(
        project_id=project.id,
        name=f"annotation-model-{uuid.uuid4().hex[:8]}",
        created_by_id=user.id,
    )
    db.add_all([source, converted, library, model])
    db.flush()
    target_columns = [column["name"] for column in columns]
    version = ModelVersion(
        registered_model_id=model.id,
        version_number=1,
        source_kind="platform_joblib",
        source_model_library_id=library.id,
        source_artifact_id=source.id,
        onnx_artifact_id=converted.id,
        framework="sklearn",
        algorithm="contract-test",
        feature_schema=[{"name": "feature", "dtype": "float64"}],
        output_schema={"task_type": "multioutput_classification", "target_columns": target_columns},
        conversion_metadata={"input_contract": {
            "input_columns": ["feature"],
            "target_columns": target_columns,
            "target_schema": columns,
        }},
        approval_status="approved",
        lifecycle_state="enabled",
        created_by_id=user.id,
    )
    db.add(version)
    db.flush()
    return version, source


def test_annotation_model_version_listing_flags_eligibility():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"model-list-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user)
    db.flush()
    project = Project(name="Model listing", owner_id=user.id)
    db.add(project)
    db.flush()
    approved, _ = _enabled_annotation_model(db, project, user)

    pending_model = RegisteredModel(
        project_id=project.id,
        name=f"pending-model-{uuid.uuid4().hex[:8]}",
        created_by_id=user.id,
    )
    onnx_model = RegisteredModel(
        project_id=project.id,
        name=f"onnx-model-{uuid.uuid4().hex[:8]}",
        created_by_id=user.id,
    )
    pending_source = Artifact(
        project_id=project.id,
        name=f"pending-source-{uuid.uuid4().hex}.joblib",
        type="model",
        storage_path="pending-source.joblib",
        format="joblib",
    )
    pending_onnx = Artifact(
        project_id=project.id,
        name=f"pending-source-{uuid.uuid4().hex}.onnx",
        type="model",
        storage_path="pending-source.onnx",
        format="onnx",
    )
    onnx_source = Artifact(
        project_id=project.id,
        name=f"onnx-source-{uuid.uuid4().hex}.onnx",
        type="model",
        storage_path="onnx-source.onnx",
        format="onnx",
    )
    onnx_converted = Artifact(
        project_id=project.id,
        name=f"onnx-converted-{uuid.uuid4().hex}.onnx",
        type="model",
        storage_path="onnx-converted.onnx",
        format="onnx",
    )
    pending_library = ModelLibrary(
        name=f"pending-library-{uuid.uuid4().hex[:8]}",
        project_id=project.id,
        owner_id=user.id,
        status="completed",
        format="joblib",
        model_artifact_id=pending_source.id,
    )
    db.add_all([pending_model, onnx_model, pending_source, pending_onnx, onnx_source, onnx_converted, pending_library])
    db.flush()
    pending = ModelVersion(
        registered_model_id=pending_model.id,
        version_number=1,
        source_kind="platform_joblib",
        source_model_library_id=pending_library.id,
        source_artifact_id=pending_source.id,
        onnx_artifact_id=pending_onnx.id,
        framework="sklearn",
        algorithm="pending-test",
        feature_schema=[{"name": "feature", "dtype": "float64"}],
        output_schema={"task_type": "multioutput_classification", "target_columns": ["label"]},
        approval_status="pending",
        lifecycle_state="pending_review",
        created_by_id=user.id,
    )
    onnx_version = ModelVersion(
        registered_model_id=onnx_model.id,
        version_number=1,
        source_kind="onnx_artifact",
        source_artifact_id=onnx_source.id,
        onnx_artifact_id=onnx_converted.id,
        framework="sklearn",
        algorithm="onnx-test",
        feature_schema=[{"name": "feature", "dtype": "float64"}],
        output_schema={"task_type": "multioutput_classification", "target_columns": ["label"]},
        approval_status="approved",
        lifecycle_state="enabled",
        created_by_id=user.id,
    )
    db.add_all([pending, onnx_version])
    db.commit()

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        response = TestClient(app).get(f"/api/projects/{project.id}/annotation-model-versions")
        assert response.status_code == 200, response.text
        items = {item["id"]: item for item in response.json()["items"]}
        assert set(items) == {str(approved.id), str(pending.id), str(onnx_version.id)}
        assert items[str(approved.id)]["selectable"] is True
        assert items[str(approved.id)]["ineligible_reason"] is None
        assert items[str(pending.id)]["selectable"] is False
        assert items[str(pending.id)]["ineligible_reason"] == "MODEL_VERSION_NOT_ENABLED"
        assert items[str(onnx_version.id)]["selectable"] is False
        assert items[str(onnx_version.id)]["ineligible_reason"] == "MODEL_SOURCE_UNSUPPORTED"
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_preview_transition_and_stale_preview_errors(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"api-task-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user)
    db.flush()
    project = Project(name="API task project", owner_id=user.id)
    db.add(project)
    db.flush()
    schema = LabelSchema(project_id=project.id, name="api-labels", version=1, status="active")
    db.add(schema)
    db.flush()
    db.add(LabelColumn(schema_id=schema.id, machine_key="label", display_name="Label", ordinal=0, value_type="string"))
    version = DatasetVersion(project_id=project.id, operator_id=user.id, version=1, row_count=2, column_count=2, content_hash="sha256:data", schema_hash="sha256:schema")
    db.add(version)
    db.flush()
    db.add_all([
        DatasetSchemaColumn(dataset_version_id=version.id, name="feature", position=0, dtype="float", nullable=False),
        DatasetSchemaColumn(dataset_version_id=version.id, name="label", position=1, dtype="string", nullable=True),
        DatasetSample(dataset_version_id=version.id, sample_id="sample-1", row_index=0, values={"feature": 1.0}),
        DatasetSample(dataset_version_id=version.id, sample_id="sample-2", row_index=1, values={"feature": 2.0}),
    ])
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    try:
        headers = {"X-Request-ID": str(uuid.uuid4()), "Idempotency-Key": f"task-{uuid.uuid4()}"}
        created = client.post("/api/annotation-tasks", headers=headers, json={"project_id": str(project.id), "dataset_version_id": str(version.id), "label_schema_id": str(schema.id), "mode": "manual", "sample_scope": {"kind": "all"}})
        assert created.status_code == 201, created.text
        task_id = created.json()["id"]
        assert created.json()["status"] == "draft"
        invalid_publish = client.post(f"/api/annotation-tasks/{task_id}/transition", json={"task_revision": 0, "action": "publish"})
        assert invalid_publish.status_code == 409
        assert invalid_publish.json()["detail"]["code"] == "TASK_STATE_INVALID"
        assert set(invalid_publish.json()["detail"]) >= {"request_id", "code", "message", "details"}
        preview = client.post(f"/api/annotation-tasks/{task_id}/preview", json={"task_revision": 0, "config_hash": "sha256:test"})
        assert preview.status_code == 202, preview.text
        repeated = client.post(f"/api/annotation-tasks/{task_id}/preview", json={"task_revision": 0, "config_hash": "sha256:test"})
        assert repeated.json()["operation_id"] == preview.json()["operation_id"]
        from app.tasks.annotation_preview_tasks import execute_annotation_preview
        monkeypatch.setattr("app.tasks.annotation_preview_tasks.SessionLocal", lambda: _SessionContext(db))
        execute_annotation_preview.run(task_id, preview.json()["preview_id"], str(user.id))
        # The completed manual preview publishes automatically; a manual
        # execute request is now rejected because the task is already live.
        assert db.get(GenericAnnotationTask, uuid.UUID(task_id)).status == "awaiting_annotation"
        executed = client.post(f"/api/annotation-tasks/{task_id}/execute", json={"task_revision": 0, "preview_id": preview.json()["preview_id"]})
        assert executed.status_code == 409
        assert executed.json()["detail"]["code"] == "TASK_STATE_INVALID"
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_project_dataset_versions_lists_generic_creation_inputs():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"dataset-version-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user)
    db.flush()
    project = Project(name="Generic creation project", owner_id=user.id)
    db.add(project)
    db.flush()
    version = DatasetVersion(
        project_id=project.id,
        operator_id=user.id,
        version=2,
        row_count=3,
        column_count=2,
        content_hash="sha256:version",
        schema_hash="sha256:schema",
    )
    db.add(version)
    db.flush()
    db.add(DatasetSchemaColumn(dataset_version_id=version.id, name="feature", position=0, dtype="float", nullable=False))
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        response = TestClient(app).get(f"/api/projects/{project.id}/dataset-versions")
        assert response.status_code == 200, response.text
        assert response.json()["items"] == []
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()
        engine.dispose()


@pytest.mark.parametrize("visible_columns", [["missing"], ["feature", "feature"]])
def test_task_creation_rejects_non_source_or_duplicate_visible_columns(visible_columns):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"visible-columns-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user)
    db.flush()
    project = Project(name="Visible column contract", owner_id=user.id)
    db.add(project)
    db.flush()
    version = DatasetVersion(
        project_id=project.id,
        operator_id=user.id,
        version=1,
        row_count=1,
        column_count=1,
        content_hash="sha256:visible-data",
        schema_hash="sha256:visible-schema",
    )
    schema = LabelSchema(project_id=project.id, name="visible-labels", version=1, status="active")
    db.add_all([version, schema])
    db.flush()
    db.add_all([
        DatasetSchemaColumn(dataset_version_id=version.id, name="feature", position=0, dtype="float", nullable=False),
        DatasetSample(dataset_version_id=version.id, sample_id="visible-1", row_index=0, values={"feature": 1.0}),
        LabelColumn(schema_id=schema.id, machine_key="label", display_name="Label", ordinal=0, value_type="string"),
    ])
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        request_id = str(uuid.uuid4())
        response = TestClient(app).post(
            "/api/annotation-tasks",
            headers={"X-Request-ID": request_id, "Idempotency-Key": f"visible-{request_id}"},
            json={
                "project_id": str(project.id),
                "dataset_version_id": str(version.id),
                "label_schema_id": str(schema.id),
                "mode": "manual",
                "visible_columns": visible_columns,
            },
        )

        assert response.status_code == 422, response.text
        assert response.json()["detail"]["code"] == "VISIBLE_COLUMN_INVALID"
        assert db.query(GenericAnnotationTask).count() == 0
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_manual_task_rejects_a_source_label_column_with_a_different_type():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"source-label-type-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user)
    db.flush()
    project = Project(name="Source label type contract", owner_id=user.id)
    db.add(project)
    db.flush()
    version = DatasetVersion(
        project_id=project.id,
        operator_id=user.id,
        version=1,
        row_count=1,
        column_count=1,
        content_hash="sha256:source-label-data",
        schema_hash="sha256:source-label-schema",
    )
    schema = LabelSchema(project_id=project.id, name="source-labels", version=1, status="active")
    db.add_all([version, schema])
    db.flush()
    db.add_all([
        DatasetSchemaColumn(dataset_version_id=version.id, name="score", position=0, dtype="float64", nullable=False),
        DatasetSample(dataset_version_id=version.id, sample_id="source-label-1", row_index=0, values={"score": 1.0}),
        LabelColumn(schema_id=schema.id, machine_key="score", display_name="Score", ordinal=0, value_type="string"),
    ])
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        request_id = str(uuid.uuid4())
        response = TestClient(app).post(
            "/api/annotation-tasks",
            headers={"X-Request-ID": request_id, "Idempotency-Key": f"source-label-{request_id}"},
            json={
                "project_id": str(project.id),
                "dataset_version_id": str(version.id),
                "label_schema_id": str(schema.id),
                "mode": "manual",
            },
        )

        assert response.status_code == 422, response.text
        assert response.json()["detail"]["code"] == "LABEL_SOURCE_COLUMN_TYPE_MISMATCH"
        assert db.query(GenericAnnotationTask).count() == 0
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_automatic_contract_classes_freeze_as_label_enum():
    """分类合同的 classes 冻结为标签列枚举，标注员只能从中选择。"""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"classes-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user)
    db.flush()
    project = Project(name="Contract classes", owner_id=user.id)
    db.add(project)
    db.flush()
    version = DatasetVersion(project_id=project.id, operator_id=user.id, version=1, row_count=1, column_count=1, content_hash="sha256:classes", schema_hash="sha256:classes-schema")
    db.add(version)
    db.flush()
    db.add_all([
        DatasetSchemaColumn(dataset_version_id=version.id, name="feature", position=0, dtype="float", nullable=False),
        DatasetSample(dataset_version_id=version.id, sample_id="s-1", row_index=0, values={"feature": 1}),
    ])
    model_version, _artifact = _enabled_annotation_model(db, project, user, columns=[
        {"name": "result", "dtype": "object", "task": "classification", "classes": ["ok", "ng", "ng", 1]},
        {"name": "score", "dtype": "int64", "task": "classification", "classes": [0, 1, "2", "bad"]},
    ])
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        response = TestClient(app).post(
            "/api/annotation-tasks",
            headers={"X-Request-ID": str(uuid.uuid4()), "Idempotency-Key": str(uuid.uuid4())},
            json={
                "project_id": str(project.id),
                "dataset_version_id": str(version.id),
                "model_version_id": str(model_version.id),
                "mode": "automatic",
                "sample_scope": {"kind": "ids", "sample_ids": ["s-1"]},
                "visible_columns": ["feature"],
                "configuration": {"strategy": "model"},
            },
        )
        assert response.status_code == 201, response.text
        columns = {column["machine_key"]: column for column in response.json()["task_snapshot"]["label_schema"]["columns"]}
        # 字符串列：classes 全部转字符串并去重；未匹配模型的输出也限制在类别内
        assert columns["result"]["enum_values"] == ["ok", "ng", "1"]
        # 整数列：无法转换为整数的类别（"bad"）被丢弃
        assert columns["score"]["enum_values"] == [0, 1, 2]
        contract_columns = {column["machine_key"]: column for column in response.json()["task_snapshot"]["configuration"]["model_output_contract"]["columns"]}
        assert contract_columns["result"]["enum_values"] == ["ok", "ng", "1"]
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_task_creation_freezes_server_owned_snapshot():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"snapshot-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user)
    db.flush()
    project = Project(name="Snapshot project", owner_id=user.id)
    db.add(project)
    db.flush()
    version = DatasetVersion(project_id=project.id, operator_id=user.id, version=1, row_count=2, column_count=2, content_hash="sha256:data", schema_hash="sha256:schema")
    db.add(version)
    db.flush()
    db.add_all([
        DatasetSchemaColumn(dataset_version_id=version.id, name="feature", position=0, dtype="float", nullable=False),
        DatasetSchemaColumn(dataset_version_id=version.id, name="result", position=1, dtype="string", nullable=True),
        DatasetSample(dataset_version_id=version.id, sample_id="s-1", row_index=0, values={"feature": 1}),
        DatasetSample(dataset_version_id=version.id, sample_id="s-2", row_index=1, values={"feature": 2}),
    ])
    model_version, source_artifact = _enabled_annotation_model(db, project, user)
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    try:
        request_id = str(uuid.uuid4())
        response = client.post("/api/annotation-tasks", headers={"X-Request-ID": request_id, "Idempotency-Key": str(uuid.uuid4())}, json={"project_id": str(project.id), "dataset_version_id": str(version.id), "model_version_id": str(model_version.id), "mode": "automatic", "sample_scope": {"kind": "ids", "sample_ids": ["s-2"]}, "visible_columns": ["feature"], "instructions": "Review selected rows", "configuration": {"strategy": "model"}, "label_snapshot": {"client": "ignored"}})
        assert response.status_code == 201, response.text
        snapshot = response.json()["task_snapshot"]
        assert snapshot["dataset_version"]["id"] == str(version.id)
        assert snapshot["scope"]["storage"] == "annotation_task_scope_samples"
        assert snapshot["scope"]["sample_count"] == 1
        created_task_id = uuid.UUID(response.json()["id"])
        persisted_scope = db.query(AnnotationTaskScopeSample).filter_by(
            task_id=created_task_id,
            task_revision=0,
        ).one()
        assert (persisted_scope.sample_id, persisted_scope.row_index) == ("s-2", 1)
        assert snapshot["visible_columns"] == ["feature"]
        assert [column["machine_key"] for column in snapshot["label_schema"]["columns"]] == ["result", "score"]
        assert [column["value_type"] for column in snapshot["label_schema"]["columns"]] == ["string", "int"]
        assert all(column["required"] is True for column in snapshot["label_schema"]["columns"])
        assert snapshot["instructions"] == "Review selected rows"
        assert snapshot["configuration"]["strategy"] == "model"
        assert snapshot["configuration"]["model_version_id"] == str(model_version.id)
        assert snapshot["configuration"]["model_artifact_id"] == str(source_artifact.id)
        assert [column["machine_key"] for column in snapshot["configuration"]["model_output_contract"]["columns"]] == ["result", "score"]
        assert snapshot["config_hash"].startswith("sha256:")
        assert "client" not in snapshot["label_schema"]
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_task_snapshot_keeps_field_descriptions_across_strategy_updates():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"fields-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user)
    db.flush()
    project = Project(name="Field descriptions", owner_id=user.id)
    db.add(project)
    db.flush()
    version = DatasetVersion(
        project_id=project.id,
        operator_id=user.id,
        version=1,
        row_count=2,
        column_count=2,
        content_hash="sha256:fields-data",
        schema_hash="sha256:fields-schema",
        parse_contract={"source_format": "json"},
    )
    db.add(version)
    db.flush()
    db.add_all([
        DatasetSchemaColumn(dataset_version_id=version.id, name="feature", position=0, dtype="float", nullable=False),
        DatasetSample(dataset_version_id=version.id, sample_id="s-1", row_index=0, values={"feature": 1}),
    ])
    schema = LabelSchema(project_id=project.id, name="field-labels", version=1, status="active")
    db.add(schema)
    db.flush()
    db.add(LabelColumn(schema_id=schema.id, machine_key="质量", display_name="质量", ordinal=0, value_type="string", required=True, instruction="按质检标准填写"))
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        response = TestClient(app).post(
            "/api/annotation-tasks",
            headers={"X-Request-ID": str(uuid.uuid4()), "Idempotency-Key": str(uuid.uuid4())},
            json={
                "project_id": str(project.id),
                "dataset_version_id": str(version.id),
                "label_schema_id": str(schema.id),
                "mode": "manual",
                "sample_scope": {"kind": "all"},
                "visible_columns": ["feature"],
                "instructions": "",
                "field_descriptions": {"feature": "焊点强度分值", "unknown": "未匹配字段也会保存"},
                "configuration": {},
            },
        )
        assert response.status_code == 201, response.text
        task_id = response.json()["id"]
        assert response.json()["task_snapshot"]["field_descriptions"] == {
            "feature": "焊点强度分值",
            "unknown": "未匹配字段也会保存",
        }
        # 管理员在标签列定义中填写的列说明随任务冻结，同步到标注员指南
        frozen_columns = response.json()["task_snapshot"]["label_schema"]["columns"]
        assert [column["instruction"] for column in frozen_columns] == ["按质检标准填写"]

        updated = TestClient(app).put(
            f"/api/annotation-tasks/{task_id}/configuration",
            json={
                "task_revision": 0,
                "visible_columns": ["feature"],
                "instructions": "updated",
                "configuration": {},
            },
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["task_snapshot"]["field_descriptions"] == {
            "feature": "焊点强度分值",
            "unknown": "未匹配字段也会保存",
        }

        rejected = TestClient(app).post(
            "/api/annotation-tasks",
            headers={"X-Request-ID": str(uuid.uuid4()), "Idempotency-Key": str(uuid.uuid4())},
            json={
                "project_id": str(project.id),
                "dataset_version_id": str(version.id),
                "label_schema_id": str(schema.id),
                "mode": "manual",
                "sample_scope": {"kind": "all"},
                "visible_columns": ["feature"],
                "instructions": "",
                "field_descriptions": {"feature": "x" * 2001},
                "configuration": {},
            },
        )
        assert rejected.status_code == 422
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_automatic_task_creation_rejects_dataset_missing_model_inputs():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"input-missing-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user); db.flush()
    project = Project(name="Input missing project", owner_id=user.id)
    db.add(project); db.flush()
    # Dataset schema lacks the `feature` column required by the model input contract.
    version = DatasetVersion(project_id=project.id, operator_id=user.id, version=1, row_count=1, column_count=1, content_hash="sha256:input-missing", schema_hash="sha256:input-missing-schema")
    db.add(version); db.flush()
    db.add_all([
        DatasetSchemaColumn(dataset_version_id=version.id, name="raw_column", position=0, dtype="float", nullable=False),
        DatasetSample(dataset_version_id=version.id, sample_id="s-1", row_index=0, values={"raw_column": 1.0}),
    ])
    model_version, _source_artifact = _enabled_annotation_model(db, project, user)
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    try:
        request_id = str(uuid.uuid4())
        response = client.post(
            "/api/annotation-tasks",
            headers={"X-Request-ID": request_id, "Idempotency-Key": str(uuid.uuid4())},
            json={"project_id": str(project.id), "dataset_version_id": str(version.id), "model_version_id": str(model_version.id), "mode": "automatic", "sample_scope": {"kind": "all"}, "configuration": {"strategy": "model"}},
        )
        assert response.status_code == 422, response.text
        assert response.json()["detail"]["code"] == "MODEL_INPUT_MISSING"
        assert "feature" in response.json()["detail"]["message"]
        assert db.query(GenericAnnotationTask).count() == 0
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_configuration_update_creates_new_revision_and_invalidates_old_preview():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"config-update-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user); db.flush()
    project = Project(name="Config update project", owner_id=user.id)
    db.add(project); db.flush()
    version = DatasetVersion(project_id=project.id, operator_id=user.id, version=1, row_count=1, column_count=1, content_hash="sha256:config-data", schema_hash="sha256:config-schema")
    db.add(version); db.flush()
    db.add_all([
        DatasetSchemaColumn(dataset_version_id=version.id, name="feature", position=0, dtype="float", nullable=False),
        DatasetSample(dataset_version_id=version.id, sample_id="sample-1", row_index=0, values={"feature": 1.0}),
    ])
    model_version, _source_artifact = _enabled_annotation_model(db, project, user, columns=[{"name": "label", "dtype": "object", "task": "classification"}])
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    try:
        headers = {"X-Request-ID": str(uuid.uuid4()), "Idempotency-Key": str(uuid.uuid4())}
        created = client.post("/api/annotation-tasks", headers=headers, json={"project_id": str(project.id), "dataset_version_id": str(version.id), "model_version_id": str(model_version.id), "mode": "automatic", "sample_scope": {"kind": "all"}, "configuration": {"strategy": "model"}})
        assert created.status_code == 201, created.text
        task_id = created.json()["id"]
        old_preview = client.post(f"/api/annotation-tasks/{task_id}/preview", json={"task_revision": 0, "config_hash": created.json()["task_snapshot"]["config_hash"]})
        assert old_preview.status_code == 202
        db.get(GenericAnnotationTask, uuid.UUID(task_id)).status = "failed"
        db.commit()
        updated = client.put(f"/api/annotation-tasks/{task_id}/configuration", json={"task_revision": 0, "visible_columns": ["feature"], "instructions": "updated", "configuration": {"strategy": "model"}})
        assert updated.status_code == 200, updated.text
        assert updated.json()["task_revision"] == 1
        assert updated.json()["task_snapshot"]["config_hash"] != created.json()["task_snapshot"]["config_hash"]
        revision_scope = db.query(AnnotationTaskScopeSample).filter_by(
            task_id=uuid.UUID(task_id),
            task_revision=1,
        ).order_by(AnnotationTaskScopeSample.row_index.asc()).all()
        assert [(item.sample_id, item.row_index) for item in revision_scope] == [("sample-1", 0)]
        refreshed = client.get(f"/api/annotation-tasks?project_id={project.id}")
        assert refreshed.status_code == 200
        assert refreshed.json()["items"][0]["task_revision"] == 1
        assert refreshed.json()["items"][0]["task_snapshot"]["config_hash"] == updated.json()["task_snapshot"]["config_hash"]
        invalid_visible_columns = client.put(
            f"/api/annotation-tasks/{task_id}/configuration",
            json={
                "task_revision": 1,
                "visible_columns": ["not-a-source-column"],
                "instructions": "updated",
                "configuration": {"strategy": "model"},
            },
        )
        assert invalid_visible_columns.status_code == 422
        assert invalid_visible_columns.json()["detail"]["code"] == "VISIBLE_COLUMN_INVALID"
        assert db.get(GenericAnnotationTask, uuid.UUID(task_id)).task_revision == 1
        stale = client.post(f"/api/annotation-tasks/{task_id}/execute", json={"task_revision": 0, "preview_id": old_preview.json()["preview_id"]})
        assert stale.status_code == 409
        assert stale.json()["detail"]["code"] == "TASK_REVISION_CONFLICT"
        new_preview = client.post(f"/api/annotation-tasks/{task_id}/preview", json={"task_revision": 1, "config_hash": updated.json()["task_snapshot"]["config_hash"]})
        assert new_preview.status_code == 202, new_preview.text
        assert new_preview.json()["task_revision"] == 1
    finally:
        app.dependency_overrides.clear(); db.close(); engine.dispose()


def test_discovery_task_configuration_update_allowed_before_decisions_blocked_after():
    """2026-12-04 用户裁定「一次新建意图无论失败重试多少次只落一个任务」：
    簇发现任务尚未产生持久化决策时允许原位更新发现参数（cluster_source/
    cluster_method）重跑发现；决策行落库后改发现配置仍被
    CLUSTER_DISCOVERY_IMMUTABLE 拒绝。"""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"discovery-reuse-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user); db.flush()
    project = Project(name="Discovery reuse project", owner_id=user.id)
    db.add(project); db.flush()
    version = DatasetVersion(project_id=project.id, operator_id=user.id, version=1, row_count=1, column_count=1, content_hash="sha256:discovery-data", schema_hash="sha256:discovery-schema")
    db.add(version); db.flush()
    db.add_all([
        DatasetSchemaColumn(dataset_version_id=version.id, name="feature", position=0, dtype="float", nullable=False),
        DatasetSample(dataset_version_id=version.id, sample_id="sample-1", row_index=0, values={"feature": 1.0}),
    ])
    model_version, _source_artifact = _enabled_annotation_model(db, project, user, columns=[{"name": "label", "dtype": "object", "task": "classification"}])
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    try:
        headers = {"X-Request-ID": str(uuid.uuid4()), "Idempotency-Key": str(uuid.uuid4())}
        created = client.post("/api/annotation-tasks", headers=headers, json={
            "project_id": str(project.id), "dataset_version_id": str(version.id),
            "model_version_id": str(model_version.id), "mode": "automatic",
            "sample_scope": {"kind": "all"},
            "configuration": {"clustering": True, "cluster_discovery": True, "cluster_method": "weighted_kmeans", "cluster_source": "model"},
        })
        assert created.status_code == 201, created.text
        task_id = created.json()["id"]
        db.get(GenericAnnotationTask, uuid.UUID(task_id)).status = "failed"
        db.commit()
        # 决策未落库：失败任务原位切换 cluster_source（model → raw）必须放行
        updated = client.put(f"/api/annotation-tasks/{task_id}/configuration", json={
            "task_revision": 0,
            "visible_columns": ["feature"],
            "instructions": "updated",
            "configuration": {"clustering": True, "cluster_discovery": True, "cluster_method": "weighted_kmeans", "cluster_source": "raw"},
        })
        assert updated.status_code == 200, updated.text
        assert updated.json()["task_snapshot"]["configuration"]["cluster_source"] == "raw"
        assert updated.json()["task_revision"] == 1

        # 决策落库后：改发现配置必须仍被 CLUSTER_DISCOVERY_IMMUTABLE 拒绝
        task_row = db.get(GenericAnnotationTask, uuid.UUID(task_id))
        artifact = AnnotationStrategyArtifact(
            task_id=task_row.id,
            task_revision=task_row.task_revision,
            config_hash=f"sha256:test-{uuid.uuid4().hex}",
            strategy="cluster",
            artifact={"configuration_complete": False, "cluster_artifact": {"assignments": {"sample-1": 0}}},
            created_by=user.id,
        )
        db.add(artifact)
        db.flush()
        db.add(AnnotationStrategyDecision(
            strategy_artifact_id=artifact.id,
            sample_id="sample-1",
            row_index=0,
            status="annotated",
            values={"label": "a"},
            provenance={},
            model_output={},
            cluster_id=0,
            matched_rule_ids=[],
            decision_hash="sha256:test-decision",
        ))
        db.commit()
        blocked = client.put(f"/api/annotation-tasks/{task_id}/configuration", json={
            "task_revision": updated.json()["task_revision"],
            "visible_columns": ["feature"],
            "instructions": "updated",
            "configuration": {"clustering": True, "cluster_discovery": True, "cluster_method": "weighted_kmeans", "cluster_source": "model"},
        })
        assert blocked.status_code == 422
        assert blocked.json()["detail"]["code"] == "CLUSTER_DISCOVERY_IMMUTABLE"
    finally:
        app.dependency_overrides.clear(); db.close(); engine.dispose()


def test_configuration_update_narrows_scope_to_strategy_hits_and_restores_full():
    """标注范围=仅策略命中：配置保存即把新 revision 冻结范围收窄到命中样本；
    切回全量时范围从初始 revision 恢复（上一 revision 可能已收窄）。"""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"scope-hits-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user); db.flush()
    project = Project(name="Scope hits project", owner_id=user.id)
    db.add(project); db.flush()
    version = DatasetVersion(project_id=project.id, operator_id=user.id, version=1, row_count=3, column_count=2, content_hash="sha256:scope-hits-data", schema_hash="sha256:scope-hits-schema")
    db.add(version); db.flush()
    db.add_all([
        DatasetSchemaColumn(dataset_version_id=version.id, name="feature", position=0, dtype="float", nullable=False),
        DatasetSchemaColumn(dataset_version_id=version.id, name="score", position=1, dtype="float", nullable=False),
        DatasetSample(dataset_version_id=version.id, sample_id="sample-1", row_index=0, values={"feature": 1.0, "score": 1.0}),
        DatasetSample(dataset_version_id=version.id, sample_id="sample-2", row_index=1, values={"feature": 2.0, "score": 2.0}),
        DatasetSample(dataset_version_id=version.id, sample_id="sample-3", row_index=2, values={"feature": 3.0, "score": 3.0}),
    ])
    model_version, _source_artifact = _enabled_annotation_model(db, project, user, columns=[{"name": "label", "dtype": "object", "task": "classification"}])
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)

    def scope_rows(revision):
        rows = db.query(AnnotationTaskScopeSample).filter_by(
            task_id=uuid.UUID(task_id), task_revision=revision,
        ).order_by(AnnotationTaskScopeSample.row_index.asc()).all()
        return [(item.sample_id, item.row_index) for item in rows]

    try:
        created = client.post("/api/annotation-tasks", headers={"X-Request-ID": str(uuid.uuid4()), "Idempotency-Key": str(uuid.uuid4())}, json={
            "project_id": str(project.id), "dataset_version_id": str(version.id),
            "model_version_id": str(model_version.id), "mode": "automatic",
            "sample_scope": {"kind": "all"}, "configuration": {"strategy": "model"},
        })
        assert created.status_code == 201, created.text
        task_id = created.json()["id"]
        assert scope_rows(0) == [("sample-1", 0), ("sample-2", 1), ("sample-3", 2)]
        db.get(GenericAnnotationTask, uuid.UUID(task_id)).status = "needs_review"
        db.commit()

        rule_config = {
            "clustering": True, "strategy": "rule", "annotation_scope": "strategy_hits",
            "rules": [{"id": "r1", "when": {"score": {"gte": 2}}, "values": {"label": "x"}}],
        }
        narrowed = client.put(f"/api/annotation-tasks/{task_id}/configuration", json={
            "task_revision": 0, "visible_columns": ["feature"], "configuration": rule_config,
        })
        assert narrowed.status_code == 200, narrowed.text
        assert narrowed.json()["task_revision"] == 1
        assert narrowed.json()["task_snapshot"]["configuration"]["annotation_scope"] == "strategy_hits"
        assert narrowed.json()["task_snapshot"]["scope"]["sample_count"] == 2
        # 新 revision 只冻结命中样本（保留源行号），初始 revision 仍为全量
        assert scope_rows(1) == [("sample-2", 1), ("sample-3", 2)]
        assert scope_rows(0) == [("sample-1", 0), ("sample-2", 1), ("sample-3", 2)]

        empty = client.put(f"/api/annotation-tasks/{task_id}/configuration", json={
            "task_revision": 1, "visible_columns": ["feature"],
            "configuration": {**rule_config, "rules": [{"id": "r1", "when": {"score": {"gte": 99}}, "values": {"label": "x"}}]},
        })
        assert empty.status_code == 422, empty.text
        assert empty.json()["detail"]["code"] == "ANNOTATION_SCOPE_EMPTY"

        full = client.put(f"/api/annotation-tasks/{task_id}/configuration", json={
            "task_revision": 1, "visible_columns": ["feature"],
            "configuration": {**rule_config, "annotation_scope": "all", "other_values": {"label": "x"}},
        })
        assert full.status_code == 200, full.text
        assert full.json()["task_revision"] == 2
        assert full.json()["task_snapshot"]["scope"]["sample_count"] == 3
        # 全量从初始 revision 恢复，而不是从已收窄的 revision 1 复制
        assert scope_rows(2) == [("sample-1", 0), ("sample-2", 1), ("sample-3", 2)]
    finally:
        app.dependency_overrides.clear(); db.close(); engine.dispose()


def test_model_output_task_accepts_renamed_label_schema_and_rejects_contract_mismatch():
    """2026-12-04 用户需求「弱监督=否的自动任务标签列名称可选修改」：非聚类自动
    任务可绑定与模型输出契约逐列同构（machine_key/值类型/枚举一致）的用户
    schema，仅 display_name（验收物理列名）可改名；键集合/类型/枚举不一致一律
    AUTOMATIC_SCHEMA_CONTRACT_MISMATCH 拒绝。"""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"rename-schema-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user); db.flush()
    project = Project(name="Rename schema project", owner_id=user.id)
    db.add(project); db.flush()
    version = DatasetVersion(project_id=project.id, operator_id=user.id, version=1, row_count=1, column_count=1, content_hash="sha256:rename-data", schema_hash="sha256:rename-schema")
    db.add(version); db.flush()
    db.add_all([
        DatasetSchemaColumn(dataset_version_id=version.id, name="feature", position=0, dtype="float", nullable=False),
        DatasetSample(dataset_version_id=version.id, sample_id="sample-1", row_index=0, values={"feature": 1.0}),
    ])
    model_version, _source_artifact = _enabled_annotation_model(db, project, user, columns=[
        {"name": "result", "dtype": "object", "task": "classification"},
        {"name": "score", "dtype": "int64", "task": "classification"},
    ])
    db.commit()

    def _schema(name: str, columns: list[dict]) -> LabelSchema:
        schema = LabelSchema(project_id=project.id, name=name, version=1, status="active", purpose="annotation")
        db.add(schema)
        db.flush()
        for ordinal, column in enumerate(columns):
            db.add(LabelColumn(schema_id=schema.id, ordinal=ordinal, **column))
        db.flush()
        return schema

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)

    def _create(label_schema_id):
        payload = {
            "project_id": str(project.id), "dataset_version_id": str(version.id),
            "model_version_id": str(model_version.id), "mode": "automatic",
            "sample_scope": {"kind": "all"},
            "configuration": {"clustering": False, "strategy": "model"},
        }
        if label_schema_id is not None:
            payload["label_schema_id"] = str(label_schema_id)
        create_headers = {"X-Request-ID": str(uuid.uuid4()), "Idempotency-Key": str(uuid.uuid4())}
        return client.post("/api/annotation-tasks", headers=create_headers, json=payload)

    try:
        # 契约同构 + 仅改名 display_name：放行，任务快照使用改名后的标签列
        renamed = _schema(f"renamed-{uuid.uuid4().hex[:6]}", [
            {"machine_key": "result", "display_name": "判定结果", "value_type": "string", "required": True},
            {"machine_key": "score", "display_name": "得分", "value_type": "int", "required": True},
        ])
        created = _create(renamed.id)
        assert created.status_code == 201, created.text
        label_columns = created.json()["task_snapshot"]["label_schema"]["columns"]
        names = {column["machine_key"]: column["display_name"] for column in label_columns}
        assert names == {"result": "判定结果", "score": "得分"}

        # machine_key 集合不一致：拒绝
        wrong_keys = _schema(f"wrong-keys-{uuid.uuid4().hex[:6]}", [
            {"machine_key": "label-1", "display_name": "判定结果", "value_type": "string", "required": True},
        ])
        mismatched = _create(wrong_keys.id)
        assert mismatched.status_code == 422, mismatched.text
        assert mismatched.json()["detail"]["code"] == "AUTOMATIC_SCHEMA_CONTRACT_MISMATCH"

        # 值类型与契约不一致：拒绝
        wrong_type = _schema(f"wrong-type-{uuid.uuid4().hex[:6]}", [
            {"machine_key": "result", "display_name": "判定结果", "value_type": "int", "required": True},
            {"machine_key": "score", "display_name": "得分", "value_type": "int", "required": True},
        ])
        typed = _create(wrong_type.id)
        assert typed.status_code == 422, typed.text
        assert typed.json()["detail"]["code"] == "AUTOMATIC_SCHEMA_CONTRACT_MISMATCH"

        # 不绑定 schema：维持原行为（后端按契约自动建 schema，沿用模型输出列名）
        default_created = _create(None)
        assert default_created.status_code == 201, default_created.text
        default_names = {column["machine_key"]: column["display_name"] for column in default_created.json()["task_snapshot"]["label_schema"]["columns"]}
        assert default_names == {"result": "result", "score": "score"}
    finally:
        app.dependency_overrides.clear(); db.close(); engine.dispose()


def test_model_less_automatic_clustering_task_creation():
    """2026-12-07 用户需求：原始数据列聚类完全不依赖模型——无模型也能创建
    自动簇发现任务（快照无模型键）；无模型+非 raw 来源仍拒绝。"""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"model-less-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user); db.flush()
    project = Project(name="Model less project", owner_id=user.id)
    db.add(project); db.flush()
    version = DatasetVersion(project_id=project.id, operator_id=user.id, version=1, row_count=1, column_count=2, content_hash="sha256:model-less-data", schema_hash="sha256:model-less-schema")
    db.add(version); db.flush()
    db.add_all([
        DatasetSchemaColumn(dataset_version_id=version.id, name="torque", position=0, dtype="float", nullable=False),
        DatasetSchemaColumn(dataset_version_id=version.id, name="angle", position=1, dtype="float", nullable=False),
        DatasetSample(dataset_version_id=version.id, sample_id="sample-1", row_index=0, values={"torque": 45.0, "angle": 1.2}),
    ])
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)

    def _create(configuration: dict):
        payload = {
            "project_id": str(project.id), "dataset_version_id": str(version.id),
            "mode": "automatic", "sample_scope": {"kind": "all"},
            "configuration": configuration,
        }
        create_headers = {"X-Request-ID": str(uuid.uuid4()), "Idempotency-Key": str(uuid.uuid4())}
        return client.post("/api/annotation-tasks", headers=create_headers, json=payload)

    try:
        # 无模型 + raw 簇发现：放行，快照不含任何模型键
        created = _create({"clustering": True, "cluster_discovery": True, "cluster_method": "weighted_kmeans", "cluster_source": "raw"})
        assert created.status_code == 201, created.text
        snapshot_configuration = created.json()["task_snapshot"]["configuration"]
        assert snapshot_configuration.get("cluster_source") == "raw"
        assert "model_version_id" not in snapshot_configuration
        assert "model_output_contract" not in snapshot_configuration

        # 无模型 + 模型特征空间：拒绝（模型必选）
        blocked = _create({"clustering": True, "cluster_discovery": True, "cluster_method": "weighted_kmeans", "cluster_source": "model"})
        assert blocked.status_code == 422, blocked.text
        assert blocked.json()["detail"]["code"] == "MODEL_VERSION_REQUIRED"

        # 无模型 + 不聚类（模型原始输出路径）：拒绝
        blocked_direct = _create({"clustering": False, "strategy": "model"})
        assert blocked_direct.status_code == 422, blocked_direct.text
        assert blocked_direct.json()["detail"]["code"] == "MODEL_VERSION_REQUIRED"
    finally:
        app.dependency_overrides.clear(); db.close(); engine.dispose()


def test_preview_detail_is_owner_scoped():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"detail-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user)
    db.flush()
    project = Project(name="Detail project", owner_id=user.id)
    db.add(project)
    db.flush()
    schema = LabelSchema(project_id=project.id, name="detail-labels", version=1, status="active")
    db.add(schema)
    db.flush()
    db.add(LabelColumn(schema_id=schema.id, machine_key="label", display_name="Label", ordinal=0, value_type="string"))
    task = GenericAnnotationTask(project_id=project.id, dataset_version_id=uuid.uuid4(), label_schema_id=schema.id, owner_id=user.id, mode="manual", status="draft", task_revision=0, sample_scope={"kind": "all", "sample_count": 0})
    db.add(task)
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    try:
        preview = client.post(f"/api/annotation-tasks/{task.id}/preview", json={"task_revision": 0, "config_hash": "sha256:detail"})
        assert preview.status_code == 202
        detail = client.get(f"/api/annotation-tasks/{task.id}/previews/{preview.json()['preview_id']}")
        assert detail.status_code == 200
        assert detail.json()["progress"] == 0
        assert detail.json()["status"] == "queued"
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_automatic_preview_detail_exposes_strategy_summary_without_sample_provenance(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"strategy-detail-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user)
    db.flush()
    project = Project(name="Strategy detail project", owner_id=user.id)
    db.add(project)
    db.flush()
    schema = LabelSchema(project_id=project.id, name="strategy-labels", version=1, status="active")
    db.add(schema)
    db.flush()
    db.add(LabelColumn(schema_id=schema.id, machine_key="label", display_name="Label", ordinal=0, value_type="string"))
    version = DatasetVersion(project_id=project.id, operator_id=user.id, version=1, row_count=1, column_count=1, content_hash="sha256:strategy-data", schema_hash="sha256:strategy-schema")
    db.add(version)
    db.flush()
    db.add_all([
        DatasetSchemaColumn(dataset_version_id=version.id, name="feature", position=0, dtype="float", nullable=False),
        DatasetSample(dataset_version_id=version.id, sample_id="strategy-sample", row_index=0, values={"feature": 1.0}),
    ])
    db.commit()
    task = GenericAnnotationTask(
        project_id=project.id,
        dataset_version_id=version.id,
        label_schema_id=schema.id,
        owner_id=user.id,
        mode="automatic",
        status="draft",
        task_revision=0,
        task_snapshot={
            "sample_ids": ["strategy-sample"],
            "visible_columns": ["feature"],
            "label_schema": {"columns": [{"machine_key": "label", "value_type": "string", "required": False}]},
                "configuration": {
                    "clustering": True,
                    "cluster_discovery": True,
                    "cluster_source": "model",
                    "feature_importance": [1.0],
                    "cluster_ids": {"strategy-sample": 0},
                    "model_outputs": {"strategy-sample": {"label": "a"}},
                },
        },
    )
    db.add(task)
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    try:
        preview = client.post(f"/api/annotation-tasks/{task.id}/preview", json={"task_revision": 0, "config_hash": "sha256:strategy-preview"})
        assert preview.status_code == 202, preview.text
        from app.tasks.annotation_preview_tasks import execute_annotation_preview
        monkeypatch.setattr("app.tasks.annotation_preview_tasks.SessionLocal", lambda: _SessionContext(db))
        execute_annotation_preview.run(str(task.id), preview.json()["preview_id"], str(user.id))
        detail = client.get(f"/api/annotation-tasks/{task.id}/previews/{preview.json()['preview_id']}")
        assert detail.status_code == 200, detail.text
        assert detail.json()["summary"]["strategy"] == "cluster_discovery"
        assert detail.json()["summary"]["needs_review_count"] == 0
        assert detail.json()["summary"]["configuration_complete"] is False
        assert detail.json()["summary"]["clusters"] == [{"cluster_id": 0, "sample_count": 1}]
        assert "provenance" not in detail.json()["summary"]
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_automatic_task_rejects_client_supplied_model_artifact():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"artifact-contract-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user)
    db.flush()
    project = Project(name="Artifact contract project", owner_id=user.id)
    other_project = Project(name="Other artifact project", owner_id=user.id)
    db.add_all([project, other_project])
    db.flush()
    version = DatasetVersion(project_id=project.id, operator_id=user.id, version=1, row_count=1, column_count=1, content_hash="sha256:artifact-contract", schema_hash="sha256:artifact-contract-schema")
    foreign_artifact = Artifact(project_id=other_project.id, name="foreign-model", type="model", storage_path="missing.joblib", format="joblib")
    db.add_all([version, foreign_artifact])
    db.flush()
    db.add(DatasetSchemaColumn(dataset_version_id=version.id, name="feature", position=0, dtype="float", nullable=False))
    db.add(DatasetSample(dataset_version_id=version.id, sample_id="artifact-contract-sample", row_index=0, values={"feature": 1.0}))
    model_version, _source_artifact = _enabled_annotation_model(db, project, user, columns=[{"name": "label", "dtype": "object", "task": "classification"}])
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    try:
        response = client.post(
            "/api/annotation-tasks",
            headers={"X-Request-ID": str(uuid.uuid4()), "Idempotency-Key": str(uuid.uuid4())},
            json={
                "project_id": str(project.id),
                "dataset_version_id": str(version.id),
                "model_version_id": str(model_version.id),
                "mode": "automatic",
                "sample_scope": {"kind": "all"},
                "configuration": {"model_artifact_id": str(foreign_artifact.id), "clustering": False, "strategy": "model"},
            },
        )
        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "AUTOMATIC_CONFIG_INTERNAL_FIELD"
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_automatic_task_rejects_invalid_strategy_before_persisting():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"strategy-contract-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user)
    db.flush()
    project = Project(name="Strategy contract project", owner_id=user.id)
    db.add(project)
    db.flush()
    version = DatasetVersion(
        project_id=project.id,
        operator_id=user.id,
        version=1,
        row_count=1,
        column_count=1,
        content_hash="sha256:strategy-contract",
        schema_hash="sha256:strategy-contract-schema",
    )
    db.add(version)
    db.flush()
    db.add_all([
        DatasetSchemaColumn(dataset_version_id=version.id, name="feature", position=0, dtype="float", nullable=False),
        DatasetSample(dataset_version_id=version.id, sample_id="strategy-contract-sample", row_index=0, values={"feature": 1.0}),
    ])
    model_version, _source_artifact = _enabled_annotation_model(db, project, user, columns=[{"name": "label", "dtype": "object", "task": "classification"}])
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    try:
        response = client.post(
            "/api/annotation-tasks",
            headers={"X-Request-ID": str(uuid.uuid4()), "Idempotency-Key": str(uuid.uuid4())},
            json={
                "project_id": str(project.id),
                "dataset_version_id": str(version.id),
                "model_version_id": str(model_version.id),
                "mode": "automatic",
                "sample_scope": {"kind": "all"},
                "configuration": {
                    "clustering": True,
                    "strategy": "cluster_rule",
                    "other_values": {},
                    "rules": [{"id": "rule-1", "when": {"column": "feature", "operator": "eq", "value": 1}, "values": {"label": "hit"}}],
                },
            },
        )
        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "WEAK_SUPERVISION_SCHEMA_REQUIRED"
        assert db.query(GenericAnnotationTask).count() == 0
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_cluster_discovery_task_creates_placeholder_schema_without_labels():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"discovery-create-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user)
    db.flush()
    project = Project(name="Discovery creation project", owner_id=user.id)
    db.add(project)
    db.flush()
    version = DatasetVersion(
        project_id=project.id,
        operator_id=user.id,
        version=1,
        row_count=1,
        column_count=1,
        content_hash="sha256:discovery-data",
        schema_hash="sha256:discovery-schema",
    )
    db.add(version)
    db.flush()
    db.add_all([
        DatasetSchemaColumn(dataset_version_id=version.id, name="feature", position=0, dtype="float", nullable=False),
        DatasetSample(dataset_version_id=version.id, sample_id="discovery-sample", row_index=0, values={"feature": 1.0}),
    ])
    model_version, _source_artifact = _enabled_annotation_model(db, project, user)
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    try:
        response = client.post(
            "/api/annotation-tasks",
            headers={"X-Request-ID": str(uuid.uuid4()), "Idempotency-Key": str(uuid.uuid4())},
            json={
                "project_id": str(project.id),
                "dataset_version_id": str(version.id),
                "model_version_id": str(model_version.id),
                "mode": "automatic",
                "sample_scope": {"kind": "all"},
                "configuration": {"clustering": True, "cluster_discovery": True},
            },
        )
        assert response.status_code == 201, response.text
        snapshot = response.json()["task_snapshot"]
        # Labels are defined after clustering: the task starts with an empty
        # placeholder schema that the strategy configuration step replaces.
        assert snapshot["label_schema"]["columns"] == []
        assert snapshot["configuration"]["cluster_discovery"] is True
        task_id = uuid.UUID(response.json()["id"])
        task = db.get(GenericAnnotationTask, task_id)
        assert task.label_schema_id is not None
        assert db.query(LabelColumn).filter(LabelColumn.schema_id == task.label_schema_id).count() == 0
        binding = db.query(AnnotationTaskLabel).filter_by(task_id=task_id).one()
        assert binding.schema_id == task.label_schema_id
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_cluster_discovery_task_rebinds_user_schema_with_strategy():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"discovery-rebind-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user)
    db.flush()
    project = Project(name="Discovery rebind project", owner_id=user.id)
    db.add(project)
    db.flush()
    version = DatasetVersion(
        project_id=project.id,
        operator_id=user.id,
        version=1,
        row_count=1,
        column_count=1,
        content_hash="sha256:rebind-data",
        schema_hash="sha256:rebind-schema",
    )
    db.add(version)
    db.flush()
    db.add_all([
        DatasetSchemaColumn(dataset_version_id=version.id, name="feature", position=0, dtype="float", nullable=False),
        DatasetSample(dataset_version_id=version.id, sample_id="rebind-sample", row_index=0, values={"feature": 1.0}),
    ])
    model_version, _source_artifact = _enabled_annotation_model(db, project, user)
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    try:
        created = client.post(
            "/api/annotation-tasks",
            headers={"X-Request-ID": str(uuid.uuid4()), "Idempotency-Key": str(uuid.uuid4())},
            json={
                "project_id": str(project.id),
                "dataset_version_id": str(version.id),
                "model_version_id": str(model_version.id),
                "mode": "automatic",
                "sample_scope": {"kind": "all"},
                "configuration": {"clustering": True, "cluster_discovery": True},
            },
        )
        assert created.status_code == 201, created.text
        task_id = created.json()["id"]
        original_hash = created.json()["task_snapshot"]["config_hash"]
        user_schema = LabelSchema(project_id=project.id, name="post-cluster-labels", version=1, status="active")
        db.add(user_schema)
        db.flush()
        db.add(LabelColumn(schema_id=user_schema.id, machine_key="fault", display_name="Fault", ordinal=0, value_type="string"))
        db.commit()
        updated = client.put(
            f"/api/annotation-tasks/{task_id}/configuration",
            json={
                "task_revision": 0,
                "label_schema_id": str(user_schema.id),
                "visible_columns": ["feature"],
                "configuration": {
                    "clustering": True,
                    "strategy": "rule",
                    "rules": [{"id": "rule-1", "when": {"feature": {"gt": 0}}, "values": {"fault": "hit"}}],
                    "other_values": {"fault": "fallback"},
                },
            },
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["task_revision"] == 1
        assert [column["machine_key"] for column in updated.json()["task_snapshot"]["label_schema"]["columns"]] == ["fault"]
        assert updated.json()["task_snapshot"]["config_hash"] != original_hash
        task = db.get(GenericAnnotationTask, uuid.UUID(task_id))
        assert task.label_schema_id == user_schema.id
        from app.services.annotation_task_state import current_annotation_task_snapshot
        frozen = current_annotation_task_snapshot(db, task)
        assert frozen["label_schema"]["columns"][0]["machine_key"] == "fault"
        binding = db.query(AnnotationTaskLabel).filter_by(task_id=uuid.UUID(task_id)).one()
        assert binding.schema_id == user_schema.id
        assert [column["machine_key"] for column in binding.schema_snapshot["columns"]] == ["fault"]
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_cluster_discovery_strategy_save_requires_label_schema():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"discovery-schema-required-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user)
    db.flush()
    project = Project(name="Discovery schema required project", owner_id=user.id)
    db.add(project)
    db.flush()
    version = DatasetVersion(
        project_id=project.id,
        operator_id=user.id,
        version=1,
        row_count=1,
        column_count=1,
        content_hash="sha256:schema-required-data",
        schema_hash="sha256:schema-required-schema",
    )
    db.add(version)
    db.flush()
    db.add_all([
        DatasetSchemaColumn(dataset_version_id=version.id, name="feature", position=0, dtype="float", nullable=False),
        DatasetSample(dataset_version_id=version.id, sample_id="schema-required-sample", row_index=0, values={"feature": 1.0}),
    ])
    model_version, _source_artifact = _enabled_annotation_model(db, project, user)
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    try:
        created = client.post(
            "/api/annotation-tasks",
            headers={"X-Request-ID": str(uuid.uuid4()), "Idempotency-Key": str(uuid.uuid4())},
            json={
                "project_id": str(project.id),
                "dataset_version_id": str(version.id),
                "model_version_id": str(model_version.id),
                "mode": "automatic",
                "sample_scope": {"kind": "all"},
                "configuration": {"clustering": True, "cluster_discovery": True},
            },
        )
        assert created.status_code == 201, created.text
        task_id = created.json()["id"]
        rejected = client.put(
            f"/api/annotation-tasks/{task_id}/configuration",
            json={
                "task_revision": 0,
                "visible_columns": ["feature"],
                "configuration": {
                    "clustering": True,
                    "strategy": "rule",
                    "rules": [{"id": "rule-1", "when": {"feature": {"gt": 0}}, "values": {"result": "hit"}}],
                    "other_values": {"result": "fallback"},
                },
            },
        )
        assert rejected.status_code == 422, rejected.text
        assert rejected.json()["detail"]["code"] == "LABEL_SCHEMA_REQUIRED"
        assert db.get(GenericAnnotationTask, uuid.UUID(task_id)).task_revision == 0
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_preview_creation_dispatches_in_celery_mode(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"dispatch-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user)
    db.flush()
    project = Project(name="Dispatch project", owner_id=user.id)
    db.add(project)
    db.flush()
    schema = LabelSchema(project_id=project.id, name="dispatch-labels", version=1, status="active")
    db.add(schema)
    db.flush()
    db.add(LabelColumn(schema_id=schema.id, machine_key="label", display_name="Label", ordinal=0, value_type="string"))
    task = GenericAnnotationTask(project_id=project.id, dataset_version_id=uuid.uuid4(), label_schema_id=schema.id, owner_id=user.id, mode="manual", status="draft", task_revision=0, sample_scope={"kind": "all", "sample_count": 0})
    db.add(task)
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    calls = []
    class Result:
        id = "celery-operation-1"
    monkeypatch.setattr("app.api.annotation_task_state.enqueue_annotation_preview", lambda *args: calls.append(args) or Result())
    monkeypatch.setattr("app.config.settings.task_backend", "celery")
    try:
        response = client.post(f"/api/annotation-tasks/{task.id}/preview", json={"task_revision": 0, "config_hash": "sha256:dispatch"})
        assert response.status_code == 202
        assert response.json()["dispatch_id"] == "celery-operation-1"
        repeated = client.post(f"/api/annotation-tasks/{task.id}/preview", json={"task_revision": 0, "config_hash": "sha256:dispatch"})
        assert repeated.status_code == 202
        assert calls == [(task.id, uuid.UUID(response.json()["preview_id"]), user.id)]
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_preview_list_hides_task_from_non_owner_and_supports_cursor():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    owner = User(username=f"owner-{uuid.uuid4().hex}", password_hash="hash")
    other = User(username=f"other-{uuid.uuid4().hex}", password_hash="hash")
    db.add_all([owner, other])
    db.flush()
    project = Project(name="Preview project", owner_id=owner.id)
    db.add(project)
    db.flush()
    schema = LabelSchema(project_id=project.id, name="preview-labels", version=1, status="active")
    db.add(schema)
    db.flush()
    db.add(LabelColumn(schema_id=schema.id, machine_key="label", display_name="Label", ordinal=0, value_type="string"))
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: owner
    client = TestClient(app)
    try:
        task_model = GenericAnnotationTask(project_id=project.id, dataset_version_id=uuid.uuid4(), label_schema_id=schema.id, owner_id=owner.id, mode="manual", status="draft", task_revision=0, sample_scope={"kind": "all", "sample_count": 0})
        db.add(task_model)
        db.commit()
        task = {"id": str(task_model.id)}
        for value in ("one", "two"):
            response = client.post(f"/api/annotation-tasks/{task['id']}/preview", json={"task_revision": 0, "config_hash": f"sha256:{value}"})
            assert response.status_code == 202
            db.flush()
        first = client.get(f"/api/annotation-tasks/{task['id']}/previews?limit=1")
        assert first.status_code == 200
        assert first.json()["next_cursor"]
        second = client.get(f"/api/annotation-tasks/{task['id']}/previews?limit=1&cursor={first.json()['next_cursor']}")
        assert second.status_code == 200
        assert second.json()["items"][0]["id"] != first.json()["items"][0]["id"]
        app.dependency_overrides[get_current_user] = lambda: other
        hidden = client.get(f"/api/annotation-tasks/{task['id']}/previews")
        assert hidden.status_code == 404
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_publish_route_returns_and_replays_durable_command_receipt():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"publish-route-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user)
    db.flush()
    project = Project(name="Publish route", owner_id=user.id)
    db.add(project)
    db.flush()
    schema = LabelSchema(project_id=project.id, name="publish-labels", version=1, status="active")
    db.add(schema)
    db.flush()
    db.add(LabelColumn(schema_id=schema.id, machine_key="label", display_name="Label", ordinal=0, value_type="string"))
    task = GenericAnnotationTask(
        project_id=project.id,
        dataset_version_id=uuid.uuid4(),
        label_schema_id=schema.id,
        owner_id=user.id,
        mode="manual",
        status="preview_ready",
        task_revision=0,
        sample_scope={"kind": "ids", "sample_ids": ["s-1"]},
        task_snapshot={"sample_ids": ["s-1"], "config_hash": "sha256:publish-route"},
    )
    db.add(task)
    db.flush()
    preview = AnnotationTaskPreview(
        task_id=task.id,
        task_revision=0,
        config_hash="sha256:publish-route",
        status="completed",
        progress=100,
        created_by=user.id,
        summary={"configuration_complete": True, "needs_review_count": 0},
    )
    db.add(preview)
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    request_id = str(uuid.uuid4())
    headers = {"X-Request-ID": request_id, "Idempotency-Key": "publish-route-key"}
    try:
        first = client.post(
            f"/api/annotation-tasks/{task.id}/publish",
            headers=headers,
            json={"task_revision": 0, "preview_id": str(preview.id)},
        )
        assert first.status_code == 202, first.text
        assert first.json()["status"] == "awaiting_annotation"
        assert first.json()["operation_id"]

        repeated = client.post(
            f"/api/annotation-tasks/{task.id}/publish",
            headers=headers,
            json={"task_revision": 0, "preview_id": str(preview.id)},
        )
        assert repeated.status_code == 202, repeated.text
        assert repeated.json() == first.json()

        conflict = client.post(
            f"/api/annotation-tasks/{task.id}/publish",
            headers=headers,
            json={"task_revision": 1, "preview_id": str(preview.id)},
        )
        assert conflict.status_code == 409
        assert conflict.json()["detail"]["code"] == "IDEMPOTENCY_CONFLICT"
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_generic_task_name_round_trip_and_configuration_update():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"name-roundtrip-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user)
    db.flush()
    project = Project(name="Name round trip", owner_id=user.id)
    db.add(project)
    db.flush()
    schema = LabelSchema(project_id=project.id, name="name-labels", version=1, status="active")
    db.add(schema)
    db.flush()
    db.add(LabelColumn(schema_id=schema.id, machine_key="label", display_name="Label", ordinal=0, value_type="string"))
    version = DatasetVersion(project_id=project.id, operator_id=user.id, version=1, row_count=2, column_count=2, content_hash="sha256:data", schema_hash="sha256:schema")
    db.add(version)
    db.flush()
    db.add_all([
        DatasetSchemaColumn(dataset_version_id=version.id, name="feature", position=0, dtype="float", nullable=False),
        DatasetSchemaColumn(dataset_version_id=version.id, name="label", position=1, dtype="string", nullable=True),
        DatasetSample(dataset_version_id=version.id, sample_id="sample-1", row_index=0, values={"feature": 1.0}),
        DatasetSample(dataset_version_id=version.id, sample_id="sample-2", row_index=1, values={"feature": 2.0}),
    ])
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    try:
        created = client.post(
            "/api/annotation-tasks",
            headers={"X-Request-ID": str(uuid.uuid4()), "Idempotency-Key": f"name-{uuid.uuid4()}"},
            json={
                "project_id": str(project.id),
                "dataset_version_id": str(version.id),
                "label_schema_id": str(schema.id),
                "name": "  Q3 复检任务  ",
                "completion_criteria": "全部样本必填标签填写完整",
                "due_at": "2026-09-30T23:59:59+00:00",
                "mode": "manual",
                "sample_scope": {"kind": "all"},
            },
        )
        assert created.status_code == 201, created.text
        assert created.json()["name"] == "Q3 复检任务"
        assert created.json()["completion_criteria"] == "全部样本必填标签填写完整"
        assert created.json()["due_at"] is not None
        assert created.json()["due_at"].startswith("2026-09-30")
        assert created.json()["task_snapshot"]["completion_criteria"] == "全部样本必填标签填写完整"
        task_id = created.json()["id"]

        listed = client.get("/api/annotation-tasks", params={"project_id": str(project.id)})
        assert listed.status_code == 200, listed.text
        items = listed.json()["items"]
        assert [item["name"] for item in items] == ["Q3 复检任务"]
        assert items[0]["created_at"]
        assert items[0]["completion_criteria"] == "全部样本必填标签填写完整"
        assert items[0]["due_at"] is not None

        updated = client.put(
            f"/api/annotation-tasks/{task_id}/configuration",
            json={
                "task_revision": 0,
                "name": "Q3 复检任务 v2",
                "visible_columns": ["feature"],
                "instructions": "updated",
                "completion_criteria": "全部样本标签经复核",
                "due_at": "2026-10-15T23:59:59+00:00",
                "configuration": {},
            },
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["name"] == "Q3 复检任务 v2"
        assert updated.json()["completion_criteria"] == "全部样本标签经复核"
        assert updated.json()["due_at"] is not None
        assert updated.json()["due_at"].startswith("2026-10-15")
        assert updated.json()["task_revision"] == 1
        assert updated.json()["status"] == "draft"
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_generic_task_name_collisions_get_suffixed_suffix():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    user = User(username=f"name-collision-{uuid.uuid4().hex}", password_hash="hash")
    db.add(user)
    db.flush()
    project = Project(name="Name collisions", owner_id=user.id)
    db.add(project)
    db.flush()
    schema = LabelSchema(project_id=project.id, name="collision-labels", version=1, status="active")
    db.add(schema)
    db.flush()
    db.add(LabelColumn(schema_id=schema.id, machine_key="label", display_name="Label", ordinal=0, value_type="string"))
    version = DatasetVersion(project_id=project.id, operator_id=user.id, version=1, row_count=1, column_count=1, content_hash="sha256:data", schema_hash="sha256:schema")
    db.add(version)
    db.flush()
    db.add_all([
        DatasetSchemaColumn(dataset_version_id=version.id, name="feature", position=0, dtype="float", nullable=False),
        DatasetSample(dataset_version_id=version.id, sample_id="sample-1", row_index=0, values={"feature": 1.0}),
    ])
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)

    def create_task(name: str):
        response = client.post(
            "/api/annotation-tasks",
            headers={"X-Request-ID": str(uuid.uuid4()), "Idempotency-Key": f"collision-{uuid.uuid4()}"},
            json={
                "project_id": str(project.id),
                "dataset_version_id": str(version.id),
                "label_schema_id": str(schema.id),
                "name": name,
                "mode": "manual",
                "sample_scope": {"kind": "all"},
            },
        )
        assert response.status_code == 201, response.text
        return response.json()

    try:
        first = create_task("复检任务")
        assert first["name"] == "复检任务"
        # Duplicate names within the same project get an auto-suffix.
        second = create_task("复检任务")
        assert second["name"] == "复检任务-2"
        third = create_task("复检任务")
        assert third["name"] == "复检任务-3"
        # Renaming to an occupied name is suffixed as well, and renaming to
        # the task's own name stays stable.
        renamed = client.put(
            f"/api/annotation-tasks/{third['id']}/configuration",
            json={
                "task_revision": 0,
                "name": "复检任务",
                "visible_columns": ["feature"],
                "instructions": "",
                "completion_criteria": "",
                "due_at": None,
                "configuration": {},
            },
        )
        assert renamed.status_code == 200, renamed.text
        # 复检任务 and 复检任务-2 are taken by other tasks, so the rename
        # falls through to the task's own current name 复检任务-3.
        assert renamed.json()["name"] == "复检任务-3"
        keep = client.put(
            f"/api/annotation-tasks/{second['id']}/configuration",
            json={
                "task_revision": 0,
                "name": "复检任务-2",
                "visible_columns": ["feature"],
                "instructions": "",
                "completion_criteria": "",
                "due_at": None,
                "configuration": {},
            },
        )
        assert keep.status_code == 200, keep.text
        assert keep.json()["name"] == "复检任务-2"
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()
