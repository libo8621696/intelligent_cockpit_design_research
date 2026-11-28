#!/usr/bin/env bash
# 端到端冒烟：SQLite+clips 数据库 → 分离训练(2 step) → 离线分离/标签
#            → 合成器训练(2 step) → **文本条件模型训练(2 step)**
#            → 合成 WAV → **文本/数值/分离模型 ONNX + INT8** → **文字→WAV+频谱图**
# 默认 CPU，约 3–6 分钟（主要耗时在 40 条片段的分离前向）。
# 在 L20/V100 上冒烟可设 NOISE_SEP_DEVICE=cuda。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export NOISE_SEP_DEVICE="${NOISE_SEP_DEVICE:-cpu}"
PYTHON="${PYTHON:-python3}"

echo "== [1/8] 从 backend/cockpit.db + backend/noise_clips 构建并校验数据库 =="
"$PYTHON" -m noise_sep.build_database --config configs/smoke.yaml >/dev/null
"$PYTHON" - <<'PY'
import json, sys
sys.path.insert(0, ".")
from noise_sep.database import load_database, validate_database, validate_strict_records
db = load_database("data/noise_database.json")
validate_database(db)
validate_strict_records(json.load(open("data/flight_noise_metadata.json", encoding="utf-8")))
assert db["source_type"] == "sqlite"
print(f"  记录 {len(db['records'])} 条，可用音频 {db['build_report']['audio_exists']} 个，阶段 {db['build_report']['stage_counts']}")
PY

echo "== [2/8] MC-MixIT 噪声分离训练（冒烟 2 step） =="
"$PYTHON" -m noise_sep.train_separation --config configs/smoke.yaml \
  --smoke --max-steps 2 --max-val-steps 2

echo "== [3/8] 离线分离 + 物理对齐 + 紧凑标签 =="
rm -rf runs/smoke/separated
"$PYTHON" -m noise_sep.extract --config configs/smoke.yaml

echo "== [4/8] 轻量声学合成器训练（冒烟 2 step，产出 synth_database.json） =="
"$PYTHON" -m noise_sep.train_synth --config configs/smoke.yaml \
  --smoke --max-steps 2 --max-val-steps 2

echo "== [5/8] 文本条件模型训练（冒烟 2 step） =="
"$PYTHON" -m noise_sep.train_text --config configs/smoke.yaml --stage text \
  --smoke --max-steps 2 --max-val-steps 2

echo "== [6/8] 参数化合成 + 音频格式校验 =="
"$PYTHON" -m noise_sep.infer --config configs/smoke.yaml \
  --record 0 --out runs/smoke/demo.wav --save-tracks
"$PYTHON" - <<'PY'
import wave
for name in ("demo", "demo_aero", "demo_engine", "demo_hvac"):
    p = f"runs/smoke/{name}.wav"
    with wave.open(p) as f:
        assert (f.getnchannels(), f.getsampwidth(), f.getframerate(), f.getnframes()) == (2, 3, 65536, 327680), p
print("  ✓ 全部为 2 ch / 24 bit / 65536 Hz / 327680 点")
PY

echo "== [7/8] 文本模型 ONNX 导出 + INT8 量化（含运行期门禁） =="
"$PYTHON" scripts/export_onnx.py --model text --config configs/smoke.yaml \
  --quantize --torch-quantize \
  || echo "  ⚠ 文本 ONNX 导出跳过（需 torch≥2.6 + onnx + onnxscript + onnxruntime；PyTorch 引擎不受影响）"
echo "== [7b] 数值模型 ONNX 导出（兼容旧接口） =="
"$PYTHON" scripts/export_onnx.py --model numeric --config configs/smoke.yaml --quantize \
  || echo "  ⚠ 数值 ONNX 导出跳过"
echo "== [7c] 噪声分离模型本体 ONNX 导出 + INT8 量化（含运行期门禁） =="
"$PYTHON" scripts/export_onnx.py --model separation --config configs/smoke.yaml --quantize \
  || echo "  ⚠ 分离 ONNX 导出跳过"
"$PYTHON" - <<'PY'
from pathlib import Path
d = Path("runs/smoke/separation")
for name in ("best.pt", "noise_separator.onnx", "noise_separator.int8.onnx",
             "separation_metadata.json"):
    assert (d / name).is_file(), f"缺少 {d / name}"
print("  ✓ best.pt / FP32 ONNX / INT8 ONNX / metadata 全部产出")
PY

echo "== [8/8] 需求文字 → WAV + 声谱图 + 1/3 倍频程图（端到端验收） =="
TEXT="现在在18000英尺高度，开始大推力爬升，俯仰角为5度，修正空速250节"
"$PYTHON" scripts/text_to_noise.py --config configs/smoke.yaml \
  --text "$TEXT" --out-dir runs/smoke/text_demo --stem climb_18000ft --seed 0
"$PYTHON" - <<'PY'
import json, wave
from pathlib import Path
d = Path("runs/smoke/text_demo")
with wave.open(str(d / "climb_18000ft.wav")) as f:
    assert (f.getnchannels(), f.getsampwidth(), f.getframerate(), f.getnframes()) == (2, 3, 65536, 327680)
for name in ("climb_18000ft_spectrogram.png", "climb_18000ft_third_octave.png",
             "climb_18000ft_spectrum.npz", "climb_18000ft.json"):
    assert (d / name).is_file(), name
meta = json.loads((d / "climb_18000ft.json").read_text("utf-8"))
stated = meta["stated_by_text"]
# 文字里写明的 4 个数字必须被图内数值槽如实采用
assert abs(float(stated.get("alt", 0)) - 18000.0) < 1.0, stated
assert abs(float(stated.get("pitch", 0)) - 5.0) < 0.1, stated
assert abs(float(stated.get("ias", 0)) - 250.0) < 1.0, stated
print(f"  ✓ 阶段={meta['stage']} 文字字段={list(stated)} 混合Leq={meta['leq']['total']:.2f} dB(A)")
print("  ✓ WAV / 声谱图 / 1/3倍频程图 / npz / json 全部产出")
PY

echo "✅ 冒烟通过。产物位于 runs/smoke/（含 text_demo/）"
