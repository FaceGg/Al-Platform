"""Deterministic feature-importance weighted clustering primitives."""

from __future__ import annotations

import heapq
import hashlib
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Mapping, Sequence

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

try:  # Optional: UMAP+HDBSCAN clustering path for weak supervision.
    import hdbscan as _hdbscan
    import umap as _umap

    UMAP_HDBSCAN_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised only without the extras.
    _hdbscan = None
    _umap = None
    UMAP_HDBSCAN_AVAILABLE = False


CLUSTER_METHOD_WEIGHTED_KMEANS = "weighted_kmeans"
CLUSTER_METHOD_UMAP_HDBSCAN = "umap_hdbscan"
CLUSTER_METHODS = (CLUSTER_METHOD_WEIGHTED_KMEANS, CLUSTER_METHOD_UMAP_HDBSCAN)
# UMAP must fit the full feature matrix at once (unlike the bounded streaming
# KMeans path), so the density route carries an explicit scope ceiling.
UMAP_HDBSCAN_MAX_SAMPLES = 20_000
# 超过 2 万时按确定性抽样拟合（分配阶段全量 transform），此为内存护栏硬上限
UMAP_HDBSCAN_HARD_MAX_SAMPLES = 200_000
UMAP_HDBSCAN_N_COMPONENTS = 8
UMAP_HDBSCAN_N_NEIGHBORS = 15
UMAP_HDBSCAN_MIN_DIST = 0.1
UMAP_HDBSCAN_MIN_CLUSTER_SIZE = 20
UMAP_HDBSCAN_MIN_SAMPLES = 5
CLUSTER_MODEL_DIRECTORY = "cluster-models"


@dataclass(frozen=True)
class FeatureMap:
    source_columns: tuple[str, ...]
    one_hot_dimensions: Mapping[str, tuple[int, ...]]

    def restore(self, vector: Sequence[float]) -> dict[str, float]:
        result, _ = self.restore_with_unmapped(vector)
        return result

    def restore_with_unmapped(self, vector: Sequence[float]) -> tuple[dict[str, float], tuple[int, ...]]:
        """Map an encoded-space vector back to source columns.

        One-hot dimensions listed per column are summed; every other source
        column (numeric, one-dimensional) consumes one remaining dimension in
        source order.  Encoded dimensions that no source column can claim are
        returned separately so callers can record and block on them instead of
        silently absorbing interaction terms.
        """
        values = np.asarray(vector, dtype=float)
        result: dict[str, float] = {}
        mapped = set()
        for column in self.source_columns:
            dimensions = tuple(self.one_hot_dimensions.get(column, ()))
            if dimensions:
                result[column] = float(values[list(dimensions)].sum())
                mapped.update(dimensions)
        free_dimensions = [index for index in range(len(values)) if index not in mapped]
        numeric_columns = [column for column in self.source_columns if column not in result]
        unmapped = tuple(free_dimensions[len(numeric_columns):])
        free_index = 0
        for column in numeric_columns:
            if free_index < len(free_dimensions):
                result[column] = float(values[free_dimensions[free_index]])
                free_index += 1
        if not result and len(values):
            result = {str(index): float(value) for index, value in enumerate(values)}
            unmapped = ()
        return result, unmapped


@dataclass(frozen=True)
class ImportanceVector:
    values: dict[str, float]
    source: str = "model"


@dataclass(frozen=True)
class InputContract:
    feature_columns: tuple[str, ...]


@dataclass(frozen=True)
class ClusterArtifact:
    labels: tuple[int, ...]
    k_scores: dict[int, float]
    selected_k: int
    seed: int
    weights: dict[str, float]
    feature_map: FeatureMap
    sample_count_evaluated: int
    total_sample_count: int
    sampling_mode: str
    sampling_hash: str
    preprocessing: Mapping[str, object]
    centers: tuple[tuple[float, ...], ...]
    importance_method: str = "estimator_native"
    scatter_points: tuple[tuple[float, float, int], ...] = ()
    scatter_axes: Mapping[str, str] = field(default_factory=dict)
    method: str = CLUSTER_METHOD_WEIGHTED_KMEANS
    noise_count: int = 0
    model_ref: str | None = None
    # 缺失补缺值（列名→列中位数）：raw 模式对源数据缺失按列中位数补齐后聚类，
    # 分配阶段用同一组值补齐（旧工件无此字段 → 缺失值维持 fail-closed）
    imputation: dict[str, float] = field(default_factory=dict)
    # ±inf/非法行弃用名单：这些样本不参与聚类与分配（原始数据不动），
    # 策略层按「无簇」处理 → 兜底值或 needs_review（与噪声样本同路径）
    excluded_sample_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class _ReverseSampleRank:
    """Heap entry whose least item is the lexicographically largest rank."""

    rank: tuple[bytes, bytes]
    vector: np.ndarray

    def __lt__(self, other: "_ReverseSampleRank") -> bool:
        return self.rank > other.rank


def aggregate_model_importance(per_target: Mapping[str, Sequence[float]], feature_map: FeatureMap) -> ImportanceVector:
    if not per_target:
        return ImportanceVector({column: 0.0 for column in feature_map.source_columns}, source="unavailable")
    restored: list[dict[str, float]] = []
    for vector in per_target.values():
        values = np.asarray(vector, dtype=float)
        if values.ndim != 1 or not np.all(np.isfinite(values)) or np.any(values < 0) or values.sum() <= 0:
            return ImportanceVector({column: 0.0 for column in feature_map.source_columns}, source="needs_review")
        values = values / values.sum()
        mapped, unmapped = feature_map.restore_with_unmapped(values)
        if unmapped:
            indices = ",".join(str(index) for index in unmapped)
            raise ValueError(f"FEATURE_IMPORTANCE_UNMAPPED_DIMENSIONS:{indices}")
        restored.append(mapped)
    columns = feature_map.source_columns or tuple(sorted({key for item in restored for key in item}))
    averaged = {column: float(np.mean([item.get(column, 0.0) for item in restored])) for column in columns}
    return ImportanceVector(averaged, source="model")


def _extract_importance(model: object, feature_count: int) -> np.ndarray:
    steps = getattr(model, "steps", None)
    if steps:
        model = steps[-1][1]
    raw = getattr(model, "feature_importances_", None)
    if raw is None and hasattr(model, "coef_"):
        raw = np.asarray(getattr(model, "coef_"), dtype=float)
        if raw.ndim > 1:
            raw = np.mean(np.abs(raw), axis=0)
        else:
            raw = np.abs(raw)
    if raw is None:
        raise ValueError("FEATURE_IMPORTANCE_UNAVAILABLE")
    return _normalize_importance_values(raw, feature_count)


def _permutation_importance_vector(
    model: object,
    matrix: np.ndarray,
    columns: Sequence[str],
    seed: int,
    n_repeats: int = 5,
) -> np.ndarray:
    """Rank features by permuting raw inputs against the model's own predictions.

    Spec 7.4.1 places permutation importance after native/linear sources. The
    frozen evaluation rows are the only data kept in memory, so the fallback is
    computed on that deterministic subset; method and seed are recorded on the
    artifact.
    """
    from sklearn.inspection import permutation_importance

    frame = pd.DataFrame(np.asarray(matrix, dtype=float), columns=list(columns))
    try:
        predictions = np.asarray(model.predict(frame))
        if predictions.ndim == 1:
            predictions = predictions.reshape(-1, 1)
        if predictions.shape[0] != len(frame) or predictions.shape[1] < 1:
            raise ValueError("FEATURE_IMPORTANCE_UNAVAILABLE")
        vectors: list[np.ndarray] = []
        for target_index in range(predictions.shape[1]):
            result = permutation_importance(
                model,
                frame,
                predictions[:, target_index],
                n_repeats=n_repeats,
                random_state=seed,
            )
            vectors.append(np.maximum(np.asarray(result.importances_mean, dtype=float), 0.0))
    except ValueError as error:
        if str(error).startswith("FEATURE_IMPORTANCE_"):
            raise
        raise ValueError("FEATURE_IMPORTANCE_UNAVAILABLE") from error
    except Exception as error:
        raise ValueError("FEATURE_IMPORTANCE_UNAVAILABLE") from error
    averaged = np.mean(np.vstack(vectors), axis=0) if len(vectors) > 1 else vectors[0]
    return _normalize_importance_values(averaged, len(columns))


def _normalize_importance_values(raw: object, feature_count: int) -> np.ndarray:
    values = np.asarray(raw, dtype=float).reshape(-1)
    if len(values) != feature_count or not np.all(np.isfinite(values)) or np.any(values < 0) or values.sum() <= 0:
        raise ValueError("FEATURE_IMPORTANCE_UNAVAILABLE")
    return values / values.sum()


def _frozen_importance_values(
    feature_importance: Mapping[str, float] | Sequence[float],
    feature_columns: Sequence[str],
) -> np.ndarray:
    if isinstance(feature_importance, Mapping):
        expected = set(feature_columns)
        if set(feature_importance) != expected:
            raise ValueError("FEATURE_IMPORTANCE_UNAVAILABLE")
        try:
            values = [feature_importance[column] for column in feature_columns]
        except KeyError as error:
            raise ValueError("FEATURE_IMPORTANCE_UNAVAILABLE") from error
        return _normalize_importance_values(values, len(feature_columns))
    return _normalize_importance_values(feature_importance, len(feature_columns))


def _numeric_feature_matrix(frame: pd.DataFrame, columns: Sequence[str]) -> np.ndarray:
    missing = [column for column in columns if column not in frame.columns]
    if missing:
        raise ValueError(f"CLUSTER_FEATURE_MISSING:{','.join(missing)}")
    matrix = frame.loc[:, list(columns)].apply(pd.to_numeric, errors="raise").to_numpy(dtype=float)
    if not np.all(np.isfinite(matrix)):
        raise ValueError("CLUSTER_INPUT_INVALID")
    return matrix


def deterministic_sample_indices(
    sample_ids: Sequence[object],
    *,
    task_revision: int,
    seed: int,
    limit: int = 50_000,
) -> tuple[np.ndarray, str]:
    """Select a stable evaluation subset using frozen sample identities.

    The returned indices preserve hash rank rather than the input row order, so
    the same frozen samples produce the same evaluation matrix after a harmless
    source-row reordering.
    """
    if limit < 0:
        raise ValueError("CLUSTER_EVALUATION_LIMIT_INVALID")
    ranked: list[tuple[bytes, bytes, int]] = []
    for index, sample_id in enumerate(sample_ids):
        digest, sample_id_bytes = _sample_evaluation_rank(
            sample_id,
            task_revision=task_revision,
            seed=seed,
        )
        ranked.append((digest, sample_id_bytes, index))
    ranked.sort(key=lambda item: (item[0], item[1]))
    selected = ranked[:limit]

    return np.asarray([item[2] for item in selected], dtype=np.int64), _evaluation_sample_hash(
        selected,
        task_revision=task_revision,
        seed=seed,
    )


def _sample_evaluation_rank(sample_id: object, *, task_revision: int, seed: int) -> tuple[bytes, bytes]:
    revision_bytes = str(int(task_revision)).encode("utf-8")
    seed_bytes = str(int(seed)).encode("utf-8")
    sample_id_bytes = str(sample_id).encode("utf-8")
    digest = hashlib.sha256(
        b"annotation-cluster-evaluation-v1\x00"
        + revision_bytes
        + b"\x00"
        + seed_bytes
        + b"\x00"
        + sample_id_bytes
    ).digest()
    return digest, sample_id_bytes


def _evaluation_sample_hash(
    ranked_entries: Sequence[tuple[bytes, bytes, object]],
    *,
    task_revision: int,
    seed: int,
) -> str:
    revision_bytes = str(int(task_revision)).encode("utf-8")
    seed_bytes = str(int(seed)).encode("utf-8")

    hash_builder = hashlib.sha256()
    hash_builder.update(b"annotation-cluster-evaluation-sample-v1\x00")
    hash_builder.update(revision_bytes)
    hash_builder.update(b"\x00")
    hash_builder.update(seed_bytes)
    hash_builder.update(b"\x00")
    for digest, sample_id_bytes, _ in ranked_entries:
        hash_builder.update(digest)
        hash_builder.update(b"\x00")
        hash_builder.update(sample_id_bytes)
        hash_builder.update(b"\x00")
    return hash_builder.hexdigest()


def _load_cluster_model_bundle(model_ref: str):
    """Load a persisted UMAP+HDBSCAN bundle relative to artifact storage."""
    import joblib

    from app.config import settings

    root = Path(settings.artifact_storage_dir).expanduser().resolve()
    path = (root / model_ref).resolve()
    if not path.is_relative_to(root):
        raise ValueError("CLUSTER_MODEL_UNAVAILABLE")
    if not path.is_file():
        raise ValueError("CLUSTER_MODEL_UNAVAILABLE")
    try:
        return joblib.load(path)
    except Exception as error:
        raise ValueError("CLUSTER_MODEL_UNAVAILABLE") from error


def assign_clusters_from_artifact(frame: pd.DataFrame, artifact: ClusterArtifact) -> tuple[int, ...]:
    """Assign rows with only frozen weighted-cluster preprocessing and centers."""
    preprocessing = artifact.preprocessing
    if not isinstance(preprocessing, Mapping):
        raise ValueError("CLUSTER_PREPROCESSING_INVALID")
    feature_columns = preprocessing.get("feature_columns")
    standardizer = preprocessing.get("standardizer")
    if not isinstance(feature_columns, (list, tuple)) or not feature_columns or not isinstance(standardizer, Mapping):
        raise ValueError("CLUSTER_PREPROCESSING_INVALID")
    columns = tuple(str(column) for column in feature_columns)
    # 缺失按发现时的列中位数补齐（artifact.imputation）：raw 源数据缺失（如
    # 单轴工位没有「二轴实际扭矩」）在缩放前必须补齐——_numeric_feature_matrix
    # 对 NaN 判 CLUSTER_INPUT_INVALID；补齐语义与发现阶段一致（2026-12-04 v5
    # 38,990 行二轴空值实证）。旧工件无 imputation 字段时缺失值维持 fail-closed。
    imputation = dict(getattr(artifact, "imputation", {}) or {})
    fillable = [column for column in columns if np.isfinite(imputation.get(column, np.nan))]
    if fillable:
        frame = frame.copy()
        for column in fillable:
            # 列缺失由 _numeric_feature_matrix 抛明确的 CLUSTER_FEATURE_MISSING
            if column in frame.columns and pd.isna(frame[column]).any():
                frame[column] = frame[column].fillna(float(imputation[column]))
    mean = np.asarray(standardizer.get("mean"), dtype=float)
    scale = np.asarray(standardizer.get("scale"), dtype=float)
    matrix = _numeric_feature_matrix(frame, columns)
    if (
        mean.ndim != 1
        or scale.ndim != 1
        or len(mean) != matrix.shape[1]
        or len(scale) != matrix.shape[1]
        or not np.all(np.isfinite(mean))
        or not np.all(np.isfinite(scale))
        or np.any(scale <= 0)
    ):
        raise ValueError("CLUSTER_PREPROCESSING_INVALID")
    try:
        weights = np.asarray([artifact.weights[column] for column in columns], dtype=float)
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("CLUSTER_PREPROCESSING_INVALID") from error
    if not np.all(np.isfinite(weights)) or np.any(weights < 0) or weights.sum() <= 0:
        raise ValueError("CLUSTER_PREPROCESSING_INVALID")
    weighted = ((matrix - mean) / scale) * np.sqrt(weights)

    if getattr(artifact, "method", CLUSTER_METHOD_WEIGHTED_KMEANS) == CLUSTER_METHOD_UMAP_HDBSCAN:
        if not UMAP_HDBSCAN_AVAILABLE or not artifact.model_ref:
            raise ValueError("CLUSTER_MODEL_UNAVAILABLE")
        bundle = _load_cluster_model_bundle(artifact.model_ref)
        try:
            embedding = np.asarray(bundle["umap"].transform(weighted), dtype=float)
        except Exception as error:
            raise ValueError("CLUSTER_MODEL_UNAVAILABLE") from error
        if embedding.shape[0] != matrix.shape[0]:
            raise ValueError("CLUSTER_MODEL_UNAVAILABLE")
        # UMAP transform 对远离训练分布/无有效近邻的点会输出 NaN（近邻加权
        # 归零）——approximate_predict 的 KD 树查询对非有限值直接崩（2026-12-04
        # 用户实测 v6+umap_hdbscan 分配必炸）。NaN 行按密度噪声（-1→无簇→
        # 兜底值/needs_review）处理，与噪声样本同语义，不炸整批。
        finite_mask = np.isfinite(embedding).all(axis=1)
        labels = np.full(matrix.shape[0], -1, dtype=int)
        if finite_mask.any():
            try:
                predicted, _strengths = _hdbscan.approximate_predict(bundle["clusterer"], embedding[finite_mask])
                labels[finite_mask] = np.asarray(predicted, dtype=int)
            except Exception as error:
                raise ValueError("CLUSTER_MODEL_UNAVAILABLE") from error
        return tuple(int(value) for value in labels)

    centers = np.asarray(artifact.centers, dtype=float)
    if centers.ndim != 2 or centers.shape[0] < 1 or centers.shape[1] != matrix.shape[1] or not np.all(np.isfinite(centers)):
        raise ValueError("CLUSTER_ARTIFACT_INVALID")
    distances = np.sum((weighted[:, np.newaxis, :] - centers[np.newaxis, :, :]) ** 2, axis=2)
    return tuple(int(value) for value in np.argmin(distances, axis=1))


def cluster_artifact_from_payload(payload: Mapping[str, object]) -> ClusterArtifact:
    """Restore a frozen cluster artifact persisted in JSON metadata.

    Per-sample labels deliberately do not belong to this payload.  They are
    stored in the indexed annotation-strategy decision table, while this
    helper restores only the preprocessing and centers needed to assign a
    caller-provided source batch without refitting.
    """
    try:
        feature_map_payload = payload.get("feature_map")
        if not isinstance(feature_map_payload, Mapping):
            raise ValueError("CLUSTER_ARTIFACT_INVALID")
        dimensions_payload = feature_map_payload.get("one_hot_dimensions") or {}
        if not isinstance(dimensions_payload, Mapping):
            raise ValueError("CLUSTER_ARTIFACT_INVALID")
        feature_map = FeatureMap(
            tuple(str(column) for column in feature_map_payload.get("source_columns") or ()),
            {
                str(column): tuple(int(index) for index in dimensions)
                for column, dimensions in dimensions_payload.items()
            },
        )
        weights_payload = payload.get("weights")
        centers_payload = payload.get("centers")
        preprocessing = payload.get("preprocessing")
        if (
            not isinstance(weights_payload, Mapping)
            or not isinstance(centers_payload, (list, tuple))
            or not isinstance(preprocessing, Mapping)
        ):
            raise ValueError("CLUSTER_ARTIFACT_INVALID")
        return ClusterArtifact(
            labels=(),
            k_scores={int(key): float(value) for key, value in (payload.get("k_scores") or {}).items()},
            selected_k=int(payload["selected_k"]),
            seed=int(payload["seed"]),
            weights={str(key): float(value) for key, value in weights_payload.items()},
            feature_map=feature_map,
            sample_count_evaluated=int(payload["sample_count_evaluated"]),
            total_sample_count=int(payload["total_sample_count"]),
            sampling_mode=str(payload["sampling_mode"]),
            sampling_hash=str(payload["sampling_hash"]),
            preprocessing=dict(preprocessing),
            centers=tuple(
                tuple(float(value) for value in center)
                for center in centers_payload
            ),
            importance_method=str(payload.get("importance_method") or "estimator_native"),
            scatter_points=tuple(
                (float(point[0]), float(point[1]), int(point[2]))
                for point in (payload.get("scatter_points") or ())
                if isinstance(point, (list, tuple)) and len(point) >= 3
            ),
            scatter_axes=dict(payload.get("scatter_axes") or {}),
            method=str(payload.get("method") or CLUSTER_METHOD_WEIGHTED_KMEANS),
            noise_count=int(payload.get("noise_count") or 0),
            model_ref=str(payload["model_ref"]) if payload.get("model_ref") else None,
            imputation={
                str(key): float(value)
                for key, value in (payload.get("imputation") or {}).items()
            } if isinstance(payload.get("imputation"), Mapping) else {},
            excluded_sample_ids=tuple(
                str(sample_id) for sample_id in (payload.get("excluded_sample_ids") or ())
            ),
        )
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise ValueError("CLUSTER_ARTIFACT_INVALID") from error


def _nearest_cluster_labels(matrix: np.ndarray, centers: np.ndarray) -> np.ndarray:
    distances = np.sum((matrix[:, np.newaxis, :] - centers[np.newaxis, :, :]) ** 2, axis=2)
    return np.argmin(distances, axis=1)


def _embedding_scatter(
    embedding: np.ndarray,
    labels: Sequence[int],
    limit: int = 1000,
) -> tuple[tuple[float, float, int], ...]:
    """Project the UMAP embedding's first two components for the preview scatter.

    The embedding is the space HDBSCAN clustered in, so this view preserves the
    density separation (a PCA of the original feature space interleaves
    clusters and misleads inspection). Noise keeps label -1 and renders gray.
    """
    count = min(int(limit), len(embedding))
    if count <= 0 or len(labels) == 0 or embedding.shape[1] < 1:
        return ()
    points = np.asarray(embedding[:count], dtype=float)
    components = min(2, points.shape[1])
    if components <= 0:
        return ()
    projection = points[:, :components]
    if components == 1:
        projection = np.column_stack([projection[:, 0], np.zeros(len(projection))])
    return tuple(
        (float(x), float(y), int(label))
        for (x, y), label in zip(projection, list(labels)[:count])
    )


def _scatter_projection(
    matrix: np.ndarray,
    labels: Sequence[int],
    limit: int = 1000,
) -> tuple[tuple[tuple[float, float, int], ...], dict[str, str]]:
    """Project the deterministic evaluation rows to 2D for the preview scatter.

    PCA on the already hash-ordered evaluation matrix is deterministic, so the
    same frozen scope always renders the same preview points.  Returns the
    points plus axis labels carrying each principal component's explained
    variance ratio (e.g. "PC1 (32.9%)"), matching report-style charts.
    """
    count = min(int(limit), len(matrix))
    if count <= 0 or len(labels) == 0:
        return (), {}
    points_matrix = np.asarray(matrix[:count], dtype=float)
    components = min(2, points_matrix.shape[1])
    if components <= 0:
        return (), {}
    pca = PCA(n_components=components).fit(points_matrix)
    projection = pca.transform(points_matrix)
    ratios = pca.explained_variance_ratio_
    if components == 1:
        projection = np.column_stack([projection[:, 0], np.zeros(len(projection))])
        ratios = np.append(ratios, 0.0)
    points = tuple(
        (float(x), float(y), int(label))
        for (x, y), label in zip(projection, list(labels)[:count])
    )
    axes = {
        "x": f"PC1 ({ratios[0]:.1%})",
        "y": f"PC2 ({ratios[1]:.1%})",
    }
    return points, axes


def _fit_streaming_lloyd_kmeans(
    batches: Callable[[], Iterable[tuple[Sequence[object], pd.DataFrame]]],
    *,
    columns: Sequence[str],
    scaler: StandardScaler,
    weights_root: np.ndarray,
    initial_centers: np.ndarray,
    expected_count: int,
    on_batch: Callable[[], None] | None,
    max_iterations: int = 300,
    tolerance: float = 1e-4,
) -> tuple[np.ndarray, int]:
    """Run deterministic, full-scope Lloyd KMeans without a global matrix.

    Each iteration aggregates assignment sums and counts over every frozen
    source batch.  This is batch KMeans rather than MiniBatchKMeans: the
    bounded batches are an I/O and memory boundary only, never a sampling
    substitute for the final centers.
    """
    centers = np.asarray(initial_centers, dtype=float).copy()
    if centers.ndim != 2 or centers.shape[0] < 2 or centers.shape[1] != len(columns):
        raise ValueError("CLUSTER_ARTIFACT_INVALID")
    for iteration in range(1, max_iterations + 1):
        sums = np.zeros_like(centers)
        counts = np.zeros(centers.shape[0], dtype=np.int64)
        observed_count = 0
        for sample_ids, frame in batches():
            if len(sample_ids) != len(frame):
                raise ValueError("CLUSTER_SAMPLE_ID_COUNT_MISMATCH")
            matrix = _numeric_feature_matrix(frame, columns)
            weighted = scaler.transform(matrix) * weights_root
            labels = _nearest_cluster_labels(weighted, centers)
            np.add.at(sums, labels, weighted)
            counts += np.bincount(labels, minlength=centers.shape[0])
            observed_count += len(weighted)
            if on_batch is not None:
                on_batch()
        if observed_count != expected_count:
            raise ValueError("CLUSTER_SAMPLE_ID_COUNT_MISMATCH")
        if np.any(counts == 0):
            raise ValueError("CLUSTER_EMPTY_CLUSTER")
        updated_centers = sums / counts[:, np.newaxis]
        if not np.all(np.isfinite(updated_centers)):
            raise ValueError("CLUSTER_INPUT_INVALID")
        shift = float(np.max(np.linalg.norm(updated_centers - centers, axis=1)))
        scale = max(1.0, float(np.max(np.abs(centers))))
        centers = updated_centers
        if shift <= tolerance * scale:
            return centers, iteration
    return centers, max_iterations


class _EvalRowCollector:
    """Collect the deterministic silhouette-evaluation subset in one pass."""

    def __init__(self, expected_count: int, *, task_revision: int, seed: int):
        self._task_revision = int(task_revision)
        self._seed = int(seed)
        self._keep_all = expected_count <= 100_000
        self._limit = expected_count if self._keep_all else 50_000
        self._all: list[tuple[bytes, bytes, np.ndarray]] = []
        self._heap: list[_ReverseSampleRank] = []

    @property
    def sampling_mode(self) -> str:
        return "all_rows" if self._keep_all else "deterministic_hash_sample"

    def add(self, sample_id: object, vector: np.ndarray) -> None:
        digest, sample_id_bytes = _sample_evaluation_rank(
            sample_id,
            task_revision=self._task_revision,
            seed=self._seed,
        )
        if self._keep_all:
            self._all.append((digest, sample_id_bytes, np.asarray(vector, dtype=float).copy()))
            return
        candidate = _ReverseSampleRank((digest, sample_id_bytes), np.asarray(vector, dtype=float).copy())
        if len(self._heap) < self._limit:
            heapq.heappush(self._heap, candidate)
        elif candidate.rank < self._heap[0].rank:
            heapq.heapreplace(self._heap, candidate)

    def rows(self) -> list[tuple[bytes, bytes, np.ndarray]]:
        entries = self._all if self._keep_all else [
            (entry.rank[0], entry.rank[1], entry.vector) for entry in self._heap
        ]
        entries.sort(key=lambda item: (item[0], item[1]))
        return entries


def _persist_cluster_model_bundle(bundle: dict) -> str:
    """Persist the fitted UMAP+HDBSCAN bundle under artifact storage."""
    import joblib

    from app.config import settings

    root = Path(settings.artifact_storage_dir).expanduser().resolve()
    directory = root / CLUSTER_MODEL_DIRECTORY
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except PermissionError as error:
        raise ValueError("CLUSTER_MODEL_STORAGE_UNWRITABLE") from error
    reference = f"{CLUSTER_MODEL_DIRECTORY}/{uuid.uuid4()}.joblib"
    path = root / reference
    joblib.dump(bundle, path)
    return reference


CLUSTER_PARAM_SPECS: dict[str, tuple[type, float, float]] = {
    # key: (类型, 下限, 上限)——向导可选覆盖（2026-12-04 用户拍板：固定参数
    # 对不同粒度的数据不合理）；越界/未知键/不可解析一律 CLUSTER_PARAMS_INVALID
    "n_neighbors": (int, 2, 200),
    "min_dist": (float, 0.0, 0.99),
    "n_components": (int, 2, 64),
    "min_cluster_size": (int, 2, 50_000),
    "min_samples": (int, 1, 500),
}


def _cluster_param_value(params: Mapping[str, object] | None, key: str) -> float | int | None:
    spec = CLUSTER_PARAM_SPECS.get(key)
    if spec is None:
        raise ValueError("CLUSTER_PARAMS_INVALID")
    raw = (params or {}).get(key)
    if raw is None or raw == "":
        return None
    value_type, low, high = spec
    try:
        value = value_type(raw)
    except (TypeError, ValueError):
        raise ValueError("CLUSTER_PARAMS_INVALID") from None
    if not np.isfinite(value) or value < low or value > high:
        raise ValueError("CLUSTER_PARAMS_INVALID")
    return value


def _fit_umap_hdbscan(
    weighted_matrix: np.ndarray,
    *,
    seed: int,
    model_store: Callable[[dict], str] | None,
    cluster_params: Mapping[str, object] | None = None,
) -> tuple[np.ndarray, int, int, str | None, dict[str, object], np.ndarray]:
    """Fit UMAP+HDBSCAN on the full weighted matrix.

    Returns (labels, cluster_count, noise_count, model_ref, fit_params, embedding).
    Labels use -1 for density noise.  Effective hyper-parameters shrink for
    small scopes so discovery still works below the report-scale defaults.
    The 8-D embedding is returned so the preview scatter can show the space
    clustering actually ran in (PCA of the original space interleaves clusters
    and misleads visual inspection).
    Hyper-parameters may be overridden per task via cluster_params (validated
    against CLUSTER_PARAM_SPECS); overrides are applied BEFORE the small-scope
    shrink so data limits still cap impossible values.
    """
    if not UMAP_HDBSCAN_AVAILABLE:
        raise ValueError("CLUSTER_METHOD_UNAVAILABLE")
    count = int(weighted_matrix.shape[0])
    n_neighbors = min(_cluster_param_value(cluster_params, "n_neighbors") or UMAP_HDBSCAN_N_NEIGHBORS, max(2, count - 1))
    min_cluster_size = min(_cluster_param_value(cluster_params, "min_cluster_size") or UMAP_HDBSCAN_MIN_CLUSTER_SIZE, max(2, count // 3))
    min_samples = min(_cluster_param_value(cluster_params, "min_samples") or UMAP_HDBSCAN_MIN_SAMPLES, max(1, min_cluster_size - 1))
    n_components_override = _cluster_param_value(cluster_params, "n_components")
    min_dist_override = _cluster_param_value(cluster_params, "min_dist")
    reducer = _umap.UMAP(
        n_components=int(min(n_components_override or UMAP_HDBSCAN_N_COMPONENTS, max(2, count - 1))),
        n_neighbors=n_neighbors,
        min_dist=float(min_dist_override if min_dist_override is not None else UMAP_HDBSCAN_MIN_DIST),
        random_state=seed,
        n_jobs=1,
        transform_seed=seed,
    )
    embedding = np.asarray(reducer.fit_transform(weighted_matrix), dtype=float)
    if embedding.shape[0] != count or not np.all(np.isfinite(embedding)):
        raise ValueError("CLUSTER_INPUT_INVALID")
    clusterer = _hdbscan.HDBSCAN(
        min_cluster_size=min_cluster_size,
        min_samples=min_samples,
        prediction_data=True,
    )
    labels = np.asarray(clusterer.fit_predict(embedding), dtype=int)
    cluster_count = int(len(set(int(value) for value in labels if value >= 0)))
    if cluster_count < 1:
        raise ValueError("CLUSTER_NO_STRUCTURE_FOUND")
    noise_count = int(np.sum(labels < 0))
    model_ref = model_store({"umap": reducer, "clusterer": clusterer}) if model_store is not None else None
    fit_params = {
        "n_neighbors": int(n_neighbors),
        "min_dist": UMAP_HDBSCAN_MIN_DIST,
        "n_components": UMAP_HDBSCAN_N_COMPONENTS,
        "min_cluster_size": int(min_cluster_size),
        "min_samples": int(min_samples),
    }
    return labels, cluster_count, noise_count, model_ref, fit_params, embedding


def build_weighted_clusters_streaming(
    batches: Callable[[], Iterable[tuple[Sequence[object], pd.DataFrame]]],
    model: object,
    feature_contract: InputContract,
    seed: int,
    *,
    max_k: int = 8,
    task_revision: int = 0,
    total_sample_count: int,
    feature_importance: Mapping[str, float] | Sequence[float] | None = None,
    importance_method_hint: str | None = None,
    on_batch: Callable[[], None] | None = None,
    on_phase: Callable[[str], None] | None = None,
    cluster_method: str = CLUSTER_METHOD_WEIGHTED_KMEANS,
    model_store: Callable[[dict], str] | None = None,
    cluster_params: Mapping[str, object] | None = None,
) -> ClusterArtifact:
    """Fit weighted clusters from repeatable bounded source batches.

    The all-row standardizer and final cluster fit consume every eligible row,
    while only the proposal's allowed silhouette-evaluation subset remains in
    memory. Callers use :func:`assign_clusters_from_artifact` for the final
    full-scope assignment pass after this immutable artifact is frozen.
    """
    expected_count = int(total_sample_count)
    if expected_count < 3:
        raise ValueError("CLUSTER_TOO_FEW_ROWS")
    if cluster_method not in CLUSTER_METHODS:
        raise ValueError("CLUSTER_METHOD_INVALID")
    if cluster_method == CLUSTER_METHOD_UMAP_HDBSCAN:
        if not UMAP_HDBSCAN_AVAILABLE:
            raise ValueError("CLUSTER_METHOD_UNAVAILABLE")
        # >2 万走确定性抽样拟合（密度分支处理），硬护栏 20 万（内存约束）
        if expected_count > UMAP_HDBSCAN_HARD_MAX_SAMPLES:
            raise ValueError("CLUSTER_METHOD_SCOPE_TOO_LARGE")
    columns = tuple(str(column) for column in feature_contract.feature_columns)
    if not columns:
        raise ValueError("CLUSTER_FEATURE_MISSING")
    raw_importance: np.ndarray | None
    if importance_method_hint == "uniform":
        # 聚类特征来源=原始数据列（不依赖模型与重要性）：全列等权，model 可为 None
        raw_importance = np.full(len(columns), 1.0 / max(len(columns), 1), dtype=float)
        importance_method = "uniform"
    elif feature_importance is None:
        try:
            raw_importance = _extract_importance(model, len(columns))
            importance_method = "estimator_native"
        except ValueError:
            raw_importance = None
            importance_method = "permutation"
    else:
        raw_importance = _frozen_importance_values(feature_importance, columns)
        importance_method = importance_method_hint or "frozen_artifact"

    # 预取全部批次的容忍矩阵：原始生产数据常含缺失（None→NaN）与脏值字符串
    # （to_numeric 强转 → NaN）——按列中位数补缺失后继续聚类，不再打断自动
    # 标注创建（2026-12-03 用户实测 7 万样本 raw 聚类被缺失值卡死）。矩阵驻留
    # 内存（7 万×20 列≈11MB），后续两遍处理直接走内存不再重复读库。
    collected: list[tuple[list[str], np.ndarray]] = []
    excluded_sample_ids: list[str] = []
    seen_count = 0
    for sample_ids, frame in batches():
        if len(sample_ids) != len(frame):
            raise ValueError("CLUSTER_SAMPLE_ID_COUNT_MISMATCH")
        missing = [column for column in columns if column not in frame.columns]
        if missing:
            raise ValueError(f"CLUSTER_FEATURE_MISSING:{','.join(missing)}")
        matrix = frame.loc[:, list(columns)].apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float)
        # ±inf 行弃用（不参与聚类与分配；原始数据不动）——用户裁定；缺失
        # （NaN：None/空值/脏字符串强转）**保留**并按列中位数补齐——row_bad
        # 必须用 isinf 而不是 isfinite：isfinite 会把 NaN 缺失行也整行弃用
        # （2026-12-04 用户实测 7 万样本 38,990 行因「二轴实际扭矩」空值被
        # 误弃用过半），违背「缺失补齐继续聚类」的设计
        row_bad = np.isinf(matrix).any(axis=1)
        if row_bad.any():
            excluded_sample_ids.extend([sid for sid, bad in zip(sample_ids, row_bad) if bad])
            matrix = matrix[~row_bad]
        kept_ids = [str(sample_id) for sample_id, keep in zip(sample_ids, ~row_bad) if keep]
        # 整批全部弃用的空矩阵（如 (0, 列数)）不能入收集：partial_fit/
        # StandardScaler 收到 0 行数组直接崩（2026-12-04 用户实测 7 万样本
        # tighten_test2 报 shape=(0, 6)）；其余批次仍有可用行时整体照常聚类
        if kept_ids:
            collected.append((kept_ids, matrix))
        # seen 校验按「所有范围行都被读到」计（弃用行也算已读）；可用行数单独校验
        seen_count += len(sample_ids)
        if on_batch is not None:
            on_batch()
    if seen_count != expected_count:
        raise ValueError("CLUSTER_SAMPLE_ID_COUNT_MISMATCH")
    kept_count = sum(len(matrix) for _, matrix in collected)
    if kept_count == 0:
        # 全部样本都不合规（±inf/无法解析）：明确告知用户更换数据，而非静默失败
        raise ValueError("CLUSTER_INPUT_INVALID")
    if kept_count < 3:
        raise ValueError("CLUSTER_TOO_FEW_ROWS")
    matrices = [matrix for _, matrix in collected]
    imputation_values: np.ndarray | None = None
    if matrices:
        all_matrix = np.vstack(matrices)
        imputation_values = np.nanmedian(all_matrix, axis=0)
        imputation_values = np.where(np.isfinite(imputation_values), imputation_values, 0.0)
        for index, matrix in enumerate(matrices):
            bad_rows, bad_cols = np.where(~np.isfinite(matrix))
            if bad_rows.size:
                # 缺失（NaN/None/脏值强转）按所在列的中位数补齐；布尔掩码定位
                # 赋值——不能用 np.where 三元广播（一维值数组与矩阵形状不匹配）
                matrix[bad_rows, bad_cols] = imputation_values[bad_cols]
                matrices[index] = matrix
    # 缺失补缺值入档（列名→中位数）：分配阶段对原始行按同值补齐
    imputation_map = dict(zip(columns, map(float, imputation_values)))
    sample_iter = list(zip(
        [ids for ids, _ in collected],
        matrices,
    ))

    scaler = StandardScaler()
    raw_eval_collector = _EvalRowCollector(expected_count, task_revision=task_revision, seed=seed) if raw_importance is None else None
    for sample_ids, matrix in sample_iter:
        scaler.partial_fit(matrix)
        if raw_eval_collector is not None:
            for sample_id, vector in zip(sample_ids, matrix):
                raw_eval_collector.add(sample_id, vector)

    if raw_importance is None:
        raw_rows = raw_eval_collector.rows() if raw_eval_collector is not None else []
        if len(raw_rows) < 3:
            raise ValueError("FEATURE_IMPORTANCE_UNAVAILABLE")
        raw_matrix = np.stack([item[2] for item in raw_rows])
        if len(np.unique(raw_matrix, axis=0)) < 2:
            raise ValueError("FEATURE_IMPORTANCE_UNAVAILABLE")
        raw_importance = _permutation_importance_vector(model, raw_matrix, columns, seed)

    evaluation_limit = expected_count if expected_count <= 100_000 else 50_000
    weights_root = np.sqrt(raw_importance)
    collector = _EvalRowCollector(expected_count, task_revision=task_revision, seed=seed)
    weighted_space_has_distinct = False
    first_weighted_row: np.ndarray | None = None
    density_rows: list[np.ndarray] = [] if cluster_method == CLUSTER_METHOD_UMAP_HDBSCAN else None
    for sample_ids, matrix in sample_iter:
        weighted = scaler.transform(matrix) * weights_root
        if first_weighted_row is None and len(weighted):
            first_weighted_row = weighted[0]
        if first_weighted_row is not None and not weighted_space_has_distinct:
            if np.any(np.any(weighted != first_weighted_row, axis=1)):
                weighted_space_has_distinct = True
        if density_rows is not None:
            # The density route needs the full weighted matrix (scope hard cap
            # UMAP_HDBSCAN_HARD_MAX_SAMPLES; >20k rows fit on a deterministic
            # sample and the bundle assigns the rest), not the bounded subset.
            density_rows.append(np.array(weighted, dtype=float, copy=True))
        for sample_id, vector in zip(sample_ids, weighted):
            collector.add(sample_id, vector)
        if on_batch is not None:
            on_batch()

    # 流式读取/加权遍完成，进入纯计算段（轮廓系数选 K / KMeans / UMAP+HDBSCAN
    # 拟合）——该段没有逐批回调，调用方借此推进阶段进度（2026-12-04 用户反馈
    # 小数据集流式遍在节流窗口内跑完，进度一直停在 10% 直到拟合结束）
    if on_phase is not None:
        on_phase("fitting")

    if density_rows is not None:
        if not weighted_space_has_distinct:
            raise ValueError("CLUSTER_DEGENERATE_FEATURE_SPACE")
        full_matrix = np.concatenate(density_rows, axis=0) if len(density_rows) > 1 else density_rows[0]
        if full_matrix.shape[0] != expected_count:
            raise ValueError("CLUSTER_SAMPLE_ID_COUNT_MISMATCH")
        if expected_count > UMAP_HDBSCAN_HARD_MAX_SAMPLES:
            raise ValueError("CLUSTER_METHOD_SCOPE_TOO_LARGE")
        # 大范围（>2 万，2026-12-07 用户实测 7 万样本被旧上限挡住）：按样本身份
        # 确定性抽样 ≤2 万拟合密度结构，拟合束持久化后由分配阶段对全量行
        # transform+approximate_predict——UMAP 对大范围不再一刀切拒绝；
        # labels/散点/噪声计数取拟合子集（代表性统计），全量分配在预览批次进行
        all_density_ids: list[str] = [sample_id for ids, _ in sample_iter for sample_id in ids]
        fit_matrix = full_matrix
        fit_sampling: dict[str, object] = {}
        if expected_count > UMAP_HDBSCAN_MAX_SAMPLES:
            fit_indices, fit_hash = deterministic_sample_indices(
                all_density_ids,
                task_revision=task_revision,
                seed=seed,
                limit=UMAP_HDBSCAN_MAX_SAMPLES,
            )
            fit_matrix = full_matrix[np.asarray(fit_indices, dtype=int)]
            fit_sampling = {
                "fit_scope": "deterministic_sample",
                "fit_sample_count": int(fit_matrix.shape[0]),
                "fit_sampling_hash": fit_hash,
            }
        labels, found_clusters, noise_count, model_ref, fit_params, embedding = _fit_umap_hdbscan(
            fit_matrix,
            seed=seed,
            model_store=model_store,
            cluster_params=cluster_params,
        )
        weights = {column: float(value) for column, value in zip(columns, raw_importance)}
        preprocessing = {
            "version": "weighted-clustering-v1",
            "fit_scope": "frozen_task_sample_scope",
            "fit_algorithm": "umap_hdbscan",
            "fit_params": {**fit_params, **fit_sampling},
            "feature_columns": tuple(columns),
            "standardizer": {
                "mean": tuple(float(value) for value in scaler.mean_),
                "scale": tuple(float(value) for value in scaler.scale_),
            },
        }
        # Scatter from the UMAP embedding's first two components: that is the
        # space clustering actually ran in, so the preview matches the
        # assignment geometry instead of interleaving clusters like a PCA of
        # the original feature space does.
        evaluation_rows = collector.rows()
        scatter_points = _embedding_scatter(embedding, labels)
        return ClusterArtifact(
            labels=(),
            k_scores={},
            excluded_sample_ids=tuple(excluded_sample_ids),
            selected_k=found_clusters,
            seed=int(seed),
            weights=weights,
            feature_map=FeatureMap(tuple(columns), {}),
            imputation=imputation_map,            sample_count_evaluated=expected_count,
            total_sample_count=expected_count,
            sampling_mode="all_rows",
            sampling_hash=_evaluation_sample_hash(
                evaluation_rows,
                task_revision=task_revision,
                seed=seed,
            ),
            preprocessing=preprocessing,
            centers=(),
            importance_method=importance_method,
            scatter_points=scatter_points,
            scatter_axes={"x": "UMAP-1", "y": "UMAP-2"},
            method=CLUSTER_METHOD_UMAP_HDBSCAN,
            noise_count=noise_count,
            model_ref=model_ref,
        )

    evaluation_rows = collector.rows()
    sampling_mode = collector.sampling_mode
    if len(evaluation_rows) < 3:
        raise ValueError("CLUSTER_TOO_FEW_ROWS")
    if not weighted_space_has_distinct:
        raise ValueError("CLUSTER_DEGENERATE_FEATURE_SPACE")
    evaluation_matrix = np.stack([item[2] for item in evaluation_rows])
    if len(np.unique(evaluation_matrix, axis=0)) < 2:
        raise ValueError("CLUSTER_SILHOUETTE_UNAVAILABLE")
    upper_k = min(max(2, int(max_k)), len(evaluation_matrix) - 1)
    if upper_k < 2:
        raise ValueError("CLUSTER_TOO_FEW_ROWS")
    scores: dict[int, float] = {}
    for k in range(2, upper_k + 1):
        labels = KMeans(n_clusters=k, random_state=seed, n_init=10).fit_predict(evaluation_matrix)
        if len(set(labels)) < 2:
            continue
        scores[k] = float(silhouette_score(evaluation_matrix, labels))
    if not scores:
        raise ValueError("CLUSTER_SILHOUETTE_UNAVAILABLE")
    selected_k = max(scores, key=lambda key: (scores[key], -key))

    final = KMeans(n_clusters=selected_k, random_state=seed, n_init=10).fit(evaluation_matrix)
    if expected_count <= 100_000:
        centers = final.cluster_centers_
        fit_algorithm = "sklearn_kmeans"
        fit_iterations = int(getattr(final, "n_iter_", 0))
    else:
        centers, fit_iterations = _fit_streaming_lloyd_kmeans(
            batches,
            columns=columns,
            scaler=scaler,
            weights_root=weights_root,
            initial_centers=final.cluster_centers_,
            expected_count=expected_count,
            on_batch=on_batch,
        )
        fit_algorithm = "streaming_full_batch_lloyd_kmeans"

    evaluation_labels = getattr(final, "labels_", None)
    scatter_points, scatter_axes = (
        _scatter_projection(evaluation_matrix, evaluation_labels)
        if evaluation_labels is not None
        else ((), {})
    )

    weights = {column: float(value) for column, value in zip(columns, raw_importance)}
    preprocessing = {
        "version": "weighted-clustering-v1",
        "fit_scope": "frozen_task_sample_scope",
        "fit_algorithm": fit_algorithm,
        "fit_iterations": fit_iterations,
        "feature_columns": tuple(columns),
        "standardizer": {
            "mean": tuple(float(value) for value in scaler.mean_),
            "scale": tuple(float(value) for value in scaler.scale_),
        },
    }
    return ClusterArtifact(
        labels=(),
        k_scores=scores,
        excluded_sample_ids=tuple(excluded_sample_ids),
        selected_k=selected_k,
        seed=int(seed),
        weights=weights,
        feature_map=FeatureMap(tuple(columns), {}),
        imputation=imputation_map,
        sample_count_evaluated=len(evaluation_rows),
        total_sample_count=expected_count,
        sampling_mode=sampling_mode,
        sampling_hash=_evaluation_sample_hash(
            evaluation_rows,
            task_revision=task_revision,
            seed=seed,
        ),
        preprocessing=preprocessing,
        centers=tuple(tuple(float(item) for item in row) for row in centers),
        importance_method=importance_method,
        scatter_points=scatter_points,
        scatter_axes=scatter_axes,
        method=CLUSTER_METHOD_WEIGHTED_KMEANS,
    )


def build_weighted_clusters(
    frame: pd.DataFrame,
    model: object,
    feature_contract: InputContract,
    seed: int,
    max_k: int = 8,
    task_revision: int = 0,
    sample_ids: Sequence[object] | None = None,
    feature_importance: Mapping[str, float] | Sequence[float] | None = None,
    importance_method_hint: str | None = None,
    cluster_method: str = CLUSTER_METHOD_WEIGHTED_KMEANS,
    model_store: Callable[[dict], str] | None = None,
    cluster_params: Mapping[str, object] | None = None,
) -> ClusterArtifact:
    if cluster_method not in CLUSTER_METHODS:
        raise ValueError("CLUSTER_METHOD_INVALID")
    if cluster_method == CLUSTER_METHOD_UMAP_HDBSCAN and len(frame) > UMAP_HDBSCAN_MAX_SAMPLES:
        raise ValueError("CLUSTER_METHOD_SCOPE_TOO_LARGE")
    if frame.empty:
        raise ValueError("CLUSTER_INPUT_EMPTY")
    columns = list(feature_contract.feature_columns)
    matrix = _numeric_feature_matrix(frame, columns)
    scaler = StandardScaler().fit(matrix)
    scaled = scaler.transform(matrix)
    if feature_importance is None:
        try:
            raw_importance = _extract_importance(model, len(columns))
            importance_method = "estimator_native"
        except ValueError:
            raw_importance = _permutation_importance_vector(model, matrix, columns, seed)
            importance_method = "permutation"
    else:
        raw_importance = _frozen_importance_values(feature_importance, columns)
        importance_method = importance_method_hint or "frozen_artifact"
    weighted = scaled * np.sqrt(raw_importance)
    if not np.any(np.any(weighted != weighted[0], axis=1)):
        raise ValueError("CLUSTER_DEGENERATE_FEATURE_SPACE")
    row_count = len(weighted)
    evaluation_ids = tuple(frame.index) if sample_ids is None else tuple(sample_ids)
    if len(evaluation_ids) != row_count:
        raise ValueError("CLUSTER_SAMPLE_ID_COUNT_MISMATCH")

    if cluster_method == CLUSTER_METHOD_UMAP_HDBSCAN:
        labels, found_clusters, noise_count, model_ref, fit_params, embedding = _fit_umap_hdbscan(
            weighted,
            seed=seed,
            model_store=model_store,
            cluster_params=cluster_params,
        )
        weights = {column: float(value) for column, value in zip(columns, raw_importance)}
        preprocessing = {
            "version": "weighted-clustering-v1",
            "fit_scope": "frozen_task_sample_scope",
            "fit_algorithm": "umap_hdbscan",
            "fit_params": fit_params,
            "feature_columns": tuple(columns),
            "standardizer": {
                "mean": tuple(float(value) for value in scaler.mean_),
                "scale": tuple(float(value) for value in scaler.scale_),
            },
        }
        return ClusterArtifact(
            labels=tuple(int(value) for value in labels),
            k_scores={},
            selected_k=found_clusters,
            seed=int(seed),
            weights=weights,
            feature_map=FeatureMap(tuple(columns), {}),
            sample_count_evaluated=row_count,
            total_sample_count=row_count,
            sampling_mode="all_rows",
            sampling_hash=deterministic_sample_indices(
                evaluation_ids, task_revision=task_revision, seed=seed, limit=row_count,
            )[1],
            preprocessing=preprocessing,
            centers=(),
            importance_method=importance_method,
            scatter_points=_embedding_scatter(embedding, labels),
            scatter_axes={"x": "UMAP-1", "y": "UMAP-2"},
            method=CLUSTER_METHOD_UMAP_HDBSCAN,
            noise_count=noise_count,
            model_ref=model_ref,
        )

    if row_count > 100_000:
        eval_indices, sampling_hash = deterministic_sample_indices(
            evaluation_ids,
            task_revision=task_revision,
            seed=seed,
        )
        sampling_mode = "deterministic_hash_sample"
    else:
        eval_indices, sampling_hash = deterministic_sample_indices(
            evaluation_ids,
            task_revision=task_revision,
            seed=seed,
            limit=row_count,
        )
        sampling_mode = "all_rows"
    eval_matrix = weighted[eval_indices]
    upper_k = min(max(2, int(max_k)), len(eval_matrix) - 1)
    if upper_k < 2:
        raise ValueError("CLUSTER_TOO_FEW_ROWS")
    scores: dict[int, float] = {}
    for k in range(2, upper_k + 1):
        labels = KMeans(n_clusters=k, random_state=seed, n_init=10).fit_predict(eval_matrix)
        if len(set(labels)) < 2:
            continue
        scores[k] = float(silhouette_score(eval_matrix, labels))
    if not scores:
        raise ValueError("CLUSTER_SILHOUETTE_UNAVAILABLE")
    selected_k = max(scores, key=lambda key: (scores[key], -key))
    final = KMeans(n_clusters=selected_k, random_state=seed, n_init=10).fit(weighted)
    weights = {column: float(value) for column, value in zip(columns, raw_importance)}
    feature_map = FeatureMap(tuple(columns), {})
    preprocessing = {
        "version": "weighted-clustering-v1",
        "fit_scope": "frozen_task_sample_scope",
        "feature_columns": tuple(columns),
        "standardizer": {
            "mean": tuple(float(value) for value in scaler.mean_),
            "scale": tuple(float(value) for value in scaler.scale_),
        },
    }
    scatter_points, scatter_axes = _scatter_projection(eval_matrix, final.labels_[eval_indices])
    return ClusterArtifact(
        labels=tuple(int(value) for value in final.labels_),
        k_scores=scores,
        selected_k=selected_k,
        seed=int(seed),
        weights=weights,
        feature_map=feature_map,
        sample_count_evaluated=len(eval_indices),
        total_sample_count=row_count,
        sampling_mode=sampling_mode,
        sampling_hash=sampling_hash,
        preprocessing=preprocessing,
        centers=tuple(tuple(float(item) for item in row) for row in final.cluster_centers_),
        importance_method=importance_method,
        scatter_points=scatter_points,
        scatter_axes=scatter_axes,
        method=CLUSTER_METHOD_WEIGHTED_KMEANS,
    )
