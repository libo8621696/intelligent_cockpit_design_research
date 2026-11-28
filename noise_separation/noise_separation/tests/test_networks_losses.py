import torch

from noise_sep.distributed import select_device
from noise_sep.losses import MCMixITLoss, SynthesizerLoss
from noise_sep.networks import LightweightNoiseSynthesizer, MultichannelTDCN


def test_device_selection_respects_cpu_override(monkeypatch):
    monkeypatch.setenv("NOISE_SEP_DEVICE", "cpu")
    assert select_device().type == "cpu"


def _tiny_separator():
    return MultichannelTDCN(
        n_src=3, in_chan=2, channels=16, bottleneck=8,
        kernel_size=128, stride=64, num_blocks=2, num_repeats=1,
    )


def test_separator_forward_and_backward():
    model = _tiny_separator()
    mixture = torch.randn(2, 2, 8192)
    estimates = model(mixture)
    assert estimates.shape == (2, 3, 2, 8192)
    # 混合一致性：三路严格相加回混合
    assert torch.allclose(estimates.sum(dim=1), mixture, atol=1e-5)

    target = torch.stack([mixture, torch.randn_like(mixture)], dim=1)
    loss = MCMixITLoss(n_src=3, n_mix=2, n_fft=512, hop_length=128)(estimates, target)
    assert torch.isfinite(loss)
    loss.backward()
    assert model.encoder.conv.weight.grad is not None


def test_mixit_loss_is_low_for_exact_decomposition():
    mix = torch.randn(1, 2, 4096)
    s1, s2 = mix * 0.3, mix * 0.7
    s3 = torch.randn(1, 2, 4096) * 0.01
    estimates = torch.stack([s1, s2, s3], dim=1)
    estimates = torch.nn.functional.pad(estimates, (0, 0))
    target = torch.stack([s1 + s2, s3], dim=1)
    criterion = MCMixITLoss(n_src=3, n_mix=2, lambda_spatial=0.0, lambda_div=0.0,
                            n_fft=512, hop_length=128)
    loss, parts = criterion(estimates, target, return_components=True)
    assert parts["time"] < 1e-8


def test_synthesizer_shapes_and_size():
    model = LightweightNoiseSynthesizer(
        param_dim=12, num_stages=4, n_fft=2048, time_frames=641,
        hidden=(256, 512, 1024), rank=32, time_rank=8,
    )
    params = torch.randn(4, 12)
    stage = torch.zeros(4, 4)
    stage[:, 2] = 1.0
    out = model(params, stage)
    assert out["template"].shape == (4, 3, 2, 1025)
    assert out["modulation"].shape == (4, 3, 2, 641)
    assert out["leq"].shape == (4, 3)
    # 模板沿频率和为 1，调制沿时间均值为 1
    assert torch.allclose(out["template"].sum(-1), torch.ones(4, 3, 2), atol=1e-5)
    assert torch.allclose(out["modulation"].mean(-1), torch.ones(4, 3, 2), atol=1e-5)
    # 文档要求约 4.2 MB；本实现 1.2 M 参数 ≈ 4.8 MB
    assert 3.0 <= model.size_mb() <= 6.0
    # Leq 初始点应落在物理量级附近，而不是 0
    assert float(out["leq"].mean()) > 50


def test_synthesizer_loss_backward():
    model = LightweightNoiseSynthesizer(
        param_dim=12, num_stages=4, n_fft=512, time_frames=65,
        hidden=(32, 64), rank=4, time_rank=2,
    )
    batch = 2
    params = torch.randn(batch, 12)
    stage = torch.zeros(batch, 4)
    stage[:, 0] = 1.0
    pred = model(params, stage)
    target = {
        "template": torch.softmax(torch.randn(batch, 3, 2, 257), dim=-1),
        "modulation": torch.rand(batch, 3, 2, 65) + 0.5,
        "leq": torch.rand(batch, 3) * 20 + 60,
    }
    loss, parts = SynthesizerLoss()(pred, target)
    assert torch.isfinite(loss)
    loss.backward()
    assert any(p.grad is not None for p in model.parameters())
