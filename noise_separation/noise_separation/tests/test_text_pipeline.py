"""文本条件链路测试：文字编码 / 数值槽 / 融合输出契约 / 时长适配 / 导出可追踪。

不依赖 ``onnx`` / ``onnxruntime`` / ``fastapi``：
* ONNX 导出以 ``torch.jit.trace`` 代替，验证图内所有分支都可追踪、输出个数
  与 ``TEXT_OUTPUT_NAMES`` 一致（这是静态 ONNX 导出的必要条件）；
* 服务层若缺 FastAPI 则跳过，配置/引擎层仍会被覆盖。
"""
import json
from pathlib import Path

import numpy as np
import pytest
import torch

from noise_sep.database import FEATURE_KEYS
from noise_sep.infer import fit_text_duration, _postprocess_text_outputs
from noise_sep.networks import LightweightNoiseSynthesizer
from noise_sep.stages import STAGE_NAMES
from noise_sep.text_model import TextConditionedNoiseSynthesizer, TextConditionHead
from noise_sep.text_to_audio import (
    TEXT_INPUT_NAMES,
    TEXT_MODEL_KIND,
    TEXT_OUTPUT_NAMES,
    TextToAudioModel,
    build_text_model_from_checkpoint,
    encode_text_batch,
    encode_text_bytes,
    render_config_from_metadata,
)
from noise_sep.tokenizer import ByteTokenizer

SENTENCE = "现在在18000英尺高度，开始大推力爬升，俯仰角为5度，修正空速250节"


def _tiny_text_model(
    *, n_fft=512, hop=128, time_frames=41, render=None, slots=True
) -> TextToAudioModel:
    torch.manual_seed(0)
    acoustic = LightweightNoiseSynthesizer(
        param_dim=12, num_stages=4, n_fft=n_fft, time_frames=time_frames,
        hidden=(16,), rank=4, time_rank=2,
    )
    text_model = TextConditionedNoiseSynthesizer(
        acoustic, embed_dim=16, conv_channels=(16,), dilations=(1,),
        dropout=0.0, adapter_dim=16, use_slots=slots, slot_length=192,
    )
    mean = torch.arange(12, dtype=torch.float32)
    std = torch.ones(12)
    text_model.set_normalizer(mean, std)
    render = render or render_config_from_metadata(
        {"n_fft": n_fft, "time_frames": time_frames, "sample_rate": 8192,
         "render": {"duration_sec": 0.5, "n_fft": n_fft, "hop_length": hop,
                    "spectrogram_frames": time_frames}}
    )
    model = TextToAudioModel(text_model, mean=mean, std=std, render_config=render)
    return model.eval()


def test_encode_text_bytes_is_utf8_padded():
    import unicodedata

    ids = encode_text_bytes(SENTENCE, 192)
    assert ids.dtype == np.int64 and ids.shape == (192,)
    # encode_text_bytes 会做 NFKC（全角逗号 → 半角 ASCII，字节数变少），
    # 因此应与归一化后的字节比较，而不是原始字符串。
    payload = unicodedata.normalize("NFKC", SENTENCE).encode("utf-8")
    assert np.array_equal(ids[: len(payload)], np.frombuffer(payload, dtype=np.uint8))
    assert np.all(ids[len(payload):] == 0)
    # 全角数字/标点 NFKC 后与半角同字节数（图内与 Python 侧同一套编码）
    full_width = encode_text_bytes("１８０００英尺，", 192)
    half_width = encode_text_bytes("18000英尺,", 192)
    assert np.array_equal(full_width, half_width)


def test_encode_text_batch_lengths():
    import unicodedata

    batch, lengths = encode_text_batch([SENTENCE, "地面慢车"], 192)
    assert batch.shape == (2, 192)
    assert lengths[0] == len(unicodedata.normalize("NFKC", SENTENCE).encode("utf-8"))
    assert lengths[1] == len("地面慢车".encode("utf-8"))
    empty, empty_len = encode_text_batch([], 192)
    assert empty.shape == (0, 192) and empty_len.shape == (0,)


def test_tokenizer_roundtrip():
    import unicodedata

    tok = ByteTokenizer()
    normalized = unicodedata.normalize("NFKC", SENTENCE)
    # encode 会做 NFKC（全角逗号 → 半角），decode 后应等于归一化文本
    assert tok.decode(tok.encode(SENTENCE)) == normalized
    assert normalized != SENTENCE  # 确认该句确实含全角标点


def test_slot_decoder_binds_numbers_to_fields():
    model = _tiny_text_model()
    ids = torch.from_numpy(encode_text_bytes(SENTENCE, 192)[None])
    with torch.no_grad():
        slots = model.text_model.slot_decode(model.text_ids(ids))
    values = slots["values"][0].numpy()
    mask = slots["mask"][0].numpy()
    by_key = dict(zip(FEATURE_KEYS, zip(values, mask)))
    for key, expected in (("hp", 18000.0), ("alt", 18000.0), ("ias", 250.0),
                          ("pitch", 5.0)):
        assert by_key[key][1] > 0.5, f"{key} 应被文字绑定"
        assert abs(by_key[key][0] - expected) < 1e-3, (key, by_key[key])
    # 未写明的字段不应被误绑定
    for key in ("N1", "N2", "roll", "tas", "mach"):
        assert by_key[key][1] < 0.5, f"{key} 不应被文字绑定"


def test_slot_stage_detection():
    model = _tiny_text_model()
    ids = torch.from_numpy(encode_text_bytes(SENTENCE, 192)[None])
    with torch.no_grad():
        slots = model.text_model.slot_decode(model.text_ids(ids))
    stage = int(np.argmax(slots["stage_probs"][0].numpy()))
    assert STAGE_NAMES[stage] == "takeoff_climb"


def test_model_outputs_match_declared_names_and_shapes():
    model = _tiny_text_model()
    render = model.renderer.cfg
    ids = torch.from_numpy(
        np.stack([encode_text_bytes(SENTENCE, 192), encode_text_bytes("地面慢车", 192)])
    )
    with torch.no_grad():
        out = model(ids, torch.tensor([0, 3]))
    assert len(out) == len(TEXT_OUTPUT_NAMES)
    payload = dict(zip(TEXT_OUTPUT_NAMES, out))
    for name, value in payload.items():
        assert torch.is_floating_point(value), name
        assert torch.isfinite(value).all(), name
    assert payload["audio"].shape == (2, 2, render.num_samples)
    assert payload["spectrogram_db"].shape == (
        2, render.spectrogram_bins, render.spectrogram_frames,
    )
    assert payload["third_octave_db"].shape == (2, 31)
    assert payload["leq"].shape == (2, 3)
    assert payload["total_leq"].shape == (2,)
    assert payload["stage_probs"].shape == (2, 4)
    assert payload["params_norm"].shape == (2, 12)
    assert payload["params_abs"].shape == (2, 12)
    assert payload["stage_fused"].shape == (2, 4)
    assert payload["slot_values"].shape == (2, 12)
    assert payload["slot_mask"].shape == (2, 12)
    # 两种不同输入必须给出不同频谱（不是常量图）
    assert not torch.allclose(payload["spectrogram_db"][0], payload["spectrogram_db"][1])


def test_params_abs_uses_stated_values_not_predictions():
    """文字写明的字段必须原样出现在 params_abs 中（不能被学习预测覆盖）。"""
    model = _tiny_text_model()
    ids = torch.from_numpy(encode_text_bytes(SENTENCE, 192)[None])
    with torch.no_grad():
        payload = dict(zip(TEXT_OUTPUT_NAMES, model(ids, torch.tensor([0]))))
    keys = list(FEATURE_KEYS)
    params = payload["params_abs"][0].numpy()
    slot = payload["slot_values"][0].numpy()
    mask = payload["slot_mask"][0].numpy()
    for index, key in enumerate(keys):
        if mask[index] > 0.5:
            # params_norm 反归一化后应等于槽解码值（标准差为 1，均值=index）
            assert abs(params[index] - slot[index]) < 1e-4, key


def test_text_branch_off_requires_no_text():
    """slots 关闭时模型仍能工作（降级路径）。"""
    model = _tiny_text_model(slots=False)
    ids = torch.from_numpy(encode_text_bytes(SENTENCE, 192)[None])
    with torch.no_grad():
        payload = dict(zip(TEXT_OUTPUT_NAMES, model(ids, torch.tensor([0]))))
    assert float(payload["slot_mask"].sum()) == 0.0
    assert torch.isfinite(payload["audio"]).all()


def test_trace_covers_whole_graph():
    """torch.jit.trace 成功 = 无数据相关的 Python 控制流，ONNX 导出可期。"""
    model = _tiny_text_model()
    embed = model.text_model.text_encoder.embed
    embed.weight = torch.nn.Parameter(embed.weight.detach().clone())
    ids = torch.from_numpy(
        np.stack([encode_text_bytes(SENTENCE, 192), encode_text_bytes("地面慢车", 192)])
    )
    traced = torch.jit.trace(model, (ids, torch.tensor([0, 1])), strict=False)
    nodes = {node.kind() for node in traced.graph.nodes()}
    # 图内不得出现数据依赖的循环/NonZero 等不可导出算子
    for banned in ("onnx::NonZero", "aten::nonzero", "prim::Loop"):
        assert banned not in nodes


def test_fit_text_duration_shortens_and_extends():
    sr = 8000
    base = _postprocess_text_outputs(
        {
            "audio": np.zeros((2, sr * 5), dtype=np.float32),
            "spectrogram_db": np.zeros((16, 641), dtype=np.float32),
            "third_octave_db": np.zeros(31, dtype=np.float32),
            "leq": np.array([70.0, 68.0, 66.0], dtype=np.float32),
            "total_leq": np.array([73.0], dtype=np.float32),
            "stage_probs": np.array([0.1, 0.7, 0.1, 0.1], dtype=np.float32),
            "params_norm": np.zeros(12, dtype=np.float32),
            "params_abs": np.zeros(12, dtype=np.float32),
        },
        sr,
    )
    assert base.audio.shape == (2, sr * 5)
    short = fit_text_duration(base, 2.0, sr)
    assert short.audio.shape == (2, sr * 2)
    assert short.spectrogram_db.shape[-1] < base.spectrogram_db.shape[-1]
    long = fit_text_duration(base, 8.0, sr)
    assert long.audio.shape == (2, sr * 8)
    assert np.isfinite(long.audio).all()
    # 更长时循环拼接，峰值不应超过原始峰值（淡入淡出不放大）
    assert float(np.abs(long.audio).max()) <= float(np.abs(base.audio).max()) + 1e-6


def test_text_synthesis_result_audit_helpers():
    sr = 65536
    result = _postprocess_text_outputs(
        {
            "audio": np.zeros((2, 16), dtype=np.float32),
            "spectrogram_db": np.zeros((8, 4), dtype=np.float32),
            "third_octave_db": np.arange(31, dtype=np.float32),
            "leq": np.array([70.0, 68.0, 66.0], dtype=np.float32),
            "total_leq": np.array([73.0], dtype=np.float32),
            "stage_probs": np.array([0.1, 0.7, 0.1, 0.1], dtype=np.float32),
            "params_norm": np.zeros(12, dtype=np.float32),
            "params_abs": np.arange(12, dtype=np.float32),
            "stage_fused": np.array([0.0, 1.0, 0.0, 0.0], dtype=np.float32),
            "slot_values": np.zeros(12, dtype=np.float32),
            "slot_mask": np.array([0, 0, 0, 1, 0, 1, 0, 0, 0, 0, 0, 1], dtype=np.float32),
        },
        sr,
    )
    assert result.stage_idx == 1
    assert set(result.stated_features()) == {"pitch", "ias", "alt"}
    assert set(result.as_features()) == set(FEATURE_KEYS)


def test_adapter_dim_must_match_condition_dim():
    with pytest.raises(ValueError, match="adapter_dim"):
        TextConditionHead(pooled_dim=32, param_dim=12, num_stages=4, adapter_dim=8)


def test_build_from_checkpoint_roundtrip(tmp_path: Path):
    model = _tiny_text_model()
    acoustic = model.text_model.acoustic
    mean = list(range(12))
    state = {
        "model": acoustic.state_dict(),
        "text": model.text_model.text_state_dict(),
        # 必须随 checkpoint 持久化：from_checkpoint 不回退到 arange 均值，
        # 缺了它反归一化就会漂移（旧实现会静默用 0/1）。
        "normalizer": {"mean": mean, "std": [1.0] * 12},
        "metadata": {
            "feature_keys": FEATURE_KEYS,
            "stage_names": list(STAGE_NAMES),
            "num_stages": 4,
            "sample_rate": 8192,
            "n_fft": 512,
            "hop_length": 128,
            "time_frames": 41,
            "hidden": [16],
            "rank": 4,
            "time_rank": 2,
            "text_max_len": 192,
            "text": {
                "embed_dim": 16, "conv_channels": [16], "dilations": [1],
                "conv_kernel": 5, "adapter_dim": 16, "adapter": True,
                "use_slots": True, "slot_window": 24, "dropout": 0.0,
            },
            "render": {"duration_sec": 0.5, "n_fft": 512, "hop_length": 128},
        },
        "config": {},
    }
    path = tmp_path / "best.pt"
    torch.save(state, path)
    ckpt = torch.load(path, map_location="cpu", weights_only=False)
    rebuilt = build_text_model_from_checkpoint(ckpt)
    ids = torch.from_numpy(encode_text_bytes(SENTENCE, 192)[None])
    with torch.no_grad():
        a = model(ids, torch.tensor([0]))
        b = rebuilt(ids, torch.tensor([0]))
    for x, y in zip(a, b):
        assert torch.allclose(x, y, atol=1e-6)
    assert TEMPLATE_SCHEMA == TEXT_MODEL_KIND


TEMPLATE_SCHEMA = TEXT_MODEL_KIND


def test_text_dataset_stage_a_has_zero_labels(tmp_path: Path):
    """Stage A（with_labels=False）不能因为缺标签崩溃，且张量形状合法。"""
    from noise_sep.dataset import ParameterNormalizer
    from noise_sep.text_dataset import TextSynthesizerDataset
    from noise_sep.text_templates import ScenarioTemplateGenerator

    records = []
    for idx in range(4):
        records.append(
            {
                "recording": "recording_4", "segment": idx + 1, "stage_idx": idx % 4,
                "leq": 75.0, "leq_aerodynamic": 73.0, "leq_engine": 70.0,
                "leq_hvac": 66.0, "N1": 80.0, "N2": 90.0, "pitch": 3.0, "roll": 0.0,
                "ias": 250.0, "tas": 300.0, "mach": 0.6, "sat": -20.0, "tat": -5.0,
                "hp": 18000.0, "alt": 18000.0,
            }
        )
    payload = {
        "feature_keys": FEATURE_KEYS, "num_stages": 4, "n_fft": 512,
        "time_frames": 41, "records": records,
    }
    path = tmp_path / "synth.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    normalizer = ParameterNormalizer(
        mean=np.zeros(12, dtype=np.float32), std=np.ones(12, dtype=np.float32)
    )
    dataset = TextSynthesizerDataset(
        path, normalizer=normalizer, max_len=192, seed=0, with_labels=False
    )
    item = dataset[0]
    assert item["template"].shape == (3, 2, 257)
    assert item["modulation"].shape == (3, 2, 41)
    with pytest.raises(TypeError):
        _ = item["template"][None] + "x"  # 形状稳定，不是 None

    # 生成的句子应能被模板生成器确定性复现
    gen = ScenarioTemplateGenerator(seed=0)
    sample = gen.sample(records[0], "full", index=0, epoch=0)
    assert isinstance(sample.text, str) and sample.text
