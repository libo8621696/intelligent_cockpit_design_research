import numpy as np
import torch

from noise_sep.audio import NUM_SAMPLES, SAMPLE_RATE, load_stereo, wav_info
from noise_sep.config import PROJECT_ROOT, resolve_data
from noise_sep.dataset import (
    MMomDataset,
    ParameterNormalizer,
    split_records,
)
from noise_sep.database import load_database


def test_source_clip_audio_format(first_wav):
    """backend/noise_clips 的源片段：16 bit / 44.1 kHz / 单声道 / 5 s。"""
    info = wav_info(first_wav)
    assert info.sample_rate == 44_100
    assert info.channels == 1
    assert info.sample_width == 2  # 16 bit
    assert info.num_frames == 220_500


def test_clips_pair_to_model_stereo(usable_records):
    rec = usable_records[0]
    wav = load_stereo(
        resolve_data(rec["file_path"]), resolve_data(rec["ch2_path"])
    )
    assert wav.shape == (2, NUM_SAMPLES)
    assert wav.dtype.name == "float32"
    assert np.isfinite(wav).all()


def test_split_has_no_recording_leakage(db):
    split = split_records(db, val_fraction=0.2, seed=0)
    train_rec = {db["records"][i]["recording"] for i in split.train_idx}
    val_rec = {db["records"][i]["recording"] for i in split.val_idx}
    assert train_rec.isdisjoint(val_rec)
    assert len(split.train_idx) + len(split.val_idx) == 2356


def test_dataset_item_shapes_and_pairing(db):
    records = [r for r in db["records"] if r.get("audio_exists") and not r.get("excluded")][:8]
    norm = ParameterNormalizer.fit(records)
    ds = MMomDataset(
        PROJECT_ROOT / "data" / "noise_database.json",
        records=records,
        normalizer=norm,
        random_second=False,
        stage_grouped=True,
    )
    item = ds[0]
    assert item["m1"].shape == (2, NUM_SAMPLES)
    assert item["m2"].shape == (2, NUM_SAMPLES)
    assert torch.allclose(item["mom"], item["m1"] + item["m2"])
    assert item["params1"].shape == (12,)
    assert item["stage1"].shape == (4,)
    assert int(item["idx2"]) != int(item["idx1"])
    assert torch.isfinite(item["m1"]).all()
    # wave_scale=0.5 后峰值不应超过 1（24 bit 满幅）
    assert float(item["m1"].abs().max()) <= 1.0


def test_normalizer_roundtrip(usable_records):
    norm = ParameterNormalizer.fit(usable_records[:100])
    raw = np.array([usable_records[0][k] for k in norm.feature_keys], dtype=np.float32)
    restored = norm.denormalize(norm.normalize(raw))
    assert np.allclose(raw, restored, atol=1e-4)


def test_stage_grouped_pairs_same_stage(db):
    records = [r for r in db["records"] if r.get("audio_exists") and not r.get("excluded")][:64]
    norm = ParameterNormalizer.fit(records)
    ds = MMomDataset(
        PROJECT_ROOT / "data" / "noise_database.json",
        records=records,
        normalizer=norm,
        random_second=True,
        stage_grouped=True,
        seed=1,
    )
    ds.set_epoch(0)
    for i in range(10):
        j = ds._pick_second(i)
        assert ds.records[i]["stage_idx"] == ds.records[j]["stage_idx"]
