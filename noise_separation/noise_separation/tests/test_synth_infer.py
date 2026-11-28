import json
import math
from pathlib import Path

import numpy as np
import pytest
import torch

from noise_sep.audio import wav_bytes
from noise_sep.database import FEATURE_KEYS
from noise_sep.infer import (
    OnnxSynthesisEngine,
    SynthesisEngine,
    export_onnx,
    istft_numpy,
    leq_a_batch,
    quantize_onnx,
    stft_numpy,
)
from noise_sep.networks import LightweightNoiseSynthesizer
from noise_sep.physics import leq_a
from noise_sep.synth import SynthesizerDataset, build_synth_database, spectral_labels

STAGES = ["ground", "takeoff_climb", "cruise", "descent_approach"]


def _make_checkpoint(tmp_path: Path, n_fft=512, hop=128, time_frames=41) -> Path:
    torch.manual_seed(0)
    model = LightweightNoiseSynthesizer(
        param_dim=12, num_stages=4, n_fft=n_fft, time_frames=time_frames,
        hidden=(16,), rank=4, time_rank=2,
    )
    meta = {
        "feature_keys": FEATURE_KEYS,
        "stage_names": STAGES,
        "num_stages": 4,
        "sample_rate": 65536,
        "n_fft": n_fft,
        "hop_length": hop,
        "time_frames": time_frames,
        "hidden": [16],
        "rank": 4,
        "time_rank": 2,
        "calibration_offset_db": 112.82,
        "normalizer": {
            "mean": [75.0] + [50.0] * 11,
            "std": [10.0] + [20.0] * 11,
        },
    }
    ckpt = {"model": model.state_dict(), "config": {}, "metadata": meta}
    path = tmp_path / "best.pt"
    torch.save(ckpt, path)
    return path


def test_stft_istft_roundtrip():
    rng = np.random.default_rng(0)
    x = rng.standard_normal((2, 8192)).astype(np.float32)
    y = istft_numpy(stft_numpy(x, 512, 128), 512, 128, 8192)
    assert np.abs(x - y).max() < 1e-5
    assert np.corrcoef(x[0], y[0])[0, 1] > 0.999


def test_leq_a_batch_matches_reference():
    rng = np.random.default_rng(0)
    x = (rng.standard_normal((4, 2, 8192)) * 0.1).astype(np.float32)
    fast = leq_a_batch(x, 65536)  # [4,2]，逐通道
    for idx in range(4):
        for ch in range(2):
            ref = leq_a(x[idx, ch], 65536)
            assert abs(float(fast[idx, ch]) - float(ref)) < 1e-6
        # 双通道能量平均口径
        aggregate = 10 * np.log10(np.mean(10 ** (fast[idx] / 10)))
        assert abs(float(aggregate) - float(leq_a(x[idx], 65536))) < 1e-6


def test_spectral_labels_shapes():
    rng = np.random.default_rng(0)
    tracks = rng.standard_normal((3, 2, 8192)).astype(np.float32)
    labels = spectral_labels(tracks, n_fft=512, hop_length=128, time_frames=65)
    assert labels["template"].shape == (3, 2, 257)
    assert labels["modulation"].shape == (3, 2, 65)
    assert np.allclose(labels["template"].sum(-1), 1.0, atol=1e-4)
    assert np.allclose(labels["modulation"].mean(-1), 1.0, atol=1e-3)


def test_synth_database_and_dataset(tmp_path, usable_records):
    labels_dir = tmp_path / "labels"
    labels_dir.mkdir()
    records = []
    rng = np.random.default_rng(0)
    for i, rec in enumerate(usable_records[:8]):
        label = {
            "template": rng.random((3, 2, 257), dtype=np.float32),
            "modulation": rng.random((3, 2, 65), dtype=np.float32) + 0.5,
            "leq": np.array([70.0, 74.0, 68.0], dtype=np.float32),
        }
        label["template"] /= label["template"].sum(-1, keepdims=True)
        label["modulation"] /= label["modulation"].mean(-1, keepdims=True)
        np.savez_compressed(labels_dir / f"r{i}.npz", **label)
        records.append(
            {
                "file_path": rec["file_path"],
                "recording": rec["recording"],
                "segment": i + 1,
                "stage_idx": int(rec["stage_idx"]),
                "leq": float(rec["leq"]),
                "leq_aerodynamic": 70.0,
                "leq_engine": 74.0,
                "leq_hvac": 68.0,
                "label_path": f"labels/r{i}.npz",
                **{k: float(rec[k]) for k in FEATURE_KEYS},
            }
        )
    payload = {
        "schema": "noise-synth-database/1.0",
        "source_database": "separated_database.json",
        "sample_rate": 65536,
        "n_fft": 512,
        "hop_length": 128,
        "time_frames": 65,
        "feature_keys": FEATURE_KEYS,
        "stage_names": STAGES,
        "num_stages": 4,
        "num_records": len(records),
        "skipped_without_label": 0,
        "records": records,
    }
    synth_json = tmp_path / "synth_database.json"
    synth_json.write_text(json.dumps(payload), encoding="utf-8")

    from noise_sep.dataset import ParameterNormalizer

    norm = ParameterNormalizer.fit(records)
    ds = SynthesizerDataset(
        synth_json, normalizer=norm, n_fft=512, time_frames=65
    )
    item = ds[0]
    assert item["params"].shape == (12,)
    assert item["stage"].shape == (4,)
    assert item["template"].shape == (3, 2, 257)
    assert item["modulation"].shape == (3, 2, 65)
    assert item["leq"].shape == (3,)

    sep_payload = {
        "sample_rate": 65536,
        "n_fft": 512,
        "hop_length": 128,
        "time_frames": 65,
        "records": records,
    }
    sep_path = tmp_path / "separated_database.json"
    sep_path.write_text(json.dumps(sep_payload), encoding="utf-8")
    rebuilt = build_synth_database(sep_path, tmp_path / "rebuilt.json")
    assert rebuilt["num_records"] == len(records)
    assert rebuilt["skipped_without_label"] == 0
    assert (tmp_path / "rebuilt.json").exists()


def test_render_and_wav_bytes(tmp_path):
    ckpt = _make_checkpoint(tmp_path, n_fft=512, hop=128, time_frames=41)
    engine = SynthesisEngine(ckpt, device="cpu")
    params = np.zeros(12, dtype=np.float32)
    params[:] = [75, 80, 80, 0, 0, 250, 280, 0.4, -10, 0, 5000, 5000]
    result = engine.render(params, 2, duration_sec=8192 / 65536, random_seed=0)
    assert result.audio.shape == (2, 8192)
    assert result.tracks.shape == (3, 2, 8192)
    assert np.isfinite(result.audio).all()
    assert np.abs(result.audio).max() <= 1.0
    assert result.audio.dtype == np.float32
    # 分量 Leq 应被标定到预测值（±0.1 dB）
    measured = leq_a_batch(result.tracks.reshape(6, -1), 65536)
    assert np.allclose(measured, np.repeat(result.leq, 2), atol=0.1)
    # 三路独立相位 → 总能量 = 分量能量和
    energy_total = 10 * math.log10(np.sum(10 ** (result.leq / 10)))
    assert abs(result.total_leq - energy_total) < 0.5

    blob = wav_bytes(result.audio, 65536)
    assert blob[:4] == b"RIFF" and blob[8:12] == b"WAVE"
    assert len(blob) > 8192 * 2 * 3


def test_onnx_export(tmp_path):
    pytest.importorskip("onnx")
    ckpt = _make_checkpoint(tmp_path)
    out = export_onnx(ckpt, tmp_path / "synth.onnx")
    assert out.exists() and out.stat().st_size > 0


def test_onnx_dynamic_quantization(tmp_path):
    """INT8 动态量化模型应与 FP32 同接口、可被部署引擎加载。"""
    pytest.importorskip("onnx")
    pytest.importorskip("onnxruntime")
    ckpt = _make_checkpoint(tmp_path)
    fp32 = export_onnx(ckpt, tmp_path / "synth.onnx")
    int8 = quantize_onnx(fp32, tmp_path / "synth.int8.onnx")
    assert int8.exists() and int8.stat().st_size > 0
    engine = OnnxSynthesisEngine(int8, metadata=tmp_path / "synth_metadata.json")
    pred = engine.predict(np.zeros(12, dtype=np.float32), 2)
    assert pred["template"].shape == (3, 2, 257)
    assert pred["modulation"].shape == (3, 2, 41)
    assert pred["leq"].shape == (3,)
    assert np.isfinite(pred["leq"]).all()
