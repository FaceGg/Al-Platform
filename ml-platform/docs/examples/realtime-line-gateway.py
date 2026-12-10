# -*- coding: utf-8 -*-
"""实时产线数据接入示例网关（质量管理 · 生产记录/预警链路）。

把产线侧增量数据（PLC/MES/CSV 增量）逐条推送到平台部署的推理 API。
每次调用 = 平台自动落一条推理明细（生产记录页可见）+ 判据引擎同步
判定预警（param_exceed / model_risk 等自动进预警中心）。

用法（现场机器只需 Python 3.9+，无第三方依赖）：
    python realtime-line-gateway.py

运行前改下面 CONFIG 区的四项：
    BASE_URL      平台地址（本机栈 http://127.0.0.1:5173；现场为平台服务器地址）
    DEPLOYMENT_ID 部署 ID（算法平台 · 模型库 · 已上线部署行里复制）
    API_KEY       部署的访问令牌（模型库 · 部署行 · 「访问令牌」区创建/复制）
    FEATURE_MAP   产线字段名 → 模型特征列名 的映射（按部署的特征清单改）

接入三对齐（缺一追溯链断）：
    1) sample_key 必须落在该部署对应数据集的样本键空间（DatasetSample.sample_id）；
    2) 场景的工况列名 = 部署声明的工况列名；
    3) context 保留键（sample_key/station/device/batch_no/shift/product/
       collected_at）会被写入推理明细专属列——生产记录页与批次追溯靠它们串联。

接口契约（后端 app/api/inference_production.py，已核实）：
    POST {BASE_URL}/api/v1/inference/{deployment_id}/predict
    Header: X-Inference-Api-Key: <令牌>；可选 X-Request-ID（幂等追踪）
    Body:   {"records": [{特征列: 值}, ...],        # 1~10000 行；服务端另有单批 100 行节流
             "context": [{保留键: 值}, ...]}        # 可选；长度必须与 records 一致
    响应:   {"request_id": "...", ...预测结果}

本示例默认「单条实时」模式（每 5 秒发一条 = 最接近产线节拍）；凑批模式
改 BATCH_SIZE 即可（≤100）。
"""
import http.client
import json
import random
import time
import uuid
from urllib.parse import urlsplit

# ---------------- CONFIG（现场按实际修改） ----------------
import os

BASE_URL = os.environ.get("GATEWAY_BASE_URL", "http://127.0.0.1:5173")
DEPLOYMENT_ID = os.environ.get("GATEWAY_DEPLOYMENT_ID", "9039d2aa-a709-457f-8415-bbfc6d4ee96e")   # 合成点焊部署（模型库 · 部署信息抽屉可复制）
API_KEY = os.environ.get("INFERENCE_API_KEY", "")   # 部署访问令牌：环境变量注入，勿硬编码入库
INTERVAL_SECONDS = 5      # （保留兼容）旧单条模式的节拍；凑批模式下不使用
BATCH_SIZE = 100          # 攒批上限=服务端单请求行数硬顶（超限 413）
FLUSH_SECONDS = 0.1       # 攒批窗口：满 100 条立即发，不足则每 0.1 秒清一次批（100ms 端到端延迟）
MAX_RETRIES = 3
ALLOWED_SCHEMES = ("http", "https")

# 产线字段名 → 模型特征列名。本部署（合成点焊 Random Forest）的 11 个特征列；
# 现场换成自己部署的特征清单（不符会 422 fail-closed，不会静默丢数据）。
FEATURE_MAP = {
    "plc_weld_time_ms": "weld_time_ms",
    "plc_actual_torque": "actual_torque",
    "plc_torque_peak": "torque_peak",
    "plc_torque_std": "torque_std",
    "plc_electrode_force": "electrode_force",
    "plc_current_mean": "current_mean",
    "plc_current_peak": "current_peak",
    "plc_voltage_mean": "voltage_mean",
    "plc_resistance_mean": "resistance_mean",
    "plc_spatter_count": "spatter_count",
    "plc_tip_dress_count": "tip_dress_count",
}

def read_next_record() -> dict | None:
    """【现场适配点】从产线数据源读一条增量数据，返回原始字段 dict。

    现场把本函数替换为真实数据源：
      - PLC：opcua/ads 客户端读当前节拍值
      - MES：轮询增量接口 / 消费中间表
      - CSV：记录文件偏移量，逐行追加读取
    返回 None 表示本节拍无新数据。
    """
    # 演示：生成一条**随机波动**的模拟数据（现场删除本段，换真实读取）。
    # 注意：值必须带随机波动——恒定值会偏离训练分布，触发平台的漂移监控
    # 持续发「模型漂移严重」通知（2026-12-09 实测教训：恒定值灌 2 万行后
    # 每个监控窗口都报 drift.severe）。
    return {
        "plc_weld_time_ms": 300 + random.randint(-15, 25),
        "plc_actual_torque": round(random.uniform(55.0, 60.0), 2),
        "plc_torque_peak": round(random.uniform(63.0, 68.0), 2),
        "plc_torque_std": round(random.uniform(0.2, 0.4), 3),
        "plc_electrode_force": round(random.uniform(2.2, 2.8), 2),
        "plc_current_mean": round(random.uniform(7.2, 8.4), 2),
        "plc_current_peak": round(random.uniform(9.5, 11.0), 2),
        "plc_voltage_mean": round(random.uniform(3.9, 4.2), 2),
        "plc_resistance_mean": round(random.uniform(115.0, 121.0), 1),
        "plc_spatter_count": random.randint(0, 4),
        "plc_tip_dress_count": random.randint(0, 1),
        "_meta": {
            "sample_key": "VIN-DEMO-" + uuid.uuid4().hex[:12].upper(),   # 必须在数据集样本键空间内
            "station": "ST-01",                # 工位编码（与场景工位一致）
            "batch_no": "B" + time.strftime("%Y%m%d") + "-01",
            "shift": random.choice(["day", "night"]),
            "collected_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        },
    }

# ---------------- 推送实现（一般无需修改） ----------------

def build_row(raw: dict) -> tuple[dict, dict | None]:
    """原始产线数据 → (一行特征 record, 一行 context)。"""
    meta = raw.pop("_meta", {})
    record = {model_col: raw[raw_col] for raw_col, model_col in FEATURE_MAP.items()}
    context = {key: meta[key] for key in
               ("sample_key", "station", "device", "batch_no", "shift",
                "product", "collected_at") if key in meta}
    return record, (context or None)


def build_payload(rows: list[dict], contexts: list[dict | None]) -> dict:
    """凑批 → 平台 predict 请求体。服务端契约：单请求 ≤100 行（超限 413）。"""
    payload: dict = {"records": rows}
    if any(contexts):
        payload["context"] = [c or {} for c in contexts]
    return payload


def _connection() -> tuple:
    """解析 CONFIG 里的平台地址：协议白名单校验后返回 (连接类, 主机, 端口, 路径前缀)。

    目标主机由现场配置显式给定（客户端脚本，无服务端请求转发）；协议仅允许
    http/https，防误配其它 scheme。"""
    parts = urlsplit(BASE_URL.strip())
    if parts.scheme not in ALLOWED_SCHEMES or not parts.hostname:
        raise ValueError(f"BASE_URL must be http(s)://host[:port], got: {BASE_URL}")
    conn_cls = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    return conn_cls, parts.hostname, parts.port, parts.path.rstrip("/")


def post_predict(payload: dict) -> dict:
    """调部署推理 API：带鉴权头与幂等 X-Request-ID；网络/5xx/429 指数退避。"""
    conn_cls, host, port, base_path = _connection()
    path = f"{base_path}/api/v1/inference/{DEPLOYMENT_ID}/predict"
    body = json.dumps(payload).encode("utf-8")
    request_id = uuid.uuid4().hex
    headers = {
        "Content-Type": "application/json",
        "X-Inference-Api-Key": API_KEY,
        "X-Request-ID": request_id,
    }
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        conn = conn_cls(host, port, timeout=15)
        try:
            conn.request("POST", path, body=body, headers=headers)
            response = conn.getresponse()
            raw_body = response.read().decode("utf-8", "replace")
            if response.status < 400:
                return json.loads(raw_body)
            if response.status in (401, 403, 404, 422):
                # 令牌/路径/特征清单错误——重试无意义，立即抛出让现场改配置
                raise RuntimeError(f"HTTP {response.status}: {raw_body[:200]}")
            last_error = RuntimeError(f"HTTP {response.status}: {raw_body[:200]}")
        except (OSError, http.client.HTTPException) as error:
            last_error = error            # 网络不可达/超时：指数退避重试
        finally:
            conn.close()
        time.sleep(min(2 ** attempt, 30))
    raise RuntimeError(f"predict failed after {MAX_RETRIES} retries: {last_error}")


def main() -> None:
    """高频产线节拍模式：**凑批推送**（2026-12-09 用户指出真实产线每秒数百帧）。

    服务端三个硬约束（已核实 app/api/inference_production.py）：
      - 单请求 ≤100 行（超限 413）——本脚本 BATCH_SIZE 默认 100；
      - 限流按「请求」计数（默认 10 请求/秒，环境变量
        INFERENCE_RATE_LIMIT_CAPACITY / _REFILL_PER_SECOND 可放大）——
        凑批 100 行/请求 × 10 请求/秒 ≈ 1000 行/秒，默认配置即够每秒几百帧；
      - 落库异步（响应不被写库阻塞）+ 明细快照按采样率 + 小时桶聚合。

    策略：读满 BATCH_SIZE 条立即发；不足则每 FLUSH_SECONDS 定时清一次批。
    """
    _connection()   # 启动即校验配置，坏配置不让进程空转
    print(f"gateway start → {BASE_URL} deployment={DEPLOYMENT_ID} batch={BATCH_SIZE}")
    rows: list[dict] = []
    contexts: list[dict | None] = []
    window_start = time.monotonic()
    sent_batches = 0
    while True:
        raw = read_next_record()
        if raw is not None:
            record, context = build_row(raw)
            rows.append(record)
            contexts.append(context)
        due = len(rows) >= BATCH_SIZE or (rows and time.monotonic() - window_start >= FLUSH_SECONDS)
        if due:
            try:
                result = post_predict(build_payload(rows, contexts))
                sent_batches += 1
                print(f"batch #{sent_batches}: {len(rows)} rows →",
                      json.dumps(result, ensure_ascii=False)[:160])
                rows, contexts = [], []
            except RuntimeError as error:
                print("rejected/dropped:", error)
                rows, contexts = [], []
            window_start = time.monotonic()
        elif raw is None:
            time.sleep(0.005)   # 无新数据时短暂让出 CPU；攒批窗口照常计时


if __name__ == "__main__":
    main()
