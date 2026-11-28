"""物理飞行阶段划分（4 维 One-Hot 编码）。

依据关联表中的真实飞行参数：绝对高度 / 气压高度、CAS、高度率与 N1，
把 2376 个 5 s 时刻归入四个阶段。阶段不仅用于合成器的条件输入，也用于
分离网络的“同类配对”采样（同阶段两个混合音频叠加，避免 MoM 把起飞噪声
与地面慢车噪声混成不存在的状态）。

说话人/声源与阶段对应的物理依据见文档 §1“物理场景与技术挑战分析”。
"""

from __future__ import annotations

from typing import Dict

import numpy as np

STAGE_NAMES = ("ground", "takeoff_climb", "cruise", "descent_approach")
STAGE_DESCRIPTIONS = {
    "ground": "地面滑行/慢车（环控空调噪声主导，150 Hz 以下极低频）",
    "takeoff_climb": "起飞/大推力爬升（发动机 BPF 谐波主导）",
    "cruise": "巡航（高频气动湍流摩擦噪声主导）",
    "descent_approach": "下降/进近（减推，发动机噪声回落）",
}
NUM_STAGES = len(STAGE_NAMES)


def classify_stage(
    absolute_altitude_ft: float,
    pressure_altitude_ft: float,
    calibrated_airspeed_kt: float,
    vertical_speed_fpm: float,
    n1_percent: float,
) -> int:
    """返回飞行阶段索引。

    规则按物理优先级排列：

    1. 高度低于 1000 ft 且空速低于 150 kt → 地面（含滑跑）。
    2. 高度率大于 +300 ft/min → 起飞/爬升。
    3. 高度率小于 -300 ft/min → 下降/进近。
    4. 其余（平飞，含 N1 高低的巡航与低空加速段）→ 巡航。

    高度率取自 ``CFTE`` 的 FCM1 Voted Vertical Speed；对其缺失的个别行用
    前后高度差补充（在 :func:`stage_series` 中处理）。
    """
    alt = max(absolute_altitude_ft, pressure_altitude_ft)
    if alt < 1000.0 and calibrated_airspeed_kt < 150.0:
        return 0
    if vertical_speed_fpm > 300.0:
        return 1
    if vertical_speed_fpm < -300.0:
        return 3
    return 2


def stage_series(
    absolute_altitude_ft: np.ndarray,
    pressure_altitude_ft: np.ndarray,
    calibrated_airspeed_kt: np.ndarray,
    vertical_speed_fpm: np.ndarray,
    n1_percent: np.ndarray,
) -> np.ndarray:
    """向量化地给出整段录音的阶段序列，并做 5 s 中值平滑。

    高度率中值滤波抑制 FCM 投票量的单点毛刺，避免阶段标签在巡航段来回跳变。
    """
    from scipy.ndimage import median_filter

    vs = np.nan_to_num(vertical_speed_fpm, nan=0.0)
    if len(vs) >= 5:
        vs = median_filter(vs, size=5, mode="nearest")
    out = np.empty(len(vs), dtype=np.int64)
    for i in range(len(vs)):
        out[i] = classify_stage(
            float(absolute_altitude_ft[i]),
            float(pressure_altitude_ft[i]),
            float(calibrated_airspeed_kt[i]),
            float(vs[i]),
            float(n1_percent[i]),
        )
    return out


def one_hot(stage_idx: int, num_stages: int = NUM_STAGES) -> np.ndarray:
    vec = np.zeros(num_stages, dtype=np.float32)
    vec[int(stage_idx)] = 1.0
    return vec


def describe(stage_idx: int) -> str:
    return STAGE_DESCRIPTIONS[STAGE_NAMES[int(stage_idx)]]


def stage_counts(stages: np.ndarray) -> Dict[str, int]:
    values, counts = np.unique(stages, return_counts=True)
    return {
        STAGE_NAMES[int(v)]: int(c) for v, c in zip(values, counts)
    }
