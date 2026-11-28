"""字节级分词器：中文需求文字 → ONNX 图可直接消费的整数序列。

为什么用 UTF-8 字节而不是字/词
------------------------------
ONNX Runtime 没有中文分词器，也不适合在图内携带词表资产；而按 UTF-8 字节
编码只需要一个 **固定 259 项** 的词表（3 个特殊符号 + 256 个字节值），
对任何未来出现的汉字、标点、单位、甚至英文都成立。示例句
「现在在18000英尺高度，开始大推力爬升，俯仰角为5度，修正空速250节」约
40 个汉字，UTF-8 编码约 110 字节，远低于默认 192 的长度上限。

编码格式（与训练/ONNX 严格一致，改动需同时升级 metadata 中的
``tokenizer`` 字段）::

    0 = PAD
    1 = BOS
    2 = EOS
    3 + b = 字节 b（b ∈ [0, 255]）

因此 :class:`ByteTokenizer` 之外，部署端只需 ``str.encode("utf-8")``，
不涉及任何 Python 侧的“语义解析”——语句理解完全发生在 ONNX 图内。
"""

from __future__ import annotations

import unicodedata
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

PAD_ID = 0
BOS_ID = 1
EOS_ID = 2
BYTE_OFFSET = 3
VOCAB_SIZE = BYTE_OFFSET + 256  # 259
TOKENIZER_NAME = "byte-utf8-v1"


class ByteTokenizer:
    """NFKC 规范化 → UTF-8 字节 → ``+BYTE_OFFSET``，首尾加 BOS/EOS。

    Args:
        max_len: 含 BOS/EOS 的最大长度；超长按字节截断（EOS 仍然保留）。
        normalize: 是否做 NFKC 规范化（全角数字/标点 → 半角），与
            :func:`noise_sep.scenario.parse_scenario_text` 保持一致。
    """

    def __init__(self, max_len: int = 192, normalize: bool = True):
        if max_len < 3:
            raise ValueError("max_len 至少为 3（BOS + 至少 1 字节 + EOS）")
        self.max_len = int(max_len)
        self.normalize = bool(normalize)

    # ------------------------------------------------------------------ core
    def normalize_text(self, text: str) -> str:
        text = str(text)
        if self.normalize:
            text = unicodedata.normalize("NFKC", text)
        return text.strip()

    def encode(self, text: str, *, max_len: int | None = None) -> np.ndarray:
        """返回 int64 ``[L]``（含 BOS/EOS，未做 batch 内 padding）。"""
        limit = int(max_len or self.max_len)
        payload = self.normalize_text(text).encode("utf-8")
        budget = max(0, limit - 2)
        payload = payload[:budget]
        ids = np.empty(len(payload) + 2, dtype=np.int64)
        ids[0] = BOS_ID
        ids[1:-1] = np.frombuffer(payload, dtype=np.uint8).astype(np.int64) + BYTE_OFFSET
        ids[-1] = EOS_ID
        return ids

    def encode_batch(
        self, texts: Sequence[str], *, pad_to: int | None = None
    ) -> Tuple[np.ndarray, np.ndarray]:
        """批量编码 → ``(ids [B,L] int64, mask [B,L] float32)``。

        ``pad_to`` 默认取 batch 内最长序列；显式给定时按该长度补 PAD/截断。
        ``mask`` 为 1 表示真实 token（BOS/EOS 计为 1），PAD 为 0。
        """
        encoded: List[np.ndarray] = [self.encode(t) for t in texts]
        width = int(pad_to) if pad_to else max((len(x) for x in encoded), default=0)
        width = max(width, 0)
        ids = np.full((len(encoded), width), PAD_ID, dtype=np.int64)
        for row, seq in enumerate(encoded):
            seq = seq[:width]
            ids[row, : seq.size] = seq
        mask = (ids != PAD_ID).astype(np.float32)
        return ids, mask

    def decode(self, ids: Sequence[int] | np.ndarray) -> str:
        """把 token 序列还原为文字（调试/审计用，跳过 PAD/BOS/EOS）。"""
        raw = bytes(
            int(i) - BYTE_OFFSET
            for i in np.asarray(ids, dtype=np.int64).reshape(-1)
            if int(i) >= BYTE_OFFSET
        )
        return raw.decode("utf-8", errors="replace")

    # ------------------------------------------------------------- metadata
    def to_metadata(self) -> Dict[str, Any]:
        return {
            "tokenizer": TOKENIZER_NAME,
            "vocab_size": VOCAB_SIZE,
            "max_len": self.max_len,
            "pad_id": PAD_ID,
            "bos_id": BOS_ID,
            "eos_id": EOS_ID,
            "byte_offset": BYTE_OFFSET,
            "normalize": self.normalize,
        }

    @classmethod
    def from_metadata(cls, payload: Dict[str, Any] | None) -> "ByteTokenizer":
        payload = payload or {}
        name = payload.get("tokenizer", TOKENIZER_NAME)
        if name != TOKENIZER_NAME:
            raise ValueError(f"不支持的 tokenizer: {name}（仅支持 {TOKENIZER_NAME}）")
        for key, expected in (
            ("pad_id", PAD_ID), ("bos_id", BOS_ID), ("eos_id", EOS_ID),
            ("byte_offset", BYTE_OFFSET), ("vocab_size", VOCAB_SIZE),
        ):
            if key in payload and int(payload[key]) != expected:
                raise ValueError(
                    f"metadata 的 {key}={payload[key]} 与代码常量 {expected} 不一致"
                )
        return cls(
            max_len=int(payload.get("max_len", 192)),
            normalize=bool(payload.get("normalize", True)),
        )


__all__ = [
    "BYTE_OFFSET",
    "BOS_ID",
    "ByteTokenizer",
    "EOS_ID",
    "PAD_ID",
    "TOKENIZER_NAME",
    "VOCAB_SIZE",
]
