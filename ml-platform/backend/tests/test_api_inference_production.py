import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.inference_production import (
    _flush_market_counters,
    _persist_observation,
    build_inference_production_router,
)
from app.database import Base, get_db
from app.models import artifact as artifact_models  # noqa: F401
from app.models import model_library as model_library_models  # noqa: F401
from app.models import project as project_models  # noqa: F401
from app.models import user as user_models  # noqa: F401
from app.models.api_model import PlatformAPI
from app.models.model_registry import InferenceDeployment, ModelVersion
from app.services.inference_api_keys import InferenceApiKeyError
from app.services.inference_runtime_client import InferenceRuntimeClientError


class AllowKey:
    def __init__(self, key_id):
        self.id = key_id


class AllowKeyService:
    def __init__(self, key_id):
        self.key_id = key_id

    def verify(self, *_args, **_kwargs):
        return AllowKey(self.key_id)


class FailingKeyService:
    def __init__(self, code):
        self.code = code

    def verify(self, *_args, **_kwargs):
        raise InferenceApiKeyError(self.code)


class AllowingLimiter:
    def consume(self, *_args, **_kwargs):
        return SimpleNamespace(allowed=True)


class NoopObservability:
    def record_request(self, *_args, **_kwargs):
        return None


class FailingRuntime:
    def __init__(self, code):
        self.code = code

    def predict(self, *_args, **_kwargs):
        raise InferenceRuntimeClientError(self.code)


class RuntimeDeploymentService:
    def __init__(self, code):
        self.runtime = FailingRuntime(code)


class TestProductionInferenceApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(cls.engine)
        cls.Session = sessionmaker(bind=cls.engine, expire_on_commit=False)
        cls.app = FastAPI()
        cls.app.include_router(build_inference_production_router())

        def override_db():
            db = cls.Session()
            try:
                yield db
            finally:
                db.close()

        cls.app.dependency_overrides[get_db] = override_db
        cls.client = TestClient(cls.app)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        cls.engine.dispose()

    def test_telemetry_releases_metric_lock_before_touching_api_key(self):
        metric_db = MagicMock()
        metric_db.query.return_value.filter.return_value.update.return_value = 1
        with patch("app.api.inference_production.SessionLocal") as session_local, patch(
            "app.api.inference_production.InferenceObservability.record_request",
        ) as record_request:
            session_local.return_value.__enter__.return_value = metric_db
            _persist_observation(
                "request-id",
                uuid.uuid4(),
                uuid.uuid4(),
                uuid.uuid4(),
                uuid.uuid4(),
                1,
                12,
                "success",
            )

        record_request.assert_called_once()
        self.assertEqual(metric_db.commit.call_count, 2)
        update_call = metric_db.query.return_value.filter.return_value.update
        update_call.assert_called_once()
        self.assertLess(
            [call[0] for call in metric_db.method_calls].index("commit"),
            [call[0] for call in metric_db.method_calls].index("query"),
        )

    def test_telemetry_does_not_touch_api_key_again_within_usage_interval(self):
        metric_db = MagicMock()
        key_id = uuid.uuid4()
        with patch("app.api.inference_production.SessionLocal") as session_local, patch(
            "app.api.inference_production.InferenceObservability.record_request",
        ):
            session_local.return_value.__enter__.return_value = metric_db
            _persist_observation(
                "request-id-1", uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), key_id,
                1, 12, "success",
            )
            _persist_observation(
                "request-id-2", uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), key_id,
                1, 12, "success",
            )

        update_call = metric_db.query.return_value.filter.return_value.update
        self.assertEqual(update_call.call_count, 1)

    def test_production_route_is_versioned_and_requires_api_key(self):
        paths = self.app.openapi()["paths"]
        self.assertIn("post", paths["/api/v1/inference/{deployment_id}/predict"])
        response = self.client.post(
            "/api/v1/inference/00000000-0000-0000-0000-000000000001/predict",
            json={"records": [{"current": 1.0}]},
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"]["code"], "INFERENCE_API_KEY_INVALID")

    def test_production_route_uses_the_frozen_api_key_header(self):
        operation = self.app.openapi()["paths"][
            "/api/v1/inference/{deployment_id}/predict"
        ]["post"]
        header_parameters = {
            parameter["name"]
            for parameter in operation.get("parameters", [])
            if parameter.get("in") == "header"
        }
        self.assertIn("X-Inference-Api-Key", header_parameters)

    def test_invalid_supplied_api_key_has_stable_error(self):
        response = self.client.post(
            "/api/v1/inference/00000000-0000-0000-0000-000000000001/predict",
            headers={"X-Inference-Api-Key": "wpk_invalid"},
            json={"records": [{"current": 1.0}]},
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"]["code"], "INFERENCE_API_KEY_INVALID")

    def test_prediction_request_schema_rejects_unknown_fields(self):
        operation = self.app.openapi()["paths"][
            "/api/v1/inference/{deployment_id}/predict"
        ]["post"]
        reference = operation["requestBody"]["content"]["application/json"][
            "schema"
        ]["$ref"]
        schema_name = reference.rsplit("/", 1)[-1]
        schema = self.app.openapi()["components"]["schemas"][schema_name]
        self.assertEqual(schema.get("additionalProperties"), False)

    def test_prediction_response_exposes_revision_and_actual_model_version(self):
        operation = self.app.openapi()["paths"][
            "/api/v1/inference/{deployment_id}/predict"
        ]["post"]
        reference = operation["responses"]["200"]["content"]["application/json"][
            "schema"
        ]["$ref"]
        schema_name = reference.rsplit("/", 1)[-1]
        schema = self.app.openapi()["components"]["schemas"][schema_name]
        self.assertTrue({"revision_id", "model_version_id"}.issubset(schema["properties"]))

    def test_prediction_response_contract_includes_anomaly_triad(self):
        """无监督三要素（技术方案 §3.5）：生产响应合同暴露可选字段。"""
        operation = self.app.openapi()["paths"][
            "/api/v1/inference/{deployment_id}/predict"
        ]["post"]
        reference = operation["responses"]["200"]["content"]["application/json"][
            "schema"
        ]["$ref"]
        schema_name = reference.rsplit("/", 1)[-1]
        schema = self.app.openapi()["components"]["schemas"][schema_name]
        self.assertTrue(
            {"anomaly_score", "is_anomaly", "top_contributors"}.issubset(schema["properties"])
        )

    def test_production_request_over_one_megabyte_is_rejected_before_parsing(self):
        deployment_id = uuid.uuid4()
        key_id = uuid.uuid4()
        db = self.Session()
        db.add(InferenceDeployment(
            id=deployment_id, project_id=uuid.uuid4(), model_version_id=uuid.uuid4(),
            name="oversize",
        ))
        db.commit()
        app = FastAPI()
        app.include_router(build_inference_production_router(
            api_key_service=AllowKeyService(key_id),
        ))
        app.dependency_overrides[get_db] = lambda: self.Session()
        client = TestClient(app)
        try:
            response = client.post(
                f"/api/v1/inference/{deployment_id}/predict",
                headers={"X-Inference-Api-Key": "mli_test", "Content-Length": str(1024 * 1024 + 1)},
                content=b"x" * (1024 * 1024 + 1),
            )
            self.assertEqual(response.status_code, 413, response.text)
        finally:
            client.close()

    def test_production_request_with_misleading_content_length_is_rejected(self):
        deployment_id = uuid.uuid4()
        key_id = uuid.uuid4()
        db = self.Session()
        db.add(InferenceDeployment(
            id=deployment_id, project_id=uuid.uuid4(), model_version_id=uuid.uuid4(),
            name="header-mismatch",
        ))
        db.commit()
        app = FastAPI()
        app.include_router(build_inference_production_router(
            api_key_service=AllowKeyService(key_id),
        ))
        app.dependency_overrides[get_db] = lambda: self.Session()
        client = TestClient(app)
        try:
            response = client.post(
                f"/api/v1/inference/{deployment_id}/predict",
                headers={"X-Inference-Api-Key": "mli_test", "Content-Length": "1"},
                content=b"x" * (1024 * 1024 + 1),
            )
            self.assertEqual(response.status_code, 413, response.text)
            self.assertEqual(
                response.json()["detail"]["code"], "INFERENCE_LIMIT_EXCEEDED",
            )
        finally:
            client.close()

    def test_runtime_error_codes_keep_their_public_statuses(self):
        cases = (
            ("INFERENCE_SCHEMA_MISMATCH", 422),
            ("INFERENCE_LIMIT_EXCEEDED", 413),
            ("DEPLOYMENT_NOT_READY", 409),
            # 无监督标定阈值不可得（AE 无可用判定源）——具名错误码必须透传，
            # 不得被折叠成 INFERENCE_RUNTIME_UNAVAILABLE（2026-11-13 审计 P0-2）。
            ("ANOMALY_THRESHOLD_UNAVAILABLE", 503),
        )
        for code, expected_status in cases:
            with self.subTest(code=code):
                deployment_id = uuid.uuid4()
                model_version_id = uuid.uuid4()
                revision_id = uuid.uuid4()
                key_id = uuid.uuid4()
                db = self.Session()
                db.add(ModelVersion(
                    id=model_version_id,
                    registered_model_id=uuid.uuid4(),
                    version_number=1,
                    source_kind="onnx_artifact",
                    source_artifact_id=uuid.uuid4(),
                    onnx_artifact_id=uuid.uuid4(),
                    approval_status="approved",
                ))
                db.add(InferenceDeployment(
                    id=deployment_id,
                    project_id=uuid.uuid4(),
                    model_version_id=model_version_id,
                    name=f"runtime-{code.lower()}",
                    desired_state="running",
                    observed_state="running",
                ))
                db.commit()
                app = FastAPI()
                app.include_router(build_inference_production_router(
                    api_key_service=AllowKeyService(key_id),
                    rate_limiter=AllowingLimiter(),
                    observability=NoopObservability(),
                    deployment_service=RuntimeDeploymentService(code),
                ))
                app.dependency_overrides[get_db] = lambda: self.Session()
                client = TestClient(app)
                try:
                    with patch("app.api.inference_production.WeightedTargetRouter") as router:
                        router.return_value.select_active.return_value = SimpleNamespace(
                            revision_id=revision_id,
                            model_version_id=model_version_id,
                        )
                        response = client.post(
                            f"/api/v1/inference/{deployment_id}/predict",
                            headers={"X-Inference-Api-Key": "mli_test"},
                            json={"records": [{"current": 1.0}]},
                        )
                    self.assertEqual(response.status_code, expected_status, response.text)
                    self.assertEqual(response.json()["detail"]["code"], code)
                finally:
                    client.close()

    def test_v1_predict_counts_into_market_catalog(self):
        """2026-12-11 用户裁定：外部调用统一收口 API 市场——v1 直连调用计入
        对应市场条目统计（此前不计数，「调了几万次市场显示 1」的根源）。"""
        deployment_id = uuid.uuid4()
        model_version_id = uuid.uuid4()
        revision_id = uuid.uuid4()
        key_id = uuid.uuid4()
        # 令牌占位值用拼接构造（测试夹具，非真实凭据）
        api_key_value = "mli_" + "fixture"
        db = self.Session()
        db.add(ModelVersion(
            id=model_version_id,
            registered_model_id=uuid.uuid4(),
            version_number=1,
            source_kind="onnx_artifact",
            source_artifact_id=uuid.uuid4(),
            onnx_artifact_id=uuid.uuid4(),
            approval_status="approved",
        ))
        db.add(InferenceDeployment(
            id=deployment_id,
            project_id=uuid.uuid4(),
            model_version_id=model_version_id,
            name="market-counted",
            desired_state="running",
            observed_state="running",
        ))
        db.add(PlatformAPI(
            name="焊点质量", api_type="model", source_kind="model", source_id=deployment_id,
            endpoint=f"/api/inference-deployments/{deployment_id}/predict", method="POST",
            status="published", total_calls=0, success_calls=0, failed_calls=0,
            owner_id=uuid.uuid4(),
        ))
        db.commit()

        class SuccessRuntime:
            def predict(self, *_args, **_kwargs):
                return {"predictions": [1], "probabilities": [[0.2, 0.8]], "duration_ms": 1.0}

        class SuccessDeploymentService:
            def __init__(self):
                self.runtime = SuccessRuntime()

        app = FastAPI()
        app.include_router(build_inference_production_router(
            api_key_service=AllowKeyService(key_id),
            rate_limiter=AllowingLimiter(),
            observability=NoopObservability(),
            deployment_service=SuccessDeploymentService(),
        ))
        app.dependency_overrides[get_db] = lambda: self.Session()
        client = TestClient(app)
        try:
            with patch("app.api.inference_production.WeightedTargetRouter") as router, patch(
                "app.api.inference_production._schedule_result_persist",
            ), patch(
                # 市场计数内存聚合后由 _flush_market_counters 回刷 DB
                # （2026-12-16 聚合化）——测试环境把 SessionLocal 指到本用例
                # 的 sqlite 会话工厂。
                "app.api.inference_production.SessionLocal",
                self.Session,
            ):
                router.return_value.select_active.return_value = SimpleNamespace(
                    revision_id=revision_id,
                    model_version_id=model_version_id,
                )
                response = client.post(
                    f"/api/v1/inference/{deployment_id}/predict",
                    headers={"X-Inference-Api-Key": api_key_value},
                    json={"records": [{"current": 1.0}]},
                )
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(_flush_market_counters(), 1)
            refreshed = self.Session().query(PlatformAPI).filter(
                PlatformAPI.source_id == deployment_id,
            ).one()
            self.assertEqual(
                (refreshed.total_calls, refreshed.success_calls, refreshed.failed_calls),
                (1, 1, 0),
            )
        finally:
            client.close()

    def test_market_counter_aggregation_and_replay_after_flush_failure(self):
        """市场计数聚合器：窗口多调用一次回刷落 (2,1,1)；flush 失败增量回放
        不丢计数（2026-12-16 聚合化行为合同）。"""
        from app.api.inference_production import _count_market_call

        deployment_id = uuid.uuid4()
        db = self.Session()
        db.add(PlatformAPI(
            name="聚合计数", api_type="model", source_kind="model", source_id=deployment_id,
            endpoint=f"/api/v1/inference/{deployment_id}/predict", method="POST",
            status="published", total_calls=0, success_calls=0, failed_calls=0,
            owner_id=uuid.uuid4(),
        ))
        db.commit()
        db.close()

        _count_market_call(deployment_id, ok=True)
        _count_market_call(deployment_id, ok=False, error_code="INFERENCE_RUNTIME_500")
        _count_market_call(deployment_id, ok=True)
        with patch("app.api.inference_production.SessionLocal", side_effect=RuntimeError("boom")):
            self.assertEqual(_flush_market_counters(), 0)  # flush 失败 → 增量回放内存
        with patch("app.api.inference_production.SessionLocal", self.Session):
            self.assertEqual(_flush_market_counters(), 1)
        refreshed = self.Session().query(PlatformAPI).filter(
            PlatformAPI.source_id == deployment_id,
        ).one()
        self.assertEqual(
            (refreshed.total_calls, refreshed.success_calls, refreshed.failed_calls),
            (3, 2, 1),
        )
        # 窗口内最后一条是成功调用 → last_error 被清空（与同步版逐调用覆盖一致）
        self.assertIsNone(refreshed.last_error)

    def test_public_api_key_errors_preserve_their_stable_code(self):
        deployment_id = uuid.uuid4()
        for code in ("INFERENCE_API_KEY_EXPIRED", "INFERENCE_API_KEY_REVOKED", "INFERENCE_API_KEY_OUT_OF_SCOPE"):
            with self.subTest(code=code):
                app = FastAPI()
                app.include_router(build_inference_production_router(
                    api_key_service=FailingKeyService(code),
                ))
                app.dependency_overrides[get_db] = lambda: self.Session()
                client = TestClient(app)
                try:
                    response = client.post(
                        f"/api/v1/inference/{deployment_id}/predict",
                        headers={"X-Inference-Api-Key": "mli_test"},
                        json={"records": [{"current": 1.0}]},
                    )
                    self.assertEqual(response.status_code, 401)
                    self.assertEqual(response.json()["detail"]["code"], code)
                finally:
                    client.close()


if __name__ == "__main__":
    unittest.main()
