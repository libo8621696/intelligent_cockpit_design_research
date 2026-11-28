"""驾驶舱多源机械噪声自监督分离（MC-MixIT）与参数化合成工程。

端到端模块划分：

数据层
    - :mod:`noise_sep.sql_database` —— backend/cockpit.db + noise_clips → JSON（默认）
    - :mod:`noise_sep.tables`    —— 中文 Markdown 关联大表解析（补充 N2 / 旧版）
    - :mod:`noise_sep.stages`    —— 4 类飞行阶段划分
    - :mod:`noise_sep.database`  —— 数据库通用结构 / 旧版 Markdown 构建
    - :mod:`noise_sep.build_database` —— 数据库构建命令行
    - :mod:`noise_sep.audio`     —— WAV 读写与 16 bit/44.1k → 65.536k 双通道重采样

分离网络（无需纯净标签）
    - :mod:`noise_sep.dataset`   —— JSON 数据库 → MoM 自监督样本
    - :mod:`noise_sep.networks`  —— 多通道 TDCN++ 分离器 / 轻量合成器
    - :mod:`noise_sep.losses`    —— MC-MixIT 时域重构 + SCM 空间一致性损失
    - :mod:`noise_sep.distributed` —— CUDA/CPU 统一的单卡/DDP 运行时（4×L20 / 2×V100）
    - :mod:`noise_sep.train_separation` —— 自监督分离训练
    - :mod:`noise_sep.physics`   —— 气动/发动机/环控物理对齐与 Leq 分解
    - :mod:`noise_sep.extract`   —— 离线分离、Leq 回写与紧凑标签生成

参数化合成
    - :mod:`noise_sep.synth`     —— 谱模板/时域调制/Leq 标签与数据集
    - :mod:`noise_sep.train_synth` —— 16 维输入合成器训练
    - :mod:`noise_sep.infer`     —— 随机相位 + iSTFT 合成、ONNX 导出与 INT8 量化
    - :mod:`noise_sep.service`   —— FastAPI 微服务
"""

__version__ = "1.1.0"

__all__ = ["__version__"]
