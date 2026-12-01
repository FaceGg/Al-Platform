"""智能体 S3 无监督训练器（task_type="anomaly" 专用）。

与 executor.lightweight_trainer 同构的返回形状（metrics / topk_metrics /
importance / data_fidelity / champion_*），内部复用 M1 引擎核心
（automl_anomaly 的合成异常基准 + 评估器 + 稳定性）在 iforest/ocsvm
两族间轻量搜索。S4 门禁按 synthetic_auc 主键判定（hard_gates 的
REVERSE_GATE_KEYS 对 normal_fpr 做反向比较）。
"""

from __future__ import annotations

import numpy as np

from app.services.automl_anomaly import (
    ANOMALY_DEFAULT_CONTAMINATION,
    ANOMALY_MIN_ROWS,
    ANOMALY_SEGMENT_MIN_ROWS,
    build_synthetic_benchmark,
    evaluate_anomaly_candidate,
    normalize_anomaly_contamination,
)
from app.services.automl_catalog import AlgorithmUnavailable, resolve_algorithm_families

# 目录族 id 与无监督白名单天然一致（M1 目录层互斥保证监督族不可见）。
_ANOMALY_HYPERPARAMS = {
    "iforest": {"n_estimators": 200, "max_samples": 512},
    "ocsvm": {"nu": 0.05, "kernel": "rbf", "gamma": "scale"},
}


def anomaly_trainer(feature_frame, _y, hints: dict) -> dict:
    """无监督 S3 验收训练：两族同台 + 合成异常基准评估，synthetic_auc 选优。

    签名与 lightweight_trainer 对齐（feature_frame, y, hints）——y 恒为
    None（无监督无标签），保留参数位只为调用点形状统一。
    hints：algorithm_whitelist（目录族 id 白名单，硬约束同监督侧）、
    contamination（guidance.modeling.contamination）、condition_column
    （分工况建模 §3.6：指定后按工况值切分数据分别建模，冠军取各工况
    最差检出能力——保证每个工况都可用；路由部署拓扑二期）。
    工况段护栏与引擎统一（§6.6E 共享常量 ANOMALY_SEGMENT_MIN_ROWS=200）：
    不足段的工况并入默认段，不独立建模。
    """
    import pandas as pd

    hints = dict(hints or {})
    contamination = normalize_anomaly_contamination(hints.get("contamination"))
    full_data = bool(hints.get("full_data", True))
    frame = feature_frame if isinstance(feature_frame, pd.DataFrame) else pd.DataFrame(feature_frame)
    condition_column = str(hints.get("condition_column") or "").strip() or None
    if condition_column and condition_column not in frame.columns:
        raise ValueError(f"condition column {condition_column} not in features")
    if condition_column:
        # 分工况切分（§3.6）：每工况独立走完整训练评估，冠军取「最差工况」
        # ——任何一个工况不达标即整体不达标（保守）。
        # 段护栏与引擎统一（§6.6E，共享常量 ANOMALY_SEGMENT_MIN_ROWS=200）：
        # 独立工况段需 ≥200 行；不足段并入默认段（引擎同口径），小样本分片
        # 的 fpr 门禁不再随机挂。**不得**训练违反护栏的段——全部段都低于
        # 护栏时合并为单一默认段（全量）；合并后仍不足建模下限时 fail-loud。
        segments: list[tuple[str, pd.DataFrame]] = []
        small_frames: list[pd.DataFrame] = []
        for value, segment in frame.groupby(condition_column, sort=True):
            feature_only = segment.drop(columns=[condition_column])
            if len(feature_only) >= ANOMALY_SEGMENT_MIN_ROWS:
                segments.append((f"{condition_column}={value}", feature_only))
            else:
                small_frames.append(feature_only)
        merge_note: dict | None = None
        if small_frames:
            default_frame = pd.concat(small_frames, ignore_index=True)
            if len(default_frame) >= ANOMALY_MIN_ROWS:
                segments.append((f"{condition_column}=__DEFAULT__", default_frame))
                merge_note = {
                    "merged_small_segments": len(small_frames),
                    "rows": int(len(default_frame)),
                }
            elif segments:
                # 小段合并后仍不足建模下限、且已有达标独立段：丢弃小段并留痕
                # （引擎同口径）。
                merge_note = {
                    "merged_small_segments": len(small_frames),
                    "rows": int(len(default_frame)),
                    "dropped": True,
                }
            else:
                # 全部工况段都低于护栏：合并后即全量默认段；仍不足建模下限时
                # 直接失败（不静默训练违规段）。
                raise ValueError(
                    "condition column produced no usable segments "
                    f"(each needs ≥{ANOMALY_SEGMENT_MIN_ROWS} rows; merged rows "
                    f"{len(default_frame)} < {ANOMALY_MIN_ROWS} for the default segment)"
                )
        segment_results = []
        for label, segment_frame in segments:
            result = _train_single(segment_frame, hints, contamination, full_data)
            result["segment"] = label
            result["data_fidelity"]["rows"] = int(len(segment_frame))
            segment_results.append(result)
        # 汇总冠军 = 各工况同一族配置下按最差 synthetic_auc 的族（各工况独立训练，
        # 输出每工况最佳与整体最差，验收按最差口径——任一工况不可用即整体不可用）
        worst = min(segment_results, key=lambda item: item["metrics"]["synthetic_auc"])
        aggregated = {
            "metrics": worst["metrics"],
            "topk_metrics": [
                {"synthetic_auc": item["metrics"]["synthetic_auc"]} for item in segment_results
            ],
            "importance": [],
            "minority_test_count": None,
            "data_fidelity": {
                "full_data": full_data, "paradigm": "unsupervised",
                "total_rows": int(len(frame)),
                "condition_column": condition_column,
                "segments": [item["segment"] for item in segment_results],
                # 段护栏留痕（§6.6E）：低于 ANOMALY_SEGMENT_MIN_ROWS 的工况段
                # 并入默认段（dropped=True 表示合并后仍不足下限被丢弃）。
                "segment_guard": {
                    "min_rows": ANOMALY_SEGMENT_MIN_ROWS,
                    "merge": merge_note,
                },
            },
            "contamination": contamination,
            "evaluation": {
                **(segment_results[0].get("evaluation") or {}),
                "per_condition": [
                    {"segment": item["segment"], "synthetic_auc": item["metrics"]["synthetic_auc"],
                     "normal_fpr": item["metrics"]["normal_fpr"]}
                    for item in segment_results
                ],
                "worst_segment": worst["segment"],
            },
            "champion_model": worst["champion_model"],
            "champion_features": worst["champion_features"],
            "champion_algorithm": worst["champion_algorithm"],
        }
        return aggregated
    return _train_single(frame, hints, contamination, full_data)


def _train_single(frame, hints: dict, contamination: float, full_data: bool) -> dict:
    """单段（全量或单工况）训练评估。"""
    import numpy as np
    import pandas as pd

    import pandas as _pd

    _source = frame if isinstance(frame, _pd.DataFrame) else _pd.DataFrame(frame)
    # 非数值列剔除（必须最先做）：任务 8666…f5a79578 实测——S2 产出特征表
    # 混入字符串类别列（「底盘线」），to_numpy(float) 直接崩任务。同时剔除
    # 全 NaN 列（引擎侧同语义）。
    non_numeric = [
        str(name) for name in _source.columns
        if not _pd.api.types.is_numeric_dtype(_source[name])
    ]
    if non_numeric:
        _source = _source.drop(columns=non_numeric)
    all_nan = [
        str(name) for name in _source.columns
        if _source[name].isna().all()
    ]
    if all_nan:
        _source = _source.drop(columns=all_nan)

    matrix = _source.to_numpy(dtype=float)
    usable_columns = [str(name) for name in _source.columns]
    fidelity: dict = {
        "full_data": full_data,
        **({"removed_non_numeric_columns": non_numeric} if non_numeric else {}),
        **({"removed_all_nan_columns": all_nan} if all_nan else {}),
        "total_rows": int(len(matrix)),
        "paradigm": "unsupervised",
    }
    # 常数列剔除（与引擎 _execute_anomaly_job 同语义，§3.4 S2 兜底）：
    # 零方差特征毒害距离模型；StandardScaler 对常数列 scale_=1 不崩但拉低质量
    constant_columns = [
        str(name) for name in _source.columns
        if _source[name].nunique(dropna=True) <= 1
    ]
    if constant_columns:
        usable_frame = _source.drop(columns=constant_columns)
        matrix = usable_frame.to_numpy(dtype=float)
        usable_columns = [str(name) for name in usable_frame.columns]
        fidelity["removed_constant_columns"] = constant_columns
    # 标识符类列剔除（与引擎清洗同语义）：唯一值≈全行且量级巨大（如 2.1e18
    # 的主键序号）——进合成基准 uniform 采样会在 numpy 内部整数换算时溢出
    # （任务 c3cbd2fc 实测「high - low range exceeds valid bounds」），对
    # 无监督模型也是纯噪声。
    identifier_columns = [
        str(name) for name in _source.columns
        if str(name) not in constant_columns
        and _source[name].nunique(dropna=True) / max(1, _source[name].notna().sum()) > 0.98
        and float(_source[name].dropna().abs().max()) > 1e12
    ]
    if identifier_columns:
        usable_frame = _source.drop(columns=identifier_columns)
        matrix = usable_frame.to_numpy(dtype=float)
        usable_columns = [str(name) for name in usable_frame.columns]
        fidelity["removed_identifier_columns"] = identifier_columns
    # 行级 NaN 剔除（与引擎 _execute_anomaly_job 同口径，2026-12-01 任务
    # c3cbd2fc 实证）：含部分 NaN 的列（如单轴工位「二轴实际扭矩」55.6% NaN）
    # 会被列级清洗放行，但 NaN 在合成基准统计里传播成 NaN 区间——uniform
    # 报「high - low range exceeds valid bounds」；iforest/ocsvm fit 也不
    # 接受 NaN。处置=剔除不完整记录并留痕（不填充，不造数据）。
    _partial_nan = _source.isna().any(axis=1)
    if bool(_partial_nan.any()):
        fidelity["dropped_nan_rows"] = int(_partial_nan.sum())
        _source = _source.loc[~_partial_nan]
        matrix = _source[usable_columns].to_numpy(dtype=float)
    # 保护上限与监督侧同语义：关闭全量时 2 万行抽样（正常数据海量，
    # 抽样评估的合成基准统计量依然稳定）。
    if not full_data and len(matrix) > 20000:
        rng = np.random.default_rng(7)
        rows = np.sort(rng.choice(len(matrix), size=20000, replace=False))
        matrix = matrix[rows]
        fidelity["sampled_rows"] = int(len(matrix))
        fidelity["note"] = "non-full-data sampled training (20000 cap)"
    # 单段建模行数下限与引擎统一（ANOMALY_MIN_ROWS）：小样本分片的 fpr 门禁
    # 会随机挂（§6.6E），低于下限直接失败而非静默训练。
    if len(matrix) < ANOMALY_MIN_ROWS:
        raise ValueError(
            f"AutoML anomaly trainer requires at least {ANOMALY_MIN_ROWS} rows"
        )

    families = resolve_algorithm_families(
        [str(x) for x in hints.get("algorithm_whitelist") or []] or None,
        task="anomaly_detection",
    )
    # AE 不进 S3 轻量路径（§6.6D 出场策略同引擎）：单 trial 成本高一个量级，
    # S3 是 agent 闭环的实时验证路径，只跑快速双族；白名单显式点名时放行。
    whitelist = [str(x) for x in hints.get("algorithm_whitelist") or []]
    if not whitelist:
        families = tuple(family for family in families if family.id != "autoencoder")
    holdout_size = max(1, int(len(matrix) * 0.2))
    train_matrix, holdout_matrix = matrix[:-holdout_size], matrix[-holdout_size:]
    benchmark = build_synthetic_benchmark(train_matrix, holdout_matrix, random_seed=42)

    scored: list[dict] = []
    champion_result: dict | None = None
    champion_family = None
    champion_params: dict = {}
    for family in families:
        params = dict(_ANOMALY_HYPERPARAMS.get(family.id, {}))
        try:
            candidate_model = family.build("anomaly_detection", params)
        except AlgorithmUnavailable as unavailable:
            # 白名单显式点名的族在当前环境缺席（实测：无 torch 的 autoencoder
            # 崩整任务 193923b7）——跳过并记 unavailable（与引擎「族自动缺席」
            # 同语义），其余族继续。
            scored.append({"algorithm": family.id, "unavailable": True,
                           "note": str(unavailable)[:200]})
            continue
        metrics = evaluate_anomaly_candidate(
            candidate_model,
            train_matrix,
            holdout_matrix,
            benchmark,
            contamination=contamination,
            random_seed=42,
            compute_stability=True,
        )
        scored.append({"algorithm": family.id, "synthetic_auc": float(metrics["synthetic_auc"])})
        if champion_result is None or float(metrics["synthetic_auc"]) > float(champion_result["synthetic_auc"]):
            champion_result = metrics
            champion_family = family
            champion_params = params

    if champion_result is None or champion_family is None:
        # 全部候选族不可用：显式报错（信息进升级档案）而非 assert
        raise RuntimeError("无可用异常检测算法族（白名单内全部缺席，见 scored[].unavailable）")
    champion_model = champion_family.build("anomaly_detection", champion_params)
    champion_model.fit(train_matrix)
    metrics = {
        "synthetic_auc": round(float(champion_result["synthetic_auc"]), 4),
        "perturbation_recall": round(float(champion_result["perturbation_recall"]), 4),
        "normal_fpr": round(float(champion_result["normal_fpr"]), 4),
        "stability": round(float(champion_result.get("stability") or 0.0), 4),
    }
    result = {
        "metrics": metrics,
        "topk_metrics": [
            # unavailable 条目无 synthetic_auc（缺席族不参与 Top-K 排名）
            {"synthetic_auc": item["synthetic_auc"]}
            for item in scored
            if "synthetic_auc" in item
        ],
        # 无监督无传统重要性：M2 置空（泄漏进 top10 检查对空列表安全跳过），
        # 逐特征归因 top_contributors 在 M3 接线。
        "importance": [],
        "minority_test_count": None,
        "data_fidelity": fidelity,
        "contamination": contamination,
        "evaluation": {
            "acceptance_gates": champion_result.get("acceptance_gates"),
            "detection_recall_per_class": champion_result.get("detection_recall_per_class"),
            "threshold_score": champion_result.get("threshold_score"),
            "calibrated_threshold": champion_result.get("calibrated_threshold"),
            # 201 点分位标定表——随模型持久化（§3.2「阈值随模型持久化」）：
            # 推理侧判定锚点 + 运行期 PSI 漂移基线都依赖它。
            "calibration": champion_result.get("calibration"),
            "score_histograms": champion_result.get("score_histograms"),
            # 注入强度-检出率曲线（§3.3 第二层 S4 证据）
            "strength_curve": champion_result.get("strength_curve"),
            "synthetic_class_sizes": champion_result.get("synthetic_class_sizes"),
            "candidates": scored,
        },
        # 冠军模型运行时对象（进程内传给 runner；验收通过时物化为
        # anomaly joblib 工件——与监督侧 champion_model 同合同）
        "champion_model": champion_model,
        "champion_features": usable_columns,
        "champion_algorithm": champion_family.id,
    }
    return result
