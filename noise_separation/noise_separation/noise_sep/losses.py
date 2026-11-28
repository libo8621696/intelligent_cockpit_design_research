"""MC-MixIT 联合损失。

损失由四部分组成（对应文档「空间一致性损失函数（SCM）数学建模」）：

1. **时域重构项** ``L_time``：网络输出 ``S``（=3）个源，MoM 含 ``K``（=2）个
   混合。穷举「哪些源拼成第 1 个混合」的所有 K 子集划分，**逐样本**取最小
   重构误差，而不是整批共用一个划分。整批共用划分会让大部分样本拿到非最优
   的伪标签，是 MixIT 训练效果变差最常见的原因。

   划分同时作用在 2 通道上：``ṽ_k = Σ_{j∈C_k} ŝ_j``，损失为
   ``Σ_k ||ṽ_k − v_k||²``（``v_k`` 是真实的混合波形）。

2. **空间一致性项** ``L_scm``：把信号变换到频域，计算双通道交叉谱
   ``X0(f,t)·conj(X1(f,t))`` 的逐频点能量，目标混合与该重构组合的空间分布
   必须一致——这正是 0.5 m 阵列在 65.536 kHz 下最多 96 个采样点时延的确定性
   约束（文档 §「空间声学阵列拓扑标定」）。

3. **信噪比项** ``L_snr``：用 ``10·log10(err² + 10^(-max_snr/10)·ref²)``
   代替裸 MSE，避免高能量片段主导梯度（参考 sound-separation-master 的
   log-MSE）。

4. **多样性正则** ``L_div``（可选）：源之间的归一化相关系数越大惩罚越重。
   MixIT 存在退化解（某个源凭空造出两个高度相关的分量），该正则把它压住。

最终损失：``L = L_time + λ_snr·L_snr + λ_scm·L_scm + λ_div·L_div``。
默认 ``λ_snr=1``（SNR 形式的时域项已含尺度归一）、``λ_scm=0.2``
（文档规定 0.2）、``λ_div=0.05``。
"""

from __future__ import annotations

import itertools
from typing import Dict, List, Sequence, Tuple

import torch
import torch.nn as nn
import torch.nn.functional as F

from .networks import stft


def _stabilized_log10(x: torch.Tensor, eps: float = 1e-8) -> torch.Tensor:
    return torch.log10(x + eps)


def log_mse_loss(
    reference: torch.Tensor, estimate: torch.Tensor, max_snr: float = 30.0
) -> torch.Tensor:
    """负对数 MSE（SNR 形式），返回 ``[B]``。

    ``10·log10( 10^(-max_snr/10)·ref_pow + err_pow )``，第 1 维之后全部求和。
    """
    err_pow = torch.sum((reference - estimate) ** 2, dim=list(range(1, reference.dim())))
    ref_pow = torch.sum(reference**2, dim=list(range(1, reference.dim())))
    bias = 10.0 ** (-max_snr / 10.0) * ref_pow
    return 10.0 * _stabilized_log10(bias + err_pow)


def spatial_signature(
    audio: torch.Tensor, n_fft: int, hop_length: int, window: torch.Tensor
) -> torch.Tensor:
    """逐频点空间签名 ``mean_t |X0 · conj(X1)|``。

    Args:
        audio: ``[..., 2, T]`` 双通道波形（任意前导维度）。
    Returns:
        ``[..., F]`` 非负实数谱，刻画 0.5 m 间距造成的频率相关相位/幅度差。
    """
    spec = stft(audio, n_fft, hop_length, window)  # [..., 2, F, frames]
    cross = spec[..., 0, :, :] * torch.conj(spec[..., 1, :, :])
    return torch.mean(torch.abs(cross), dim=-1)


def _normalized_corr(a: torch.Tensor, b: torch.Tensor, eps: float = 1e-8) -> torch.Tensor:
    """逐样本、逐源对的时域归一化相关（取绝对值）。``a,b``: ``[B,2,T]``。"""
    a = a - a.mean(dim=-1, keepdim=True)
    b = b - b.mean(dim=-1, keepdim=True)
    num = (a * b).sum(dim=-1)  # [B,2]
    den = torch.sqrt((a**2).sum(dim=-1) * (b**2).sum(dim=-1)) + eps
    return (num / den).abs().mean(dim=-1)  # [B]


class MCMixITLoss(nn.Module):
    """多通道 MixIT 联合损失。

    Args:
        n_src: 网络输出源数（3）。
        n_mix: 每个 MoM 包含的混合数（2）。
        lambda_time: 时域 L2 项权重（默认 1）。
        lambda_snr: SNR 形式时域项权重。
        lambda_spatial: 空间签名项权重（文档规定 0.2）。
        lambda_div: 多样性正则权重（0 关闭）。
        n_fft / hop_length: 空间签名用的 STFT 参数。
        max_snr: SNR 项的参考上限（dB）。
    """

    def __init__(
        self,
        n_src: int = 3,
        n_mix: int = 2,
        lambda_time: float = 1.0,
        lambda_snr: float = 1.0,
        lambda_spatial: float = 0.2,
        lambda_div: float = 0.05,
        n_fft: int = 2048,
        hop_length: int = 512,
        max_snr: float = 30.0,
    ):
        super().__init__()
        if n_src < n_mix:
            raise ValueError("n_src 必须 >= n_mix")
        self.n_src = n_src
        self.n_mix = n_mix
        self.lambda_time = lambda_time
        self.lambda_snr = lambda_snr
        self.lambda_spatial = lambda_spatial
        self.lambda_div = lambda_div
        self.n_fft = n_fft
        self.hop_length = hop_length
        self.max_snr = max_snr
        self.register_buffer("window", torch.hann_window(n_fft))
        # 穷举「哪些源组成第 1 个混合」，其余源自动归第 2 个（能量守恒）
        self.partitions: List[Tuple[int, ...]] = list(
            itertools.combinations(range(n_src), n_mix)
        )
        if n_mix == 1:  # 只有一个混合时退化为普通 MixIT
            self.partitions = [(i,) for i in range(n_src)]

    def _signature(self, audio: torch.Tensor) -> torch.Tensor:
        return spatial_signature(audio, self.n_fft, self.hop_length, self.window)

    def _partition_estimates(self, estimates: torch.Tensor) -> torch.Tensor:
        """按所有划分生成 ``[P,B,mix,2,T]``。"""
        total = estimates.sum(dim=1)  # [B,2,T]
        outs = []
        for assign in self.partitions:
            first = estimates[:, list(assign)].sum(dim=1)
            outs.append(torch.stack([first, total - first], dim=1))
        return torch.stack(outs, dim=0)

    def forward(
        self,
        estimates: torch.Tensor,
        mixtures: torch.Tensor,
        return_components: bool = False,
    ):
        """计算损失。

        Args:
            estimates: 网络输出 ``[B, n_src, 2, T]``（已做混合一致性投影）。
            mixtures: ``[B, n_mix, 2, T]``，即 ``(m1, m2)``。
        Returns:
            ``loss``；``return_components=True`` 时返回 ``(loss, dict)``，
            含各项数值与逐样本最优划分。
        """
        if estimates.dim() != 4 or mixtures.dim() != 4:
            raise ValueError("estimates/mixtures 需为 [B, src, mics, T]")
        if estimates.shape[1] != self.n_src:
            raise ValueError(f"estimates 源数 {estimates.shape[1]} != n_src={self.n_src}")
        # AMP 下网络输出可能是 fp16；torch.stft 对 Half 支持有限（尤其 CUDA），
        # 且 L2/SCM 需要 fp32 数值范围，这里统一转回 fp32 再算损失。
        estimates = estimates.float()
        mixtures = mixtures.float()

        # ---- 1) 时域 L2：逐样本在所有划分上取 min ----
        parts_est = self._partition_estimates(estimates)  # [P,B,K,2,T]
        num_part, batch, n_mix = parts_est.shape[:3]
        flat_est = parts_est.reshape(num_part * batch, n_mix, *parts_est.shape[3:])
        flat_tgt = mixtures.repeat(num_part, 1, 1, 1)
        # 按采样点/通道取均值而不是求和：327680 点求和会让 L2 项放大到 1e5
        # 量级，Adam 虽然能自适应，但会与 SNR/空间项完全失衡。均值化后三项
        # 都是 O(0.01–1)，权重才具有物理意义。
        time_l2 = (
            (flat_est - flat_tgt) ** 2
        ).mean(dim=list(range(2, flat_est.dim()))).sum(dim=1).view(num_part, batch)  # [P,B]
        snr_term = log_mse_loss(flat_tgt, flat_est, self.max_snr).view(num_part, batch)
        # 组合项用于选划分（SNR 项更稳定，故也参与选择）
        combined = self.lambda_time * time_l2 + self.lambda_snr * snr_term
        best_idx = combined.argmin(dim=0)  # [B]
        b = torch.arange(estimates.shape[0], device=estimates.device)
        best_recon = parts_est[best_idx, b]  # [B,K,2,T]
        loss_time = time_l2[best_idx, b].mean()
        loss_l2 = loss_time
        loss_snr = snr_term[best_idx, b].mean()

        # ---- 2) 空间一致性 ----
        target_sig = self._signature(mixtures)  # [B,K,F]
        pred_sig = self._signature(best_recon)  # [B,K,F]
        # 交叉谱量级随能量平方变化（~1e-2），直接 MSE 会淹没其他项。
        # 两侧各自按自身平均能量归一后再比较**空间签名的形状**：这样 SCM
        # 项是 O(1) 的无量纲量，λ=0.2 的物理含义才稳定；同时保留频点之间
        # 的相对关系，而 0.5 m 间距的 TDOA 正是体现在这个频率相关形状上。
        pred_scale = pred_sig.abs().mean().detach() + 1e-8
        tgt_scale = target_sig.abs().mean().detach() + 1e-8
        loss_scm = F.mse_loss(pred_sig / pred_scale, target_sig / tgt_scale)

        # ---- 3) 多样性正则 ----
        if self.lambda_div > 0 and self.n_src > 1:
            pairs = list(itertools.combinations(range(self.n_src), 2))
            corrs = torch.stack(
                [_normalized_corr(estimates[:, i], estimates[:, j]) for i, j in pairs],
                dim=1,
            )  # [B, num_pairs]
            loss_div = corrs.mean()
        else:
            loss_div = estimates.new_zeros(())

        total = (
            self.lambda_time * loss_l2
            + self.lambda_snr * loss_snr
            + self.lambda_spatial * loss_scm
            + self.lambda_div * loss_div
        )

        if return_components:
            comps: Dict[str, float] = {
                "time": float(loss_l2.detach()),
                "snr": float(loss_snr.detach()),
                "spatial": float(loss_scm.detach()),
                "div": float(loss_div.detach()),
                "num_assignments": len(self.partitions),
            }
            return total, comps
        return total


class SynthesizerLoss(nn.Module):
    """合成器监督损失（三类目标 + Leq 回归）。

    * ``template``：与分离结果的平均归一化幅度谱做交叉熵/余弦；
    * ``modulation``：与真实时域能量包络做 MSE；
    * ``leq``：三路 LAeq 的 Huber 回归（dB 域）。

    Args:
        w_template / w_mod / w_leq: 各项权重。
        leq_scale: dB 误差的缩放（除以它后进 Huber，避免梯度量级失衡）。
    """

    def __init__(
        self,
        w_template: float = 1.0,
        w_mod: float = 0.5,
        w_leq: float = 1.0,
        leq_scale: float = 10.0,
    ):
        super().__init__()
        self.w_template = w_template
        self.w_mod = w_mod
        self.w_leq = w_leq
        self.leq_scale = leq_scale

    def forward(
        self,
        predictions: Dict[str, torch.Tensor],
        targets: Dict[str, torch.Tensor],
    ) -> Tuple[torch.Tensor, Dict[str, float]]:
        pred_t = predictions["template"]
        tgt_t = targets["template"]
        # 目标模板也按频率归一（与预测一致），用余弦距离衡量谱形状
        tgt_t = tgt_t / (tgt_t.sum(dim=-1, keepdim=True) + 1e-8)
        loss_template = (
            1.0 - F.cosine_similarity(pred_t.flatten(0, 2), tgt_t.flatten(0, 2), dim=-1)
        ).mean()

        pred_m = predictions["modulation"]
        tgt_m = targets["modulation"]
        tgt_m = tgt_m / (tgt_m.mean(dim=-1, keepdim=True) + 1e-8)
        loss_mod = F.mse_loss(pred_m, tgt_m)

        loss_leq = F.smooth_l1_loss(
            (predictions["leq"] - targets["leq"]) / self.leq_scale,
            torch.zeros_like(predictions["leq"]),
        )

        total = (
            self.w_template * loss_template
            + self.w_mod * loss_mod
            + self.w_leq * loss_leq
        )
        return total, {
            "template": float(loss_template.detach()),
            "modulation": float(loss_mod.detach()),
            "leq": float(loss_leq.detach()),
        }


# --------------------------------------------------------------------------- #
#                      文本条件损失（文字 → 参数 / 阶段）                        #
# --------------------------------------------------------------------------- #
def explicit_field_weights(stated_mask: torch.Tensor, inferred_weight: float = 0.7) -> torch.Tensor:
    """按「句子是否明确给出该字段」给每个参数加权。

    ``stated_mask`` 形状 ``[B,12]``，1 = 句子明确给出；未给出的字段由世界知识
    推断，标签本身噪声更大，权重降到 ``inferred_weight``。
    """
    return torch.where(stated_mask > 0.5, torch.ones_like(stated_mask),
                       torch.full_like(stated_mask, float(inferred_weight)))


class TextConditionLoss(nn.Module):
    """文本分支监督：归一化参数 SmoothL1 + 阶段交叉熵。

    Args:
        w_param: 参数项权重。
        w_stage: 阶段项权重。
        inferred_weight: 句子未明确给出字段的权重（默认 0.7）。
        leq_index: ``leq`` 在参数向量中的下标（默认 0），仅在提供
            ``stated_leq`` 时参与加权；句子里几乎不会给声级，所以默认被降权。
    """

    def __init__(
        self,
        w_param: float = 1.0,
        w_stage: float = 0.5,
        inferred_weight: float = 0.7,
        leq_index: int = 0,
    ):
        super().__init__()
        self.w_param = float(w_param)
        self.w_stage = float(w_stage)
        self.inferred_weight = float(inferred_weight)
        self.leq_index = int(leq_index)

    def forward(
        self,
        predictions: Dict[str, torch.Tensor],
        targets: Dict[str, torch.Tensor],
    ) -> Tuple[torch.Tensor, Dict[str, float]]:
        pred_params = predictions["params_pred"]
        tgt_params = targets["params"]
        if "stated_mask" in targets:
            weights = explicit_field_weights(targets["stated_mask"], self.inferred_weight)
        else:
            weights = torch.ones_like(tgt_params)
        # SmoothL1 逐元素后按字段权重加权平均
        per_elem = F.smooth_l1_loss(pred_params, tgt_params, reduction="none")
        loss_param = (per_elem * weights).sum() / weights.sum().clamp(min=1.0)

        tgt_stage = targets["stage_idx"].long()
        loss_stage = F.cross_entropy(predictions["stage_logits"], tgt_stage)

        total = self.w_param * loss_param + self.w_stage * loss_stage
        return total, {
            "param": float(loss_param.detach()),
            "stage": float(loss_stage.detach()),
        }


class CombinedSynthLoss(nn.Module):
    """声学监督（:class:`SynthesizerLoss`）+ 文本条件监督。

    ``predictions`` 需同时含声学键（template/modulation/leq）与文本键
    （params_pred/stage_logits）；``targets`` 需含 ``params``/``stage_idx``，
    可选 ``stated_mask``。``w_text=0`` 时退化为旧合成器损失。
    """

    def __init__(self, synth_loss: SynthesizerLoss, text_loss: TextConditionLoss,
                 w_text: float = 1.0):
        super().__init__()
        self.synth_loss = synth_loss
        self.text_loss = text_loss
        self.w_text = float(w_text)

    def forward(self, predictions, targets):
        total, parts = self.synth_loss(predictions, targets)
        text_total, text_parts = self.text_loss(predictions, targets)
        for key, value in text_parts.items():
            parts[f"text_{key}"] = value
        parts["text"] = float(text_total.detach())
        return total + self.w_text * text_total, parts
