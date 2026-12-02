"""自动标注的特征工程重放回归（2026-12-01，用户反馈「模型消费必须带特征工程」）。

智能体冠军的输入是 S2 特征工程后的表；自动标注的数据集往往是原始数据
（缺 S2 生成列）——此前直接报「注册模型输入列不存在：<生成列>」。修复后：
随冠军工件落盘的定稿脚本（runner._persist_s3_champion → 注册透传
conversion_metadata → load_registered_annotation_model 塞进 bundle）在
annotation_feature_frame 缺列时于同一沙箱重放后取特征列。

闭环自动化/应用编排/服务化重训此前已经通过配方 feature_script 桥接
（closed_loop_actions / orchestration_publish / servitize），本文件只覆盖
自动标注链的重放语义。
"""

import os
import sys
import unittest

sys.path.insert(0, ".")

os.environ.setdefault("LLM_MASTER_KEY", __import__(
    "cryptography.fernet", fromlist=["Fernet"]
).Fernet.generate_key().decode("ascii"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from app.services.spot_weld_features import QualityPipelineError  # noqa: E402
from app.services.spot_weld_quality import annotation_feature_frame  # noqa: E402


def _raw_frame(rows: int = 10) -> pd.DataFrame:
    return pd.DataFrame({
        "ACTUAL_TORQUE": [25.0 + (i % 5) * 0.2 for i in range(rows)],
        "TARGET_TORQUE": [26.0] * rows,
    })


_SCRIPT_OK = (
    "import pandas as pd\n"
    "def transform(df):\n"
    "    out = df.copy()\n"
    "    out['TORQUE_DEVIATION'] = out['ACTUAL_TORQUE'] - out['TARGET_TORQUE']\n"
    "    return out\n"
)


class TestAnnotationFeatureReplay(unittest.TestCase):
    def test_replays_agent_feature_script_when_columns_missing(self):
        """缺 S2 生成列 + bundle 带 feature_script：重放后成功取特征列。"""
        bundle = {
            "feature_schema_names": ["ACTUAL_TORQUE", "TORQUE_DEVIATION"],
            "feature_script": _SCRIPT_OK,
        }
        features = annotation_feature_frame(_raw_frame(), bundle)
        self.assertEqual(list(features.columns), bundle["feature_schema_names"])
        self.assertEqual(len(features), 10)
        self.assertTrue(np.isfinite(features.to_numpy(dtype=np.float64)).all())

    def test_full_feature_columns_present_skips_replay(self):
        """数据集已是特征表（列齐全）：不重放，直接选列。"""
        frame = _raw_frame()
        frame["TORQUE_DEVIATION"] = frame["ACTUAL_TORQUE"] - frame["TARGET_TORQUE"]
        bundle = {
            "feature_schema_names": list(frame.columns),
            "feature_script": "raise AssertionError('must not execute')",
        }
        features = annotation_feature_frame(frame, bundle)
        self.assertEqual(list(features.columns), list(frame.columns))

    def test_replay_failure_keeps_original_error(self):
        """重放产物行数不符：保留原 QUALITY_INPUT_COLUMNS_INVALID（不吞异常伪装成功）。"""
        bundle = {
            "feature_schema_names": ["ACTUAL_TORQUE", "TORQUE_DEVIATION"],
            "feature_script": "def transform(df):\n    return df.head(3)\n",
        }
        with self.assertRaises(QualityPipelineError) as ctx:
            annotation_feature_frame(_raw_frame(), bundle)
        self.assertIn("TORQUE_DEVIATION", str(ctx.exception))

    def test_missing_script_still_errors(self):
        """无 feature_script（历史注册版本/平台引擎模型）：保持原报错不变。"""
        bundle = {
            "feature_schema_names": ["ACTUAL_TORQUE", "TORQUE_DEVIATION"],
        }
        with self.assertRaises(QualityPipelineError):
            annotation_feature_frame(_raw_frame(), bundle)


class TestModelLoaderDistinctSafety(unittest.TestCase):
    """注册模型加载查询的 PG DISTINCT 安全性（2026-12-02 实测回归）。

    join 后 `.distinct().one_or_none()` 会把 model_libraries 整行（含
    metrics/params/tags JSON 列）拉进等值去重——PostgreSQL 的 json 类型
    没有等值运算符，直接 UndefinedFunction 崩（SQLite 无此差异，功能测试
    测不出，栈内 HTTP 复现验证）。回归锚=源码不得再出现整行 distinct。
    """

    def test_registered_model_loaders_do_not_distinct_whole_rows(self):
        import inspect
        from pathlib import Path

        from app.services import spot_weld_quality

        source = inspect.getsource(spot_weld_quality)
        self.assertNotIn(
            ".distinct().one_or_none()",
            source,
            "模型加载查询回到整行 DISTINCT——PG json 列无等值运算符会崩",
        )


if __name__ == "__main__":
    unittest.main()
