# 驾驶舱多源机械噪声自监督分离与参数化合成（MC-MixIT）

本工程是《噪声分离神经网络模型构建-待填充20261018v1.docx》的完整可运行实现：

- **输入**：仓库根 `backend/cockpit.db` 的噪声/飞行参数（18 列 SQLite）
  + `backend/noise_clips` 的双通道 5 s 片段（16 bit / 44.1 kHz / 单声道）；
  训练时配对、重采样为 24 bit / 65 536 Hz / 2 ch / 5 s；
- **无标签分离**：MC-MixIT 自监督训练 + 0.5 m 阵列空间协方差一致性约束；
- **物理对齐**：用气动 / 发动机 / 环控的频域先验自动锁定三路输出；
- **参数化合成**：12 维飞行参数 + 4 维飞行阶段 → 轻量 MLP → 幅度谱模板 /
  时域调制 / 三路 Leq → 随机相位 + iSTFT → 24 bit 双通道 WAV；
- **部署**：ONNX 静态图 + FastAPI 内存流式接口（CPU，无需 GPU）。

> 关键约束：全流程**不需要任何纯净源 ground truth**。监督信号来自
> 「混合物的混合物」（MoM）重构误差与双通道空间签名，不是人工标注。

---

## 1. 目录结构

```text
noise_separation/
├── data/
│   ├── flight_noise_metadata.json   # docx 要求的严格对象列表（2376 条）
│   ├── noise_database.json          # 富数据库（训练/审计用）
│   ├── schema.json                  # JSON Schema
│   └── README.md                    # 数据口径与规模说明
├── configs/
│   ├── default.yaml                 # 生产配置（4×L20 / 2×V100）
│   └── smoke.yaml                   # 极小网络端到端冒烟
├── noise_sep/
│   ├── tables.py                    # Markdown 关联大表解析（补充 N2 / 旧版源）
│   ├── stages.py                    # 4 类飞行阶段划分
│   ├── sql_database.py              # SQLite + noise_clips → JSON 数据库（默认）
│   ├── database.py                  # 通用数据库结构 / 旧版 Markdown 构建
│   ├── build_database.py            # 数据库构建 CLI
│   ├── audio.py                     # WAV 读写（源 16 bit/44.1k → 65.536 kHz 立体声）
│   ├── dataset.py                   # JSON → MoM 自监督样本（按录音切分）
│   ├── networks.py                  # 多通道 TDCN++ / 轻量合成器
│   ├── losses.py                    # MC-MixIT 时域 + SCM + SNR + 多样性
│   ├── distributed.py               # CUDA/CPU 单卡 / NCCL DDP 运行时
│   ├── train_separation.py          # 分离训练入口
│   ├── physics.py                   # 物理先验对齐、A 计权、Leq 分解
│   ├── extract.py                   # 离线分离 + Leq 回写 + 紧凑标签
│   ├── synth.py                     # 合成器标签/数据集
│   ├── train_synth.py               # 合成器训练入口
│   ├── infer.py                     # 合成、NumPy STFT/iSTFT、ONNX 导出
│   └── service.py                   # FastAPI 微服务
├── scripts/
│   ├── prepare_wavs.py              # 可选：预生成双通道立体声缓存
│   ├── smoke_test.sh                # 端到端冒烟
│   ├── run_pipeline.sh              # 生产流水线
│   └── export_onnx.py               # ONNX 导出 + INT8 动态量化
├── tests/                           # pytest（数据库/数据集/损失/推理）
├── requirements.txt
└── README.md
```

仓库根的数据资产（权威数据源）：

```text
../../backend/cockpit.db                          # noise_library_row 18 列 + 录音/阶段表
../../backend/noise_clips/recording_N_chX/…       # 每通道 16 bit / 44.1 kHz / 5 s
../../发动机转速时间历程时刻-…-1011v1.md            # 仅用于补充 SQLite 未存的 N2
../../发动机转速时刻-飞行参数-声压级关联表-更新.md     # 旧版/补充 Markdown 源
```

---

## 2. 数据：已内置的 JSON 数据库

两份文件由 `noise_sep.build_database` 从 `backend/cockpit.db` +
`backend/noise_clips` 构建（N2 从仓库根 Markdown 补充）：

| 文件 | 形式 | 记录数 | 用途 |
|---|---|---:|---|
| `data/flight_noise_metadata.json` | 纯对象列表 | 2376 | **严格符合 docx 示例**，可直接喂给文档里的 `DatasetExtractor` |
| `data/noise_database.json` | `{schema, …, records}` | 2376 | 训练/分离/审计；保留录音、时刻、双通道 Leq、左右发转速、发动机/姿态溯源 |

严格记录固定 13 个键，顺序不可变：

```json
{
  "file_path": "./backend/noise_clips/recording_4_ch1/recording_4_ch1_seg0001.wav",
  "leq": 77.77, "N1": 76.6, "N2": 98.5,
  "pitch": 3.0, "roll": 15.6,
  "ias": 261.1, "tas": 396.1, "mach": 0.7,
  "sat": -32.3, "tat": -11.6,
  "hp": 27004.0, "alt": 27478.0,
  "stage_idx": 2
}
```

- 12 个参数全部为有限数值（`allow_nan=False` 写盘，构建后二次校验）；
- `stage_idx`：0 地面 / 1 起飞爬升 / 2 巡航 / 3 下降进近；
- 2356 条有完整 ch1/ch2 片段；20 条尾段未落盘，已标记 `excluded=true` 并在训练中跳过。

> 口径说明：docx 的「4800 个片段」= 20 段录音 × 120 段 × 2 通道；整理为双通道
> 立体声后是 2356 个可用 5 s 文件。关联表无湿度传感器，富库中的 `humidity`
> 是**高度/温度物理代理**并显式标注 `humidity_source`，不属于 12 维网络输入。
> 详见 [`data/README.md`](data/README.md)。

重新构建（可选）：

```bash
cd noise_separation/noise_separation
python -m noise_sep.build_database                       # 自动定位仓库根 backend/
python -m noise_sep.build_database --config configs/default.yaml
```

---

## 3. 方法

### 3.1 MC-MixIT：没有标签时如何定义分离目标

从数据集中随机取两个混合片段 `m1, m2`，在时域相加得到 MoM：

```text
MoM = m1 + m2
```

网络输出 `S=3` 路双通道源 `ŝ_1..ŝ_3`。穷举所有「哪些源组成 m1」的 2 源划分
（3 种），对**每个样本**取重构误差最小的划分作为伪标签：

```text
P = { (0,1), (0,2), (1,2) }
ṽ_k = Σ_{j∈C_k} ŝ_j,   ṽ_other = Σ ŝ_j − ṽ_k
L_time = min_{C∈P} Σ_k ||ṽ_k − m_k||² / (2T)
```

逐样本取 min 是 MixIT 的关键：整批共用一个划分会让多数样本拿到次优伪标签。

### 3.2 0.5 m 阵列的空间一致性（SCM）

对双通道 STFT `X_c(f,t)` 计算交叉谱签名：

```text
SCM(f) = mean_t | X_0(f,t) · conj(X_1(f,t)) |
```

目标混合与重构组合的 SCM 形状必须一致。`0.5 m / 340 m·s⁻¹ ≈ 1.47 ms`
在 65 536 Hz 下对应最多 96 个采样点，表现为随频率确定的相位差；约束 SCM
形状即可把三路源的空间位置分开。实现中两侧各自按平均能量归一，使该项为
O(1) 无量纲量，`λ_scm=0.2`（docx 规定）才有稳定物理含义。

总损失：

```text
L = λ_time·L_time + λ_snr·L_snr + λ_scm·L_scm + λ_div·L_div
```

- `L_snr`：`10·log10(10^(-30/10)·E_ref + E_err)`，抑制高能片段主导；
- `L_div`：源间归一化相关，压住 MixIT 的退化解（一个源拆成两个高度相关分量）。

代码位置：[`losses.py`](noise_sep/losses.py)、[`networks.py`](noise_sep/networks.py)。

### 3.3 分离网络

多通道 TDCN++（ConvTasNet 改进）：

- 自由一维卷积编码器 `kernel_size=128, stride=64`，327 680 点 → 5 119 帧（降采样 64 倍）；
- 8 个膨胀卷积块 × 4 次重复，膨胀率 `1…128`，感受野覆盖 BPF 低频与气动高频；
- 逐源 / 逐麦 / 逐隐维 sigmoid 掩码，解码器与编码器权重绑定；
- 时域混合一致性投影，保证三路严格相加回混合。

### 3.4 物理先验通道对齐

MixIT 的置换在片段间独立，输出通道顺序随机。`physics.py` 用三类特征做
匈牙利匹配，并在整库推理时累计特征后**只求一次置换**，保证同一物理源始终
落在同一输出通道：

| 源 | 判据 |
|---|---|
| 气动摩擦 | 2–12 kHz 能量占比最高 + 高频谱平坦 + 低频占比低 |
| 发动机 | 50–600 Hz 离散谱线尖锐度最高（BPF 谐波） |
| 环控空调 | <150 Hz 能量占比最高 + 低频短时平稳 |

对齐后按能量守恒把混合的总 LAeq 分解为 `leq_aerodynamic / leq_engine / leq_hvac`：

```text
LAeq_j = 10·log10( (E_j / ΣE) · 10^(LAeq_total/10) )
```

结果回写 `runs/separated/separated_database.json`，并生成合成器所需的紧凑标签。

### 3.5 参数化减法合成器

- 输入：12 维飞行参数（按训练集 z-score 归一）+ 4 维阶段 One-Hot = 16 维；
- 输出：
  - `template [3,2,1025]`：每路每通道的归一化谱模板（沿频率和为 1）；
  - `modulation [3,2,641]`：5 s 能量起伏（沿时间均值为 1）；
  - `leq [3]`：三路 LAeq（可训练仿射标定，初始 78 dB，避免回归大常数）；
- 参数量 1.18 M ≈ 4.7 MB，落在 docx 的「约 4.2 MB」量级；
- 部署：独立随机相位 × 幅度谱 → iSTFT → 按预测 Leq 标定电平 → 三路求和 → 24 bit WAV。

> 三路必须使用**互相独立**的随机相位；共用相位会相干叠加，使混合 Leq 虚高
> 4–5 dB（工程中已修正，并有对应测试）。

---

## 4. 快速开始

### 4.0 训练硬件与推荐参数

软件前置：**Python ≥ 3.9**（建议 3.10）、PyTorch ≥ 2.1、NumPy ≥ 1.26、SciPy ≥ 1.10。
本工程只针对以下两种 NVIDIA 训练环境交付（均使用标准 **NCCL DDP**）：

| 环境 | 卡数 | 显存 | CUDA / PyTorch | 每卡 batch | 有效 batch | DataLoader workers |
|---|---:|---:|---|---:|---:|---:|
| **L20 + Ubuntu 22.04** | 最多 4 | 48 GB | CUDA 12.x / `cu121` | 2（可调 4） | 8–16 | 8 / 卡 |
| **V100 + Ubuntu 18.04** | 最多 2 | 16 GB | CUDA 11.x / `cu118` | 2 | 4 | 4 / 卡 |

> Ubuntu 18.04 的系统 Python 通常是 3.6，**请用 conda 建 Python 3.9/3.10 环境**
> 后再安装依赖，不要使用系统 Python。Ubuntu 22.04 自带 Python 3.10 可直接用。

安装 PyTorch 时请显式选择 CUDA wheel，避免装到 CPU 版：

```bash
# L20
pip install torch --index-url https://download.pytorch.org/whl/cu121
# V100
pip install torch --index-url https://download.pytorch.org/whl/cu118
pip install -r requirements.txt
```

```bash
cd noise_separation

# 数据库 / 数据集 / 损失 / 推理单元测试
python -m pytest tests -q

# 端到端冒烟（CPU，约 2–4 分钟；含 40 条真实片段的分离）
bash scripts/smoke_test.sh
```

冒烟产物：

```text
runs/smoke/
├── separation/{best.pt, last.pt, normalizer.json, history.json}
├── separated/{separated_database.json, labels/*.npz, synth_database.json}
├── synth/{best.pt, synth_metadata.json}
└── demo.wav / demo_aero.wav / demo_engine.wav / demo_hvac.wav
```

### 4.1 完整训练

`scripts/run_pipeline.sh` 会自动读取 `nvidia-smi`：识别到 V100 时最多用 2 卡，
识别到 L20 时最多用 4 卡，并按型号给出 worker 数。

```bash
# 自动探测（推荐）
bash scripts/run_pipeline.sh configs/default.yaml

# 4×L20：显存充裕时可把每卡 batch 提到 4（有效 batch 16）
NPROC=4 BATCH_SIZE=4 WORKERS=8 bash scripts/run_pipeline.sh configs/default.yaml

# 2×V100：16 GB 显存建议每卡 batch=2
NPROC=2 BATCH_SIZE=2 WORKERS=4 bash scripts/run_pipeline.sh configs/default.yaml

# 单进程（CPU 调试）
NOISE_SEP_DEVICE=cpu NPROC=1 bash scripts/run_pipeline.sh configs/smoke.yaml
```

也可以逐阶段执行：

```bash
# 1) 自监督分离（30 epochs）
#    4×L20
torchrun --nproc_per_node=4 -m noise_sep.train_separation \
  --config configs/default.yaml --batch-size 2 --num-workers 8
#    2×V100
torchrun --nproc_per_node=2 -m noise_sep.train_separation \
  --config configs/default.yaml --batch-size 2 --num-workers 4

# 2) 离线分离 + 物理对齐 + Leq 回写 + 紧凑标签
python -m noise_sep.extract --config configs/default.yaml

# 3) 合成器训练（从 separated_database.json 自动构建 synth_database.json）
#    4×L20
torchrun --nproc_per_node=4 -m noise_sep.train_synth --config configs/default.yaml
#    2×V100
torchrun --nproc_per_node=2 -m noise_sep.train_synth --config configs/default.yaml

# 4) 导出 ONNX + INT8 量化（需 pip install onnx onnxruntime）
python scripts/export_onnx.py --config configs/default.yaml --quantize

# 5) 用数据库第 0 条参数生成 5 s 双通道 WAV
python -m noise_sep.infer --config configs/default.yaml --record 0 \
  --out runs/demo.wav --save-tracks
```

### 4.2 设备选择与 DDP

`noise_sep.distributed.select_device` 只支持两种设备：CUDA（L20/V100，走
标准 `nccl` 后端）与 CPU（`NOISE_SEP_DEVICE=cpu`，用于无卡机器冒烟）。
`NOISE_SEP_DEVICE` 支持 `cuda`、`cuda:N` 或 `cpu`；传入其他值会直接报错，
不会静默回退到未知后端。

训练脚本没有把 `device_ids=[rank]` 硬编码到 CPU 路径，因此单卡、4×L20、
2×V100 使用同一份代码。DDP 启动命令中的 `--nproc_per_node` 不得超过对应
环境的上限（L20 ≤ 4，V100 ≤ 2）。

### 4.3 常用调试参数

```bash
--smoke               # 只跑 1 个 epoch
--batch-size N        # 每卡 batch（L20 可 4，V100 保持 2）
--lr F                # 学习率
--num-workers N       # 每卡 DataLoader worker（L20 用 8，V100 用 4）
--max-steps N         # 每 epoch 最多 N 个训练 batch
--max-val-steps N     # 每 epoch 最多 N 个验证 batch
--limit N             # 合成器只用前 N 条
--per-recording N     # extract 每段录音只取前 N 段（覆盖多录音的快速验证）
```

---

## 5. 部署

### 5.1 ONNX

```bash
python scripts/export_onnx.py --config configs/default.yaml --quantize
# runs/synth/noise_synthesizer.onnx        FP32
# runs/synth/noise_synthesizer.int8.onnx   INT8 动态量化（需 onnxruntime）
# runs/synth/synth_metadata.json（含 12 维键、阶段名、归一化统计量）
```

输入 `flight_params [B,12]`、`flight_stage [B,4]`，输出
`template [B,3,2,1025]`、`modulation [B,3,2,641]`、`leq [B,3]`。
量化模型与 FP32 接口完全一致；`service.load_engine` 默认优先加载 INT8，
不存在时回退 FP32 ONNX，再回退 PyTorch。量化只压缩网络前向，
随机相位重构 / iSTFT 仍按原流程执行。

### 5.2 FastAPI

```bash
pip install fastapi uvicorn
python -m noise_sep.service --config configs/default.yaml
# 或 uvicorn noise_sep.service:app --host 127.0.0.1 --port 8000 --workers 4
```

```bash
curl -X POST http://127.0.0.1:8000/api/v1/synthesize \
  -H 'Content-Type: application/json' \
  -d '{"params":[77.8,76.6,98.5,3.0,15.6,261.1,396.1,0.7,-32.3,-11.6,27004,27478],"stage_idx":2}' \
  --output cabin.wav
```

响应头返回 `X-Elapsed-Ms`、三路 Leq 与总 Leq；音频在内存中打包为 24 bit PCM，
无本地文件 I/O。ONNX Runtime 不可用时自动回退 PyTorch 引擎。

### 5.3 部署性能

| 路径 | 单次 5 s 合成 | 说明 |
|---|---|---|
| PyTorch CPU 回退 | ~0.4 s | 当前离线开发机 CPU（非 L20/V100 训练机）实测；已满足 docx「1 分钟内」硬指标 |
| ONNX Runtime CPU | 目标 30–50 ms | 需在有网构建机安装 `onnx/onnxruntime` 并导出；当前离线环境未安装，未实测 |
| iSTFT（6 通道） | ~80 ms | torch C++ 实现；NumPy 回退为精确重构但更慢 |

训练机（L20/V100）不参与部署推理：ONNX 导出后显卡可完全释放，地面站只需 CPU。
瓶颈主要在 3.9 M 点复数谱生成与 iSTFT；ONNX 引擎可把网络前向压到毫秒级。

---

## 6. 代码与参考实现的对应关系

| 文档/参考 | 本工程 |
|---|---|
| MixIT 逐样本最优划分 `mixit.py::apply_and_get_mix_matrix` | `losses.py::MCMixITLoss._partition_estimates` + `argmin` |
| Google TDCN++ / mixture consistency | `networks.py::MultichannelTDCN` |
| docx 的 `MCMixITLoss` 示例（存在整批划分、通道切片错误） | 重写为逐样本、支持 2 通道、SCM 归一化 |
| docx 的 `LightweightNoiseSynthesizer`（静态展开、无时变性） | 增加时域调制与 Leq 回归，保留 16 维输入与 4.2 MB 量级 |
| docx 的 `DatasetExtractor` | `dataset.py::MMomDataset`（按录音切分、同阶段配对、可复现随机） |
| docx 的 `physics_align_and_compute_leq`（索引错误） | `physics.py::align_sources` + 匈牙利匹配 + 累计对齐 |
| docx 的 FastAPI 示例（`np.repeat` 频谱维错误） | `infer.py` 统一 STFT 形状、批量 iSTFT、独立随机相位 |

---

## 7. 测试与校验

```bash
python -m pytest tests -q
```

覆盖：

- 数据库由 `backend/cockpit.db` 构建：键顺序 / 有限性 / 阶段范围 / 2356 个
  ch1+ch2 音频路径 / SQLite 行数一致性 / N2 溯源；
- 源片段格式（1 ch / 16 bit / 44100 Hz / 220500 点）与配对后的模型格式
  （2 ch / 327680 点 / 65536 Hz）；
- 按录音切分无泄漏、同阶段 MoM 配对、参数归一化往返；
- 分离网络前向形状、混合一致性、MC-MixIT 精确分解损失趋 0、反向传播；
- 合成器输出维度/归一化/参数量、Leq 初始量级；
- NumPy STFT/iSTFT 重构误差 <1e-5、`leq_a_batch` 与参考实现 <1e-6 dB；
- 端到端 render：分量 Leq 标定、总能量守恒、24 bit WAV 字节流；
- ONNX 导出与 INT8 动态量化（`onnx` / `onnxruntime` 可用时）。

---

## 8. 已知限制

1. **没有 ground truth**：自监督分离的绝对质量无法用 SI-SNR 直接评估。工程用
   物理一致性（SCM 形状、分量 Leq 守恒、三路频域先验）做可审计的间接校验；
   若后续获得地面单源录音，可在 `extract.py` 后接标准 SI-SDR 评估。
2. **湿度是代理值**：试飞数据无湿度传感器，`humidity` 不进入 12 维输入。
3. **2356 vs 4800**：见第 2 节口径说明；尾段缺失由数据采集链路决定，不是代码丢弃。
4. **ONNX / INT8 未在本离线环境实测**：代码路径完整，但本机没有
   `onnx/onnxruntime`；PyTorch CPU 推理已端到端验证。有网构建机执行
   `pip install onnx onnxruntime` 后运行 `scripts/export_onnx.py --quantize` 即可。
5. **合成器输出是准平稳幅度包络**：`modulation` 提供 5 s 内的慢变起伏，但不
   重建瞬态（如起落架收放冲击）。需要瞬态时可扩展为条件扩散/流匹配模型。
6. **阶段标签是物理规则推断**：关联表没有官方飞行阶段字段，`stages.py` 用
   高度/空速/高度率/N1 规则 + 中值平滑；边界样本可能落在相邻阶段。
7. **硬件验证边界**：本仓库的单元测试与端到端冒烟在离线开发机 **CPU** 上完成；
   4×L20 / 2×V100 的 CUDA + NCCL DDP 代码路径按标准 PyTorch 实现，启动脚本
   会按 `nvidia-smi` 自动限卡，但**完整 30/60 epoch 收敛训练需在对应 Ubuntu
   22.04 / 18.04 训练机上执行**，本机未跑真实 CUDA DDP 与收敛指标。

---

## 9. 引用

- S. Wisdom et al., *Unsupervised Sound Separation Using Mixture Invariant Training*, NeurIPS 2020.
- S. Wisdom et al., *Differentiable Consistency Constraints for Improved Deep Speech Enhancement*, ICASSP 2019.
- Google Research `sound-separation`（本工程参考其 MixIT / TDCN++ / mixture consistency 实现）。
