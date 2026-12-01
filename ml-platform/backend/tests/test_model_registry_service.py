import io
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import joblib
import numpy as np
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sklearn.linear_model import LogisticRegression

from app.database import Base
from app.models.artifact import Artifact
from app.models.experiment import Experiment
from app.models.model_library import ModelLibrary
from app.models.model_registry import ModelCard, ModelVersion, RegisteredModel
from app.models.project import Project
from app.models.training import TrainingJob
from app.models.user import User
from app.services.artifact_service import ArtifactAccessError, ArtifactService
from app.services.model_registry import ModelRegistryError, ModelRegistryService
from app.services.onnx_conversion import ConversionError, ConversionResult
from app.storage.local import LocalStorage


class TestModelRegistryService(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.engine = create_engine("sqlite:///:memory:")

        @event.listens_for(self.engine, "connect")
        def enable_foreign_keys(connection, _record):
            connection.execute("PRAGMA foreign_keys=ON")

        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.Session()
        self.owner = User(username="registry-service-owner", password_hash="hash")
        self.db.add(self.owner)
        self.db.flush()
        self.project = Project(name="Registry service", owner_id=self.owner.id)
        self.other_project = Project(name="Other registry", owner_id=self.owner.id)
        self.db.add_all([self.project, self.other_project])
        self.db.flush()
        self.storage = LocalStorage(self.root / "storage")
        self.artifacts = ArtifactService(self.db, self.storage)
        self.service = ModelRegistryService(
            artifact_service=self.artifacts,
            converter=self._fake_converter,
            validator=self._fake_validator,
        )
        self.model = self.service.create_registered_model(
            self.db,
            project_id=self.project.id,
            actor_id=self.owner.id,
            name="Weld Fault",
            description="Classifier",
        )
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()
        self.temporary.cleanup()

    @staticmethod
    def _result(destination: Path, feature_schema=None, output_schema=None):
        return ConversionResult(
            input_names=("features",),
            output_names=("label", "probabilities"),
            opset=17,
            sha256="b" * 64,
            size=destination.stat().st_size,
            converter="test-converter",
            feature_schema=feature_schema or [
                {"name": "current", "dtype": "float64"},
                {"name": "voltage", "dtype": "float64"},
            ],
            output_schema=output_schema or {
                "name": "fault", "dtype": "int64", "task": "classification",
            },
        )

    def _fake_converter(self, source, destination, **_kwargs):
        destination.write_bytes(b"valid-onnx")
        return self._result(destination)

    def _fake_validator(self, path, feature_schema, output_schema):
        return self._result(path, feature_schema, output_schema)

    def _platform_source(self, project=None):
        project = project or self.project
        job = TrainingJob(
            project_id=project.id,
            user_id=self.owner.id,
            name=f"training-{uuid.uuid4().hex}",
            status="completed",
            feature_schema=[
                {"name": "current", "dtype": "float64"},
                {"name": "voltage", "dtype": "float64"},
            ],
            target_schema={
                "name": "fault", "dtype": "int64", "task": "classification",
            },
        )
        self.db.add(job)
        self.db.flush()
        source_path = self.root / f"{job.id}.joblib"
        fitted = LogisticRegression().fit(
            np.asarray([[0.0, 0.0], [1.0, 1.0]]), np.asarray([0, 1]),
        )
        joblib.dump({
            "model": fitted,
            "feature_schema": job.feature_schema,
            "target_schema": job.target_schema,
        }, source_path)
        artifact = self.artifacts.create_from_file(
            project.id,
            source_path,
            source_path.name,
            "model",
            metadata={"source": "training", "training_job_id": str(job.id)},
            commit=False,
        )
        library = ModelLibrary(
            name=job.name,
            project_id=project.id,
            owner_id=self.owner.id,
            status="completed",
            framework="scikit-learn",
            backbone="LogisticRegression",
            metrics={"accuracy": 0.95},
            format="joblib",
            training_job_id=job.id,
            model_artifact_id=artifact.id,
        )
        self.db.add(library)
        self.db.flush()
        job.model_artifact_id = artifact.id
        job.model_library_id = library.id
        self.db.commit()
        return library, artifact

    def test_stream_upload_enforces_limit_and_records_integrity(self):
        artifact = self.artifacts.create_from_stream(
            self.project.id,
            io.BytesIO(b"onnx-payload"),
            "model.onnx",
            "model",
            metadata={"source": "upload"},
            max_bytes=64,
        )
        self.assertEqual(artifact.file_size, 12)
        self.assertEqual(len(artifact.metadata_["sha256"]), 64)
        self.assertTrue(self.storage.exists(artifact.storage_uri))

        with self.assertRaises(ArtifactAccessError):
            self.artifacts.create_from_stream(
                self.project.id,
                io.BytesIO(b"too-large"),
                "large.onnx",
                "model",
                max_bytes=4,
            )

    def test_platform_source_requires_training_provenance(self):
        library, artifact = self._platform_source()
        artifact.metadata_ = {"source": "upload"}
        self.db.commit()

        with self.assertRaises(ModelRegistryError) as raised:
            self.service.register_platform_version(
                self.db,
                model_id=self.model.id,
                source_model_library_id=library.id,
                actor_id=self.owner.id,
            )
        self.assertEqual(raised.exception.code, "MODEL_SOURCE_UNTRUSTED")

    def test_approve_enables_lifecycle_and_heals_legacy_approved_rows(self):
        library, _artifact = self._platform_source()
        version = self.service.register_platform_version(
            self.db,
            model_id=self.model.id,
            source_model_library_id=library.id,
            actor_id=self.owner.id,
        )
        self.db.commit()

        approved = self.service.approve(self.db, version.id, self.owner.id, "ok")
        self.assertEqual(approved.approval_status, "approved")
        self.assertEqual(approved.lifecycle_state, "enabled")

        # Legacy row approved through the pre-lifecycle path: a repeated
        # approve() call heals it to enabled.
        approved.lifecycle_state = "pending_review"
        self.db.commit()
        healed = self.service.approve(self.db, version.id, self.owner.id)
        self.assertEqual(healed.lifecycle_state, "enabled")

        # Explicitly disabled versions keep their state.
        healed.lifecycle_state = "disabled"
        self.db.commit()
        unchanged = self.service.approve(self.db, version.id, self.owner.id)
        self.assertEqual(unchanged.lifecycle_state, "disabled")

    def test_automl_artifact_only_result_registers_with_lineage(self):
        job = TrainingJob(
            project_id=self.project.id,
            user_id=self.owner.id,
            name=f"automl-{uuid.uuid4().hex}",
            status="completed",
            dataset_artifact_id=None,
        )
        self.db.add(job)
        self.db.flush()
        source_path = self.root / f"{job.id}-automl.joblib"
        fitted = LogisticRegression().fit(
            np.asarray([[0.0, 0.0], [1.0, 1.0]]), np.asarray([0, 1]),
        )
        joblib.dump({
            "model": fitted,
            "feature_schema": [{"name": "x", "dtype": "float64"}],
            "target_schema": {"name": "y", "dtype": "int64", "task": "classification"},
        }, source_path)
        artifact = self.artifacts.create_from_file(
            self.project.id,
            source_path,
            source_path.name,
            "model",
            metadata={"source": "automl", "training_job_id": str(job.id), "best_algorithm": "rf"},
            commit=False,
        )
        job.metrics = {"algorithm_results": [{"algorithm_id": "rf", "status": "completed", "model_artifact_id": str(artifact.id), "name": "Random Forest"}]}
        self.db.commit()

        _model, version, created = self.service.register_automl_result(
            self.db, job=job, algorithm_id="rf", actor_id=self.owner.id, commit=True,
        )
        self.assertTrue(created)
        self.assertEqual(version.source_model_library_id is not None, True)
        self.assertEqual(job.metrics["algorithm_results"][0]["model_version_id"], str(version.id))

    def _ensemble_job(self):
        """终选层集成产物形态：集成只在 all_results（不在 algorithm_results）。"""
        from sklearn.ensemble import RandomForestClassifier, VotingClassifier

        job = TrainingJob(
            project_id=self.project.id,
            user_id=self.owner.id,
            name=f"automl-{uuid.uuid4().hex}",
            status="completed",
            dataset_artifact_id=None,
        )
        self.db.add(job)
        self.db.flush()
        rng = np.random.RandomState(7)
        features = np.vstack([rng.normal(0, 1, (40, 2)), rng.normal(2, 1, (40, 2))])
        target = np.asarray([0] * 40 + [1] * 40)
        vote = VotingClassifier([
            ("random_forest", RandomForestClassifier(n_estimators=6, random_state=0, n_jobs=1)),
            ("logistic", LogisticRegression(random_state=0)),
        ], voting="soft", weights=[0.6, 0.4]).fit(features, target)
        schema = [{"name": "current", "dtype": "float64"}, {"name": "voltage", "dtype": "float64"}]
        target_schema = {"name": "fault", "dtype": "int64", "task": "classification", "classes": [0, 1]}
        source_path = self.root / f"{job.id}-ensemble.joblib"
        joblib.dump({"model": vote, "feature_schema": schema, "target_schema": target_schema}, source_path)
        artifact = self.artifacts.create_from_file(
            self.project.id, source_path, source_path.name, "model",
            metadata={"source": "automl", "kind": "ensemble", "training_job_id": str(job.id), "best_algorithm": "ensemble"},
            commit=False,
        )
        ensemble_row = {
            "algorithm_id": "ensemble", "name": "集成加权投票", "status": "completed",
            "model_artifact_id": str(artifact.id), "metrics": {"auc": 0.99, "f1": 0.97, "accuracy": 0.97},
        }
        job.metrics = {
            "algorithm_results": [],
            "all_results": [ensemble_row],
            "best_candidate": "ensemble",
            "best_model": {"algorithm_id": "ensemble", "name": "集成加权投票"},
            "input_contract": {"task_type": "classification", "target_columns": ["fault"], "input_columns": ["current", "voltage"]},
            "target_schema": target_schema,
        }
        self.db.commit()
        return job

    def test_ensemble_result_registers_with_real_onnx_conversion(self):
        """详情页「注册」路径：集成走真实子进程转换得到 ONNX 版本，结果写回集成行。"""
        real_service = ModelRegistryService(artifact_service=self.artifacts)
        job = self._ensemble_job()
        _model, version, created = real_service.register_automl_result(
            self.db, job=job, algorithm_id="ensemble", actor_id=self.owner.id, commit=True,
        )
        self.assertTrue(created)
        self.assertIsNotNone(version.onnx_artifact_id)
        self.assertEqual(version.conversion_metadata["converter"], "ensemble")
        self.assertEqual(version.conversion_metadata["output_names"], ["label", "probabilities"])
        self.assertEqual(job.metrics["all_results"][0]["model_version_id"], str(version.id))
        self.assertEqual(job.metrics["best_model"]["model_version_id"], str(version.id))

    def test_ensemble_candidate_is_listed_and_registers_for_closed_loop(self):
        """闭环换模路径：集成进候选列表（带指标）且 register_automl_candidate 可注册。"""
        real_service = ModelRegistryService(artifact_service=self.artifacts)
        job = self._ensemble_job()
        candidates = real_service.list_registerable_candidates(self.db, job.id)
        self.assertEqual([row["candidate_id"] for row in candidates], ["ensemble"])
        self.assertEqual(candidates[0]["metrics"]["auc"], 0.99)
        version, created = real_service.register_automl_candidate(
            self.db, task_id=job.id, candidate_id="ensemble", model_name="闭环集成",
            actor_id=self.owner.id, idempotency_key=f"loop-{job.id}",
        )
        self.db.commit()
        self.assertTrue(created)
        self.assertIsNotNone(version.onnx_artifact_id)
        self.assertEqual(version.conversion_metadata["converter"], "ensemble")

    def _anomaly_job(self):
        """无监督冠军形态（automl_execution §anomaly）：只持久化冠军一个模型
        产物，产物 id 在顶层 best_model.model_artifact_id，algorithm_results
        族行不带 model_artifact_id。"""
        from sklearn.linear_model import LogisticRegression

        job = TrainingJob(
            project_id=self.project.id,
            user_id=self.owner.id,
            name=f"automl-anomaly-{uuid.uuid4().hex}",
            status="completed",
            dataset_artifact_id=None,
        )
        self.db.add(job)
        self.db.flush()
        source_path = self.root / f"{job.id}-anomaly.joblib"
        fitted = LogisticRegression().fit(
            np.asarray([[0.0, 0.0], [1.0, 1.0]]), np.asarray([0, 1]),
        )
        schema = [{"name": "torque_ratio", "dtype": "float64"}]
        joblib.dump({
            "model": fitted,
            "feature_schema": schema,
            "target_schema": [],
            "input_contract": {
                "task_type": "anomaly_detection", "target_columns": [],
                "input_columns": ["torque_ratio"], "contamination": 0.01,
            },
            "score_stats": {"task_type": "anomaly_detection", "algorithm_id": "ocsvm"},
        }, source_path)
        artifact = self.artifacts.create_from_file(
            self.project.id, source_path, source_path.name, "model",
            metadata={
                "source": "automl", "training_job_id": str(job.id),
                "best_algorithm": "ocsvm", "best_candidate": "ocsvm",
                "paradigm": "unsupervised",
            },
            commit=False,
        )
        ocsvm_row = {
            "algorithm_id": "ocsvm", "name": "OCSVM 单类向量机", "status": "completed",
            "params": {"nu": 0.5}, "score": 0.9987,
            "metrics": {"synthetic_auc": 0.9987, "normal_fpr": 0.01, "stability": 0.9989},
        }
        iforest_row = {
            "algorithm_id": "iforest", "name": "IsolationForest 隔离森林", "status": "completed",
            "params": {"n_estimators": 100}, "score": 0.9922,
            "metrics": {"synthetic_auc": 0.9922, "normal_fpr": 0.01, "stability": 0.99},
        }
        job.metrics = {
            "task_type": "anomaly_detection", "paradigm": "unsupervised",
            "best_candidate": "ocsvm", "best_algorithm": "ocsvm",
            "best_model": {
                "algorithm_id": "ocsvm", "model_artifact_id": str(artifact.id),
                "aggregate": {"synthetic_auc": 0.9987, "normal_fpr": 0.01, "stability": 0.9989},
            },
            "input_contract": {
                "task_type": "anomaly_detection", "target_columns": [],
                "input_columns": ["torque_ratio"], "contamination": 0.01,
            },
            "algorithm_results": [ocsvm_row, iforest_row],
            "all_results": [ocsvm_row, iforest_row],
        }
        self.db.commit()
        return job, artifact

    def test_unsupervised_champion_registers_via_best_model_backfill(self):
        """无监督冠军产物 id 只在 best_model：族行无 model_artifact_id 也必须
        可注册（详情页「注册」与闭环候选两条路径），且登记写回族行与 best_model。"""
        real_service = ModelRegistryService(artifact_service=self.artifacts)
        job, _artifact = self._anomaly_job()

        # 详情页路径：register_automl_result
        model, version, created = real_service.register_automl_result(
            self.db, job=job, algorithm_id="ocsvm", actor_id=self.owner.id, commit=True,
        )
        self.assertTrue(created)
        self.assertIsNotNone(version.onnx_artifact_id)
        self.assertIsNotNone(version.source_model_library_id)
        self.assertEqual(job.metrics["algorithm_results"][0]["model_version_id"], str(version.id))
        self.assertEqual(job.metrics["best_model"]["model_version_id"], str(version.id))

        # 新会话重读：登记必须真的落库（浅拷贝+共享内层对象会被 SQLAlchemy
        # 判等省略 UPDATE——旧实现此处假绿）
        fresh = self.Session()
        try:
            reloaded = fresh.query(TrainingJob).filter(TrainingJob.id == job.id).first()
            self.assertEqual(
                reloaded.metrics["algorithm_results"][0]["registered_model_id"], str(model.id),
            )
            self.assertEqual(
                reloaded.metrics["algorithm_results"][0]["model_version_id"], str(version.id),
            )
            self.assertEqual(reloaded.metrics["best_model"]["registered_model_id"], str(model.id))
        finally:
            fresh.close()

        # 幂等：重复注册返回已有版本
        _model2, version2, created2 = real_service.register_automl_result(
            self.db, job=job, algorithm_id="ocsvm", actor_id=self.owner.id, commit=True,
        )
        self.assertFalse(created2)
        self.assertEqual(version2.id, version.id)

    def test_unsupervised_champion_is_listed_for_closed_loop(self):
        """闭环换模路径：无监督冠军进候选列表且 register_automl_candidate 可注册。"""
        real_service = ModelRegistryService(artifact_service=self.artifacts)
        job, _artifact = self._anomaly_job()
        candidates = real_service.list_registerable_candidates(self.db, job.id)
        self.assertEqual([row["candidate_id"] for row in candidates], ["ocsvm"])
        version, created = real_service.register_automl_candidate(
            self.db, task_id=job.id, candidate_id="ocsvm", model_name="闭环无监督冠军",
            actor_id=self.owner.id, idempotency_key=f"loop-{job.id}",
        )
        self.db.commit()
        self.assertTrue(created)
        self.assertIsNotNone(version.onnx_artifact_id)

    def test_platform_conversion_failure_is_exposed_as_stable_registry_error(self):
        library, _artifact = self._platform_source()
        failing_service = ModelRegistryService(
            artifact_service=self.artifacts,
            converter=lambda *_args, **_kwargs: (_ for _ in ()).throw(
                ConversionError("MODEL_CONVERSION_UNSUPPORTED")
            ),
            validator=self._fake_validator,
        )

        with self.assertRaises(ModelRegistryError) as raised:
            failing_service.register_platform_version(
                self.db,
                model_id=self.model.id,
                source_model_library_id=library.id,
                actor_id=self.owner.id,
            )

        self.assertEqual(raised.exception.code, "MODEL_CONVERSION_UNSUPPORTED")

    def test_automl_result_registration_is_idempotent_and_updates_job_metrics(self):
        library, artifact = self._platform_source()
        job = self.db.query(TrainingJob).filter(TrainingJob.id == library.training_job_id).one()
        artifact.metadata_ = {
            "source": "automl",
            "training_job_id": str(job.id),
            "best_algorithm": "random_forest",
        }
        job.metrics = {
            "algorithm_results": [{
                "algorithm_id": "random_forest",
                "name": "随机森林",
                "status": "completed",
                "model_library_id": str(library.id),
            }],
            "all_results": [{
                "algorithm_id": "random_forest",
                "name": "随机森林",
                "status": "completed",
                "model_library_id": str(library.id),
            }],
        }
        self.db.commit()

        first_model, first_version, first_created = self.service.register_automl_result(
            self.db,
            job=job,
            algorithm_id="random_forest",
            actor_id=self.owner.id,
        )
        second_model, second_version, second_created = self.service.register_automl_result(
            self.db,
            job=job,
            algorithm_id="random_forest",
            actor_id=self.owner.id,
        )

        self.assertTrue(first_created)
        self.assertFalse(second_created)
        self.assertEqual(first_model.id, second_model.id)
        self.assertEqual(first_version.id, second_version.id)
        self.assertEqual(first_model.name, f"{job.name} - 随机森林")
        self.assertEqual(
            self.db.query(ModelVersion).filter(ModelVersion.source_model_library_id == library.id).count(),
            1,
        )
        refreshed = self.db.query(TrainingJob).filter(TrainingJob.id == job.id).one()
        result = refreshed.metrics["algorithm_results"][0]
        self.assertEqual(result["registered_model_id"], str(first_model.id))
        self.assertEqual(result["model_version_id"], str(first_version.id))

    def test_automl_registration_includes_experiment_name_in_model_library(self):
        library, artifact = self._platform_source()
        job = self.db.query(TrainingJob).filter(TrainingJob.id == library.training_job_id).one()
        experiment = Experiment(
            project_id=self.project.id,
            created_by=self.owner.id,
            name="点焊质量实验",
            mlflow_experiment_id=f"exp-{uuid.uuid4().hex}",
        )
        self.db.add(experiment)
        self.db.flush()
        job.experiment_id = experiment.id
        artifact.metadata_ = {
            "source": "automl",
            "training_job_id": str(job.id),
            "best_algorithm": "random_forest",
        }
        job.metrics = {
            "algorithm_results": [{
                "algorithm_id": "random_forest",
                "name": "Random Forest",
                "status": "completed",
                "model_library_id": str(library.id),
            }],
        }
        self.db.commit()

        model, _version, created = self.service.register_automl_result(
            self.db,
            job=job,
            algorithm_id="random_forest",
            actor_id=self.owner.id,
        )

        self.assertTrue(created)
        self.assertEqual(model.name, f"{job.name} - 点焊质量实验 - Random Forest")

    def test_automl_registration_disambiguates_existing_project_model_name(self):
        library, artifact = self._platform_source()
        job = self.db.query(TrainingJob).filter(TrainingJob.id == library.training_job_id).one()
        job.name = "automl-job"
        artifact.metadata_ = {
            "source": "automl",
            "training_job_id": str(job.id),
            "best_algorithm": "random_forest",
        }
        job.metrics = {
            "algorithm_results": [{
                "algorithm_id": "random_forest",
                "name": "Random Forest",
                "status": "completed",
                "model_library_id": str(library.id),
            }],
        }
        self.db.add(RegisteredModel(
            project_id=self.project.id,
            name="automl-job - Random Forest",
            description="Existing model from another task",
            created_by_id=self.owner.id,
        ))
        self.db.commit()

        model, version, created = self.service.register_automl_result(
            self.db,
            job=job,
            algorithm_id="random_forest",
            actor_id=self.owner.id,
        )

        self.assertTrue(created)
        self.assertEqual(model.name, f"automl-job - Random Forest [{str(job.id)[:8]}]")
        repeated_model, repeated_version, repeated_created = self.service.register_automl_result(
            self.db,
            job=job,
            algorithm_id="random_forest",
            actor_id=self.owner.id,
        )
        self.assertFalse(repeated_created)
        self.assertEqual(repeated_model.id, model.id)
        self.assertEqual(repeated_version.id, version.id)

    def test_cross_project_source_is_hidden(self):
        library, _artifact = self._platform_source(self.other_project)
        with self.assertRaises(ModelRegistryError) as raised:
            self.service.register_platform_version(
                self.db,
                model_id=self.model.id,
                source_model_library_id=library.id,
                actor_id=self.owner.id,
            )
        self.assertEqual(raised.exception.code, "MODEL_SOURCE_NOT_FOUND")

    def test_platform_registration_creates_separate_onnx_artifact_and_snapshot(self):
        library, artifact = self._platform_source()
        version = self.service.register_platform_version(
            self.db,
            model_id=self.model.id,
            source_model_library_id=library.id,
            actor_id=self.owner.id,
        )
        self.assertEqual(version.version_number, 1)
        self.assertNotEqual(version.onnx_artifact_id, artifact.id)
        self.assertEqual(version.metrics, {"accuracy": 0.95})
        self.assertEqual(version.conversion_metadata["opset"], 17)
        library.metrics["accuracy"] = 0.1
        self.db.commit()
        self.assertEqual(version.metrics, {"accuracy": 0.95})

    def test_platform_registration_flushes_version_before_model_card(self):
        library, _artifact = self._platform_source()
        self.db.autoflush = False

        version = self.service.register_platform_version(
            self.db,
            model_id=self.model.id,
            source_model_library_id=library.id,
            actor_id=self.owner.id,
        )

        card = self.db.query(ModelCard).filter_by(model_version_id=version.id).one()
        self.assertEqual(card.model_version_id, version.id)

    def test_registration_compensates_onnx_when_commit_fails(self):
        library, _artifact = self._platform_source()
        original_commit = self.db.commit
        with patch.object(self.db, "commit", side_effect=RuntimeError("db failed")):
            with self.assertRaisesRegex(RuntimeError, "db failed"):
                self.service.register_platform_version(
                    self.db,
                    model_id=self.model.id,
                    source_model_library_id=library.id,
                    actor_id=self.owner.id,
                )
        self.db.rollback()
        original_commit()
        onnx_rows = self.db.query(Artifact).filter(Artifact.format == "onnx").all()
        self.assertEqual(onnx_rows, [])

    def test_versions_allocate_monotonically(self):
        library, _artifact = self._platform_source()
        first = self.service.register_platform_version(
            self.db, model_id=self.model.id,
            source_model_library_id=library.id, actor_id=self.owner.id,
        )
        second = self.service.register_platform_version(
            self.db, model_id=self.model.id,
            source_model_library_id=library.id, actor_id=self.owner.id,
        )
        self.assertEqual((first.version_number, second.version_number), (1, 2))

    def test_outer_transaction_can_compensate_converted_artifact(self):
        library, _artifact = self._platform_source()
        version = self.service.register_platform_version(
            self.db,
            model_id=self.model.id,
            source_model_library_id=library.id,
            actor_id=self.owner.id,
            commit=False,
        )
        onnx = self.db.query(Artifact).filter_by(id=version.onnx_artifact_id).one()
        uri = onnx.storage_uri

        self.db.rollback()
        self.service.compensate_version_artifact(uri)

        self.assertFalse(self.storage.exists(uri))

    def test_onnx_registration_requires_project_owned_onnx(self):
        source = self.root / "uploaded.onnx"
        source.write_bytes(b"uploaded-onnx")
        artifact = self.artifacts.create_from_file(
            self.project.id, source, source.name, "model",
            metadata={"source": "upload"},
        )
        version = self.service.register_onnx_version(
            self.db, model_id=self.model.id, source_artifact_id=artifact.id,
            actor_id=self.owner.id,
            feature_schema=[{"name": "current", "dtype": "float64"}],
            output_schema={"name": "fault", "dtype": "int64", "task": "classification"},
        )
        self.assertEqual(version.source_kind, "onnx_artifact")
        self.assertEqual(version.onnx_artifact_id, artifact.id)

    def test_registration_creates_model_card_with_generated_evidence(self):
        source = self.root / "card-source.onnx"
        source.write_bytes(b"uploaded-onnx")
        artifact = self.artifacts.create_from_file(
            self.project.id, source, source.name, "model",
            metadata={"source": "upload", "dataset_artifact_id": "dataset-1"},
        )
        self.db.autoflush = False
        version = self.service.register_onnx_version(
            self.db, model_id=self.model.id, source_artifact_id=artifact.id,
            actor_id=self.owner.id,
            feature_schema=[{"name": "current", "dtype": "float64"}],
            output_schema={"name": "fault", "dtype": "int64"},
        )
        card = self.db.query(ModelCard).filter_by(model_version_id=version.id).one()
        self.assertEqual(card.input_schema, version.feature_schema)
        self.assertEqual(card.training_data_lineage["dataset_artifact_id"], "dataset-1")

    def test_approval_refreshes_card_evidence_without_overwriting_guidance(self):
        from app.services.model_cards import ModelCardService

        source = self.root / "approval-card.onnx"
        source.write_bytes(b"uploaded-onnx")
        artifact = self.artifacts.create_from_file(
            self.project.id, source, source.name, "model", metadata={"source": "upload"},
        )
        version = self.service.register_onnx_version(
            self.db, model_id=self.model.id, source_artifact_id=artifact.id,
            actor_id=self.owner.id,
            feature_schema=[{"name": "current", "dtype": "float64"}],
            output_schema={"name": "fault", "dtype": "int64"},
        )
        card = ModelCardService().ensure_for_version(self.db, version)
        ModelCardService().update_guidance(self.db, card.id, "Use calibrated sensors only.")

        self.service.approve(self.db, version.id, self.owner.id, "validated")

        refreshed = self.db.query(ModelCard).filter_by(model_version_id=version.id).one()
        self.assertEqual(refreshed.operational_guidance, "Use calibrated sensors only.")
        self.assertEqual(refreshed.approval_status, "approved")
        self.assertEqual(refreshed.approval_history[-1]["comment"], "validated")

    def test_approval_state_machine_is_idempotent_and_terminal(self):
        library, _artifact = self._platform_source()
        version = self.service.register_platform_version(
            self.db, model_id=self.model.id,
            source_model_library_id=library.id, actor_id=self.owner.id,
        )
        approved = self.service.approve(self.db, version.id, self.owner.id, "ready")
        again = self.service.approve(self.db, version.id, self.owner.id, "ignored")
        self.assertEqual(approved.approval_status, "approved")
        self.assertEqual(again.approval_comment, "ready")
        with self.assertRaises(ModelRegistryError) as raised:
            self.service.reject(self.db, version.id, self.owner.id, "bad")
        self.assertEqual(raised.exception.code, "MODEL_VERSION_STATE_CONFLICT")

    def test_rejection_requires_comment_and_archive_is_terminal(self):
        library, _artifact = self._platform_source()
        version = self.service.register_platform_version(
            self.db, model_id=self.model.id,
            source_model_library_id=library.id, actor_id=self.owner.id,
        )
        with self.assertRaises(ModelRegistryError) as raised:
            self.service.reject(self.db, version.id, self.owner.id, " ")
        self.assertEqual(raised.exception.code, "MODEL_REJECTION_COMMENT_REQUIRED")
        archived = self.service.archive(self.db, version.id, self.owner.id, "old")
        self.assertEqual(archived.approval_status, "archived")
        with self.assertRaises(ModelRegistryError):
            self.service.approve(self.db, version.id, self.owner.id)


if __name__ == "__main__":
    unittest.main()
