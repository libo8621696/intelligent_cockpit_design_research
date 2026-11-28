"""中文任务场景文字 → 噪声合成条件 → 音频 + 频谱。

ONNX 声学模型本身是**数值网络**（12 维飞行参数 + 4 维阶段），不解析自然
语言；因此部署架构分为三级：

1. **场景编译器**（本模块）——把中文需求解析成结构化条件；文本未给出的
   参数用两条物理/数据先验补全：
   * ISA 大气模型：由高度 + 修正空速推 TAS / Mach / SAT / TAT；
   * 后端数据库 kNN：同阶段的近邻片段给出 N1 / N2 / Leq / 俯仰等统计先验。
2. **ONNX 声学模型**（或 PyTorch 回退）——条件 → 谱模板 / 时域调制 / Leq。
3. **渲染器**——随机相位 + iSTFT 生成 5 s 双通道 WAV，并计算频谱图
   （:mod:`noise_sep.spectrum`）。

示例::

    python -m noise_sep.scenario --config configs/default.yaml \
        --text "现在在18000英尺高度，开始大推力爬升，俯仰角为5度，修正空速250节" \
        --out-dir runs/scenario --stem climb_18000ft

输出：``climb_18000ft.wav``、``climb_18000ft_spectrogram.png``、
``climb_18000ft_third_octave.png``、``climb_18000ft_spectrum.npz``、
``climb_18000ft.json``（解析结果 / 参数来源 / 置信度 / Leq）。
"""

from __future__ import annotations

import argparse
import json
import math
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .audio import write_wav
from .config import Config, resolve
from .database import FEATURE_KEYS, load_database
from .infer import SynthesisResult, load_deployment_engine
from .stages import NUM_STAGES, STAGE_NAMES, STAGE_DESCRIPTIONS
from .spectrum import (
    SpectrumData,
    compute_spectra,
    render_spectrogram_png,
    render_third_octave_png,
)

# --------------------------------------------------------------------------- #
#                              1. 文本解析                                      #
# --------------------------------------------------------------------------- #
_ALT_FT_PATTERNS = (
    r"(-?\d+(?:\.\d+)?)\s*(?:英尺|呎|ft|feet|foot)",
    r"(?:高度|海拔)\s*(?:为|是|=|:|约)?\s*(-?\d+(?:\.\d+)?)(?!\s*(?:节|kt|米|m))",
)
_ALT_M_PATTERNS = (
    r"(-?\d+(?:\.\d+)?)\s*(?:米|公尺|m)(?![a-z])",
    r"(?:高度|海拔)\s*(?:为|是|=|:|约)?\s*(-?\d+(?:\.\d+)?)\s*(?:米|公尺|m)",
)
_PITCH_PATTERNS = (
    r"(?:俯仰(?:角)?|pitch(?:\s*angle)?)\s*(?:为|是|=|:|约)?\s*(-?\d+(?:\.\d+)?)",
    r"(-?\d+(?:\.\d+)?)\s*(?:度|°|deg)\s*(?:的)?\s*俯仰",
)
_ROLL_PATTERNS = (
    r"(?:滚转(?:角)?|横滚(?:角)?|roll(?:\s*angle)?)\s*(?:为|是|=|:|约)?\s*(-?\d+(?:\.\d+)?)",
    r"(-?\d+(?:\.\d+)?)\s*(?:度|°|deg)\s*(?:的)?\s*(?:滚转|横滚)",
)
_TAS_PATTERNS = (
    r"(?:真实空速|真空速|TAS)\s*(?:为|是|=|:|约)?\s*(-?\d+(?:\.\d+)?)",
)
_CAS_PATTERNS = (
    r"(?:修正空速|校准空速|CAS)\s*(?:为|是|=|:|约)?\s*(-?\d+(?:\.\d+)?)",
)
_BARE_CAS_PATTERNS = (
    r"空速\s*(?:为|是|=|:|约)?\s*(-?\d+(?:\.\d+)?)",
)
_MACH_PATTERNS = (
    r"(?:马赫数?|Mach)\s*(?:为|是|=|:|约)?\s*(-?\d+(?:\.\d+)?)",
)
_N1_PATTERNS = (
    r"(?:N1|低压转速|风扇转速)\s*(?:为|是|=|:|约)?\s*(-?\d+(?:\.\d+)?)\s*%?",
)
_N2_PATTERNS = (
    r"(?:N2|高压转速|核心机转速)\s*(?:为|是|=|:|约)?\s*(-?\d+(?:\.\d+)?)\s*%?",
)
_SAT_PATTERNS = (
    r"(?:静温|SAT)\s*(?:为|是|=|:|约)?\s*(-?\d+(?:\.\d+)?)",
)
_TAT_PATTERNS = (
    r"(?:全温|总温|TAT)\s*(?:为|是|=|:|约)?\s*(-?\d+(?:\.\d+)?)",
)
_LEQ_PATTERNS = (
    r"(?:LAeq|等效声级|A计权声压级|声压级)\s*(?:为|是|=|:|约)?\s*(-?\d+(?:\.\d+)?)",
)
_DURATION_PATTERNS = (
    r"(?:时长|持续时间|持续|duration)\s*(?:为|是|=|:|约)?\s*(-?\d+(?:\.\d+)?)\s*(?:秒|s|sec)",
)

_STAGE_KEYWORDS: Tuple[Tuple[int, Tuple[str, ...]], ...] = (
    (0, ("地面", "滑行", "慢车", "停机", "停靠", "跑道等待")),
    (3, ("下降", "进近", "着陆", "落地", "下滑", "下高", "下沉")),
    (1, ("起飞", "爬升", "复飞", "拉起", "上升")),
    (2, ("巡航", "平飞", "稳定平飞", "航路")),
)
_HIGH_THRUST = ("大推力", "高推力", "最大推力", "全推力", "重推力", "起飞推力")
_MEDIUM_THRUST = ("中等推力", "中推力", "巡航推力")
_LOW_THRUST = ("小推力", "低推力", "慢车", "减推", "怠速")


def _normalize_text(text: str) -> str:
    """全角数字/标点 → 半角，便于统一正则。"""
    return unicodedata.normalize("NFKC", str(text)).strip()


def _search_number(text: str, patterns: Sequence[str]) -> Optional[float]:
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            try:
                value = float(match.group(1))
            except (TypeError, ValueError):
                continue
            if math.isfinite(value):
                return value
    return None


@dataclass
class ParsedScenario:
    """从需求文字中显式抽取出的字段（未抽取的字段不出现在 ``values``）。"""

    text: str
    values: Dict[str, float]
    stage_idx: Optional[int]
    stage_from_text: bool
    thrust: Optional[str]          # high / medium / low
    climb: int                     # +1 爬升 / -1 下降 / 0 平飞或未知
    duration_sec: Optional[float]
    notes: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "text": self.text,
            "explicit_values": {k: round(float(v), 4) for k, v in self.values.items()},
            "stage_idx": self.stage_idx,
            "stage_name": STAGE_NAMES[self.stage_idx] if self.stage_idx is not None else None,
            "stage_from_text": self.stage_from_text,
            "thrust": self.thrust,
            "climb": self.climb,
            "duration_sec": self.duration_sec,
            "notes": self.notes,
        }


def parse_scenario_text(text: str) -> ParsedScenario:
    """解析中文任务场景需求。

    支持的高度单位：英尺 / ft / 米（米自动换算为 ft）；
    支持俯仰、滚转、CAS、TAS、Mach、N1、N2、SAT、TAT、LAeq、持续时间。
    未写单位的高度默认按英尺处理。
    """
    normalized = _normalize_text(text)
    values: Dict[str, float] = {}
    notes: List[str] = []

    alt = _search_number(normalized, _ALT_FT_PATTERNS)
    if alt is None:
        alt_m = _search_number(normalized, _ALT_M_PATTERNS)
        if alt_m is not None:
            alt = alt_m * 3.280839895
            notes.append(f"高度由 {alt_m:g} m 换算为 {alt:g} ft")
    if alt is not None:
        values["alt"] = round(float(alt), 1)
        values["hp"] = round(float(alt), 1)

    pitch = _search_number(normalized, _PITCH_PATTERNS)
    if pitch is not None:
        values["pitch"] = float(pitch)
    roll = _search_number(normalized, _ROLL_PATTERNS)
    if roll is not None:
        values["roll"] = float(roll)

    tas = _search_number(normalized, _TAS_PATTERNS)
    if tas is not None:
        values["tas"] = float(tas)
    cas = _search_number(normalized, _CAS_PATTERNS)
    if cas is None and tas is None:
        cas = _search_number(normalized, _BARE_CAS_PATTERNS)
    if cas is not None:
        values["ias"] = float(cas)

    mach = _search_number(normalized, _MACH_PATTERNS)
    if mach is not None:
        values["mach"] = float(mach)
    n1 = _search_number(normalized, _N1_PATTERNS)
    if n1 is not None:
        values["N1"] = float(n1)
    n2 = _search_number(normalized, _N2_PATTERNS)
    if n2 is not None:
        values["N2"] = float(n2)
    sat = _search_number(normalized, _SAT_PATTERNS)
    if sat is not None:
        values["sat"] = float(sat)
    tat = _search_number(normalized, _TAT_PATTERNS)
    if tat is not None:
        values["tat"] = float(tat)
    leq = _search_number(normalized, _LEQ_PATTERNS)
    if leq is not None:
        values["leq"] = float(leq)
    duration = _search_number(normalized, _DURATION_PATTERNS)

    stage_idx: Optional[int] = None
    for candidate, keywords in _STAGE_KEYWORDS:
        if any(keyword in normalized for keyword in keywords):
            stage_idx = candidate
            break

    if any(keyword in normalized for keyword in _HIGH_THRUST):
        thrust = "high"
    elif any(keyword in normalized for keyword in _LOW_THRUST):
        thrust = "low"
    elif any(keyword in normalized for keyword in _MEDIUM_THRUST):
        thrust = "medium"
    else:
        thrust = None

    if any(keyword in normalized for keyword in ("爬升", "上升", "拉起", "增速")):
        climb = 1
    elif any(keyword in normalized for keyword in ("下降", "下滑", "下高", "下沉", "减速")):
        climb = -1
    else:
        climb = 0

    return ParsedScenario(
        text=text,
        values=values,
        stage_idx=stage_idx,
        stage_from_text=stage_idx is not None,
        thrust=thrust,
        climb=climb,
        duration_sec=duration,
        notes=notes,
    )


# --------------------------------------------------------------------------- #
#                          2. ISA 大气 / 速度换算                               #
# --------------------------------------------------------------------------- #
def isa_atmosphere(altitude_ft: float) -> Dict[str, float]:
    """ISA 标准大气：返回温度 (K)、压力 (Pa)、密度 (kg/m³)。"""
    h = max(0.0, float(altitude_ft)) * 0.3048
    if h <= 11_000.0:
        temperature = 288.15 - 0.0065 * h
        pressure = 101_325.0 * (temperature / 288.15) ** 5.255_88
    else:
        temperature = 216.65
        pressure = 22_632.1 * math.exp(-(h - 11_000.0) / 6_341.62)
    density = pressure / (287.05 * temperature)
    return {"temperature_k": temperature, "pressure_pa": pressure, "density": density}


def cas_to_tas_mach(cas_kt: float, altitude_ft: float) -> Dict[str, float]:
    """由修正空速与高度求 TAS / Mach / SAT / TAT（ISA）。"""
    atmosphere = isa_atmosphere(altitude_ft)
    p = atmosphere["pressure_pa"]
    t = atmosphere["temperature_k"]
    a0 = 340.294
    p0 = 101_325.0
    cas_ms = max(0.0, float(cas_kt)) * 0.514444
    qc = p0 * ((1.0 + 0.2 * (cas_ms / a0) ** 2) ** 3.5 - 1.0)
    ratio = max(1.0 + qc / p, 1.0)
    mach = math.sqrt(max(5.0 * (ratio ** (2.0 / 7.0) - 1.0), 0.0))
    speed_of_sound = math.sqrt(1.4 * 287.05 * t)
    tas_kt = mach * speed_of_sound / 0.514444
    sat_c = t - 273.15
    tat_c = t * (1.0 + 0.2 * mach**2) - 273.15
    return {
        "tas": tas_kt,
        "mach": mach,
        "sat": sat_c,
        "tat": tat_c,
    }


# --------------------------------------------------------------------------- #
#                          3. kNN 先验补全                                     #
# --------------------------------------------------------------------------- #
# 约束项权重：高度/空速是场景主变量，权重最高；温度/Leq 只做弱约束。
_CONSTRAINT_WEIGHTS: Dict[str, float] = {
    "alt": 1.0,
    "hp": 1.0,
    "ias": 1.0,
    "tas": 0.7,
    "mach": 0.7,
    "pitch": 0.8,
    "roll": 0.5,
    "N1": 0.6,
    "N2": 0.6,
    "sat": 0.3,
    "tat": 0.3,
    "leq": 0.3,
}


@dataclass
class ScenarioCondition:
    """补全后的 12 维条件 + 每个字段的来源。"""

    text: str
    features: Dict[str, float]
    stage_idx: int
    sources: Dict[str, str]
    parsed: ParsedScenario
    confidence: float
    neighbors: List[Dict[str, Any]] = field(default_factory=list)

    def to_vector(self, keys: Sequence[str] = FEATURE_KEYS) -> np.ndarray:
        return np.asarray([float(self.features[k]) for k in keys], dtype=np.float32)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "text": self.text,
            "stage_idx": int(self.stage_idx),
            "stage_name": STAGE_NAMES[int(self.stage_idx)],
            "stage_description": STAGE_DESCRIPTIONS[STAGE_NAMES[int(self.stage_idx)]],
            "feature_keys": list(FEATURE_KEYS),
            "features": {k: round(float(v), 4) for k, v in self.features.items()},
            "sources": dict(self.sources),
            "confidence": round(float(self.confidence), 4),
            "parsed": self.parsed.as_dict(),
            "neighbors": self.neighbors,
        }


class ScenarioResolver:
    """把文字解析结果补全为可直接喂给 ONNX 的 12 维参数 + 阶段索引。"""

    def __init__(self, database: str | Path, *, k: int = 32):
        db = load_database(database)
        records = [
            r
            for r in db["records"]
            if all(math.isfinite(float(r[key])) for key in FEATURE_KEYS)
        ]
        if not records:
            raise RuntimeError(f"{database} 中没有可用的飞行参数记录")
        self.database = Path(database)
        self.records = records
        self.keys = list(db.get("feature_keys", FEATURE_KEYS))
        if self.keys != list(FEATURE_KEYS):
            raise ValueError(f"数据库 feature_keys 与代码不一致: {self.keys}")
        self.k = int(k)
        self.matrix = np.asarray(
            [[float(r[key]) for key in FEATURE_KEYS] for r in records], dtype=np.float64
        )
        self.stages = np.asarray([int(r["stage_idx"]) for r in records], dtype=np.int64)
        self.stage_index = {
            s: np.flatnonzero(self.stages == s) for s in range(NUM_STAGES)
        }
        self.columns = {key: i for i, key in enumerate(FEATURE_KEYS)}
        std = self.matrix.std(axis=0)
        mean = np.abs(self.matrix.mean(axis=0))
        self.scales = np.maximum(std, np.maximum(mean * 1e-3, 1e-6))

    # ------------------------------------------------------------------ utils
    def _default_stage(self, parsed: ParsedScenario) -> int:
        alt = parsed.values.get("alt")
        cas = parsed.values.get("ias")
        if alt is not None and alt < 1000.0 and (cas is None or cas < 150.0):
            return 0
        if parsed.climb > 0:
            return 1
        if parsed.climb < 0:
            return 3
        if parsed.thrust == "high" and (alt is None or alt < 20_000.0):
            return 1
        return 2

    def _thrust_filter(self, indices: np.ndarray, parsed: ParsedScenario) -> np.ndarray:
        """大推力 → 取候选同一阶段内 N1 较高的半数；小推力 → 较低半数。"""
        if "N1" in parsed.values or parsed.thrust not in ("high", "low"):
            return indices
        if len(indices) < 10:
            return indices
        n1 = self.matrix[indices, self.columns["N1"]]
        if parsed.thrust == "high":
            threshold = float(np.percentile(n1, 55.0))
            return indices[n1 >= threshold]
        threshold = float(np.percentile(n1, 45.0))
        return indices[n1 <= threshold]

    def _weighted_value(
        self, key: str, indices: np.ndarray, weights: np.ndarray
    ) -> float:
        values = self.matrix[indices, self.columns[key]]
        if key == "leq":  # 声压级按能量平均，不能直接算术平均
            energy = np.sum(weights * (10.0 ** (values / 10.0)))
            return float(10.0 * math.log10(max(energy, 1e-30)))
        return float(np.sum(weights * values))

    # ------------------------------------------------------------------ main
    def resolve(self, text: str) -> ScenarioCondition:
        parsed = parse_scenario_text(text)
        stage_from_text = parsed.stage_from_text
        stage = parsed.stage_idx if parsed.stage_idx is not None else self._default_stage(parsed)

        candidates = self.stage_index.get(stage, np.arange(len(self.records)))
        if len(candidates) == 0:
            candidates = np.arange(len(self.records))
        candidates = self._thrust_filter(candidates, parsed)

        explicit = dict(parsed.values)
        # alt 与 hp 同义：只保留 alt 作为距离约束，避免重复计权。
        distance_keys = [k for k in explicit if not (k == "hp" and "alt" in explicit)]
        distance = np.zeros(len(candidates), dtype=np.float64)
        for key in distance_keys:
            column = self.columns.get(key)
            if column is None:
                continue
            scale = self.scales[column]
            delta = (self.matrix[candidates, column] - float(explicit[key])) / scale
            distance += _CONSTRAINT_WEIGHTS.get(key, 0.5) * delta**2

        if distance_keys:
            order = np.argsort(distance, kind="stable")
            take = order[: min(self.k, len(order))]
            index = candidates[take]
            dist = distance[take]
            weights = np.exp(-0.5 * dist)
            weights = weights / (weights.sum() + 1e-12)
            confidence = float(math.exp(-0.5 * math.sqrt(max(float(dist[0]), 0.0))))
        else:
            index = candidates
            dist = np.zeros(len(candidates))
            weights = np.full(len(candidates), 1.0 / len(candidates))
            confidence = 0.5

        features: Dict[str, float] = {}
        sources: Dict[str, str] = {}
        for key in FEATURE_KEYS:
            if key in explicit:
                features[key] = float(explicit[key])
                sources[key] = "text"
            elif key in ("alt", "hp") and "alt" in explicit:
                features[key] = float(explicit["alt"])
                sources[key] = "text"
            elif key == "roll":
                # 需求未提滚转角时按机翼水平处理，避免把数据库中大幅度
                # 转弯姿态当作默认值。
                features[key] = 0.0
                sources[key] = "default_level_flight"
            elif key in self.columns:
                features[key] = self._weighted_value(key, index, weights)
                sources[key] = "knn_prior"

        # 高度 + 空速已知时，用 ISA 统一给出一致的 TAS / Mach / SAT / TAT。
        if "alt" in features and "ias" in features:
            isa = cas_to_tas_mach(features["ias"], features["alt"])
            for key, value in isa.items():
                if key not in explicit:
                    features[key] = float(value)
                    sources[key] = "isa_model"

        digits = {
            "leq": 2, "N1": 3, "N2": 3, "pitch": 3, "roll": 3,
            "ias": 2, "tas": 2, "mach": 3, "sat": 2, "tat": 2,
            "hp": 1, "alt": 1,
        }
        for key in FEATURE_KEYS:
            value = float(features[key])
            if not math.isfinite(value):
                raise ValueError(f"场景参数 {key} 无法补全为有限值")
            features[key] = round(value, digits.get(key, 3))

        neighbors: List[Dict[str, Any]] = []
        for position in np.argsort(dist, kind="stable")[:5]:
            rec = self.records[int(index[position])]
            neighbors.append(
                {
                    "recording": rec.get("recording"),
                    "segment": rec.get("segment"),
                    "stage_idx": int(rec["stage_idx"]),
                    "distance": round(float(dist[position]), 4),
                    "alt": float(rec["alt"]),
                    "ias": float(rec["ias"]),
                    "N1": float(rec["N1"]),
                    "leq": float(rec["leq"]),
                }
            )

        return ScenarioCondition(
            text=text,
            features=features,
            stage_idx=int(stage),
            sources=sources,
            parsed=parsed,
            confidence=confidence,
            neighbors=neighbors,
        )


# --------------------------------------------------------------------------- #
#                       4. 生成 + 频谱 + 文件输出                                #
# --------------------------------------------------------------------------- #
@dataclass
class ScenarioOutput:
    condition: ScenarioCondition
    result: SynthesisResult
    spectra: SpectrumData
    sample_rate: int

    def summary(self) -> Dict[str, Any]:
        return {
            **self.condition.as_dict(),
            "audio": {
                "sample_rate": self.sample_rate,
                "channels": int(self.result.audio.shape[0]),
                "duration_sec": round(self.result.audio.shape[1] / self.sample_rate, 3),
                "bits_per_sample": 24,
            },
            "leq": {
                "components": {
                    name: round(float(value), 2)
                    for name, value in zip(("aero", "engine", "hvac"), self.result.leq)
                },
                "total": round(float(self.result.total_leq), 2),
            },
            "spectrum": {
                "freq_bins": int(self.spectra.frequencies.size),
                "time_frames": int(self.spectra.times.size),
                "third_octave_centers_hz": [
                    float(v) for v in self.spectra.third_octave_centers
                ],
            },
        }

    def write(self, out_dir: str | Path, stem: str = "scenario") -> Dict[str, str]:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        wav_path = out_dir / f"{stem}.wav"
        spectrogram_path = out_dir / f"{stem}_spectrogram.png"
        third_octave_path = out_dir / f"{stem}_third_octave.png"
        npz_path = out_dir / f"{stem}_spectrum.npz"
        json_path = out_dir / f"{stem}.json"

        write_wav(wav_path, self.result.audio, self.sample_rate)
        spectrogram_path.write_bytes(render_spectrogram_png(self.spectra, self.sample_rate))
        third_octave_path.write_bytes(
            render_third_octave_png(self.spectra, self.sample_rate)
        )
        np.savez_compressed(
            npz_path,
            frequencies=self.spectra.frequencies,
            times=self.spectra.times,
            spectrogram_db=self.spectra.spectrogram_db,
            third_octave_centers=self.spectra.third_octave_centers,
            third_octave_db=self.spectra.third_octave_db,
        )
        paths = {
            "audio": str(wav_path),
            "spectrogram": str(spectrogram_path),
            "third_octave": str(third_octave_path),
            "spectrum_npz": str(npz_path),
            "metadata": str(json_path),
        }
        payload = self.summary()
        payload["files"] = paths
        with json_path.open("w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        return paths


class ScenarioGenerator:
    """文本场景 → 音频 + 频谱的部署端入口。"""

    def __init__(
        self,
        database: str | Path,
        engine,
        *,
        resolver: Optional[ScenarioResolver] = None,
        k: int = 32,
        leq_range: Sequence[float] = (40.0, 120.0),
    ):
        self.database = Path(database)
        self.engine = engine
        self.resolver = resolver or ScenarioResolver(self.database, k=k)
        self.leq_range = tuple(float(v) for v in leq_range)
        self.sample_rate = int(engine.metadata.get("sample_rate", 65_536))

    def generate(
        self,
        text: str,
        *,
        duration_sec: float | None = None,
        seed: int | None = None,
        n_fft: int = 2048,
        hop_length: int = 512,
    ) -> ScenarioOutput:
        condition = self.resolver.resolve(text)
        if duration_sec is None and condition.parsed.duration_sec:
            duration_sec = condition.parsed.duration_sec
        result = self.engine.render(
            condition.to_vector(),
            condition.stage_idx,
            duration_sec=duration_sec,
            random_seed=seed,
            leq_range=self.leq_range,
        )
        spectra = compute_spectra(
            result.audio, self.sample_rate, n_fft=n_fft, hop_length=hop_length
        )
        return ScenarioOutput(
            condition=condition,
            result=result,
            spectra=spectra,
            sample_rate=self.sample_rate,
        )


# --------------------------------------------------------------------------- #
#                                  CLI                                         #
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="中文任务场景 → 噪声音频 + 频谱")
    p.add_argument("--text", required=True, help="任务场景需求文字")
    p.add_argument("--config", default="configs/default.yaml")
    p.add_argument("--database", default=None,
                   help="场景先验数据库（默认取配置 data.database）")
    p.add_argument("--out-dir", default=None,
                   help="输出目录（默认取配置 scenario.output_dir）")
    p.add_argument("--stem", default="scenario", help="输出文件名前缀")
    p.add_argument("--duration-sec", type=float, default=None)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--no-onnx", action="store_true", help="强制 PyTorch 引擎")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    cfg = Config.from_file(args.config)
    database = Path(args.database) if args.database else resolve(
        cfg.get("data.database", "data/noise_database.json")
    )
    out_dir = Path(args.out_dir) if args.out_dir else resolve(
        cfg.get("scenario.output_dir", "runs/scenario")
    )
    engine = load_deployment_engine(
        cfg,
        prefer_onnx=not args.no_onnx,
        prefer_quantized=bool(cfg.get("service.prefer_quantized", True)),
    )
    generator = ScenarioGenerator(
        database,
        engine,
        k=int(cfg.get("scenario.knn_k", 32)),
        leq_range=tuple(cfg.get("infer.leq_range", [40.0, 120.0])),
    )
    output = generator.generate(
        args.text,
        duration_sec=args.duration_sec or float(cfg.get("scenario.duration_sec", 5.0)),
        seed=args.seed,
        n_fft=int(cfg.get("scenario.spectrum.n_fft", 2048)),
        hop_length=int(cfg.get("scenario.spectrum.hop_length", 512)),
    )
    paths = output.write(out_dir, args.stem)
    print(json.dumps({**output.summary(), "files": paths}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
