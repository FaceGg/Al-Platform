"""弱监督聚类流式路径的特征重放回归（2026-12-03，用户实测新自动任务 CLUSTER_FEATURE_MISSING）。

2026-12-02 的修复只补了策略决策路径（_replay_feature_rows，annotation_strategies）；
预览「发现阶段」的流式聚类走的是 annotation_preview_tasks 的
build_streaming_cluster_artifact_from_package，批次帧没接重放——原始数据缺
S2 生成列时仍然直接 CLUSTER_FEATURE_MISSING（聚类开启+模型特征空间必现）。
修复=批次帧统一过 _replay_feature_frame（同冠军特征脚本同沙箱重放；
失败/产物不合规原样返回，下游保留真实报错）。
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

from app.services.annotation_strategies import _replay_feature_frame  # noqa: E402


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


def _package(feature_script: str | None, feature_columns: list[str]) -> dict:
    package: dict = {"input_contract": {"feature_columns": feature_columns}}
    if feature_script is not None:
        package["feature_script"] = feature_script
    return package


class TestStreamingClusterFeatureReplay(unittest.TestCase):
    def test_replays_feature_script_for_raw_batch_frame(self):
        """原始批次帧缺 S2 生成列 + 工件带 feature_script：重放补齐特征列。"""
        frame = _replay_feature_frame(
            _package(_SCRIPT_OK, ["ACTUAL_TORQUE", "TORQUE_DEVIATION"]),
            _raw_frame(),
        )
        self.assertIn("TORQUE_DEVIATION", frame.columns)
        self.assertEqual(list(frame.index), list(_raw_frame().index))
        self.assertTrue(np.isfinite(frame.to_numpy(dtype=np.float64)).all())

    def test_full_columns_present_skips_replay(self):
        """批次帧已是特征表（列齐全）：不重放（脚本故意报错也绝不执行）。"""
        frame = _raw_frame()
        frame["TORQUE_DEVIATION"] = frame["ACTUAL_TORQUE"] - frame["TARGET_TORQUE"]
        replayed = _replay_feature_frame(
            _package("raise AssertionError('must not execute')", list(frame.columns)),
            frame,
        )
        self.assertEqual(list(replayed.columns), list(frame.columns))

    def test_replay_failure_returns_raw_frame_fail_closed(self):
        """重放产物行数不符：原样返回原始帧（下游按真实缺列报错，不伪装成功）。"""
        bad_script = "def transform(df):\n    return df.head(3)\n"
        raw = _raw_frame()
        replayed = _replay_feature_frame(
            _package(bad_script, ["ACTUAL_TORQUE", "TORQUE_DEVIATION"]),
            raw,
        )
        self.assertEqual(list(replayed.columns), list(raw.columns))
        self.assertNotIn("TORQUE_DEVIATION", replayed.columns)

    def test_missing_script_returns_raw_frame(self):
        """无 feature_script（历史注册版本/平台引擎模型）：原样返回原始帧。"""
        raw = _raw_frame()
        replayed = _replay_feature_frame(
            _package(None, ["ACTUAL_TORQUE", "TORQUE_DEVIATION"]),
            raw,
        )
        self.assertEqual(list(replayed.columns), list(raw.columns))


if __name__ == "__main__":
    unittest.main()
