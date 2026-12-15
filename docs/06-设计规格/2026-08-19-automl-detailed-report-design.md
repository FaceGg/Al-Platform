# AutoML 详细报告设计

## 目标

基于已完成的 AutoML 作业生成一份持久化的、限定在项目范围内的报告，并在任务页面上展示包含五个标签页的预览。

## 合同

- `POST /api/training/jobs/{job_id}/automl-report` 生成或复用最新的有效报告。
- `GET /api/training/jobs/{job_id}/automl-report/artifacts/{artifact_key}` 下载一个白名单内的制品。
- ZIP 中恰好包含 `AutoML全流程报告.xlsx`、`automl_results.csv`、`automl_comparison.png`、`feature_importance_automl.png` 和 `clustering_automl.png`。
- 工作簿中恰好包含 `总览`、`AutoML选型`、`聚类画像`、`特征重要性` 和 `推理结果`。

## 分析

特征重要性取自最佳模型，依次采用 `feature_importances_`、`coef_` 的绝对值，最后采用确定性的置换重要性（permutation importance）。标准化后的特征会乘以归一化重要性权重的平方根；KMeans 按轮廓系数（silhouette score）在 K=2..8 范围内搜索，得分相同时取较小的 K。

报告清单（manifest）存储在重新赋值的 `TrainingJob.metrics` 值中，包含来源指纹、制品 ID，以及最多 100 行推理结果的预览。制品下载仍需项目授权，并使用固定的键白名单。
