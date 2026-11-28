# Intelligent Cockpit Design Research

### 民用飞机智能驾驶舱交互设计工具与噪声研究平台

[![Java](https://img.shields.io/badge/Java-8-orange.svg)](https://openjdk.org/) [![Spring Boot](https://img.shields.io/badge/Spring%20Boot-2.7.18-green.svg)](https://spring.io/) [![Vue](https://img.shields.io/badge/Vue-3.4-brightgreen.svg)](https://vuejs.org/) [![Python](https://img.shields.io/badge/Python-%E2%89%A53.9-blue.svg)](https://www.python.org/) [![PyTorch](https://img.shields.io/badge/PyTorch-%E2%89%A52.1-red.svg)](https://pytorch.org/) [![License](https://img.shields.io/badge/license-Research--Use-lightgrey.svg)](#12-data-availability--ethics)

---

> **Abstract (EN)** — This repository presents an integrated research platform for the interaction design of civil aircraft intelligent cockpits. It combines a full-stack verification toolchain (Vue 3 / Spring Boot / SQLite) for multi-modal interaction modelling, conflict detection, constraint verification, speech–visual channel allocation consistency (Cohen's κ), and cockpit noise-library management, with a self-supervised acoustic pipeline (**MC-MixIT**) that separates multi-source mechanical noise without clean-source ground truth and synthesises flight-parameter-conditioned noise via a lightweight parametric model. A text-conditioned generator further maps a natural-language scenario description to waveform, spectrogram, and 1/3-octave band energy in a single ONNX graph. All quantitative results are derived from a 2,376-record flight-noise database paired with dual-channel 5 s recordings. The platform is designed for reproducibility: schema, seed data, method implementation, unit tests, and offline inference runtime are published; large audio/image/model assets are distributed separately (see [Data Availability](#12-data-availability--ethics)).

> **摘要（中文）** — 本仓库是面向民用飞机智能驾驶舱交互设计的集成研究平台。平台将一套前后端分离的验证工具链（Vue 3 / Spring Boot / SQLite）与自监督声学研究流水线（**MC-MixIT**）相结合：前者覆盖多模态交互逻辑建模、冲突检测与消解、整体交互约束验证、语音—视觉通道分配一致性（Cohen's κ）评估以及驾驶舱噪声库管理；后者在**无需纯净源标签**的条件下实现多源机械噪声分离，并以轻量参数化模型完成飞行参数驱动的噪声合成。文本条件生成模块进一步将自然语言场景描述映射为单张 ONNX 图内的波形、频谱与 1/3 倍频程能量。全部定量结果基于 2,376 条飞行噪声记录与配套双通道 5 秒片段。仓库以可复现为目标，公开数据模式、种子数据、方法实现、单元测试与离线推理运行时；大体积音频／图像／模型资产按[数据可用性](#12-data-availability--ethics)说明另行分发。

---

## 1. 研究背景与问题定义 · Background & Motivation

新一代民用飞机驾驶舱正从"仪表—操纵"范式转向以语音、触控、感知等多通道协同为特征的智能交互系统。这一转变带来三个尚未被充分解决的研究问题：

1. **交互逻辑的可验证性**。飞行场景、飞行阶段与人机功能分配之间缺乏统一的建模与自动验证手段，导致设计缺陷往往推迟到适航符合性验证阶段才暴露。
2. **通道分配的一致性**。同一任务由语音还是视觉通道承担，不同设计者之间的判定可能不一致；需要一种可度量的一致性指标及其与研制保证等级（DAL）的映射关系。
3. **噪声约束下的语音可用性**。驾驶舱是典型的强噪声、多声源环境；在没有纯净源录音的现实试飞条件下，难以获得可用于语音识别性能评估的分源噪声数据。

本平台针对上述问题给出一个**端到端可运行**的研究载体：从飞行参数与噪声数据出发，经过自监督分源、参数化合成、通道一致性评估，最终在一个 Web 工作台中呈现可审计的验证结果。

> 本工作对应关键技术攻关任务 **KT2006005**（2024-12 至 2030-12，TRL3 → TRL6）中的交互设计工具链与噪声库方向；相关技术指标包括"通道分配场景覆盖率 100%"与"一致性评估 κ ≥ 0.8"。

---

## 2. 研究贡献 · Contributions

| # | 贡献 | 对应实现 |
|---:|---|---|
| C1 | 提出**MC-MixIT** 自监督分离框架：逐样本最优两源划分 + 0.5 m 双麦空间协方差（SCM）一致性约束 + 时域混合一致性投影，**全程不需要纯净源 ground truth** | [`noise_sep/losses.py`](noise_separation/noise_separation/noise_sep/losses.py) · [`noise_sep/networks.py`](noise_separation/noise_separation/noise_sep/networks.py) |
| C2 | 以气动／发动机／环控三类**频域物理先验 + 匈牙利匹配**解决 MixIT 输出置换不确定问题，全库只求一次置换，保证物理源与输出通道稳定对应 | [`noise_sep/physics.py`](noise_separation/noise_separation/noise_sep/physics.py) |
| C3 | 设计 **12 维飞行参数 + 4 维阶段 One-Hot → 轻量 MLP → 谱模板／时域调制／分路 Leq** 的参数化合成器（1.18 M 参数，约 4.7 MB），并修正共相干叠加导致的 4–5 dB 电平虚高 | [`noise_sep/networks.py`](noise_separation/noise_separation/noise_sep/networks.py) · [`noise_sep/infer.py`](noise_separation/noise_separation/noise_sep/infer.py) |
| C4 | 构建**文本→音频+频谱+1/3 倍频程**的单张 ONNX 计算图，含图内数值槽解码与图内声学渲染，配合纯标准库 Python 推理服务实现零依赖内网部署 | [`noise_sep/text_to_audio.py`](noise_separation/noise_separation/noise_sep/text_to_audio.py) · [`runtime/text_noise_server.py`](noise_separation/noise_separation/runtime/text_noise_server.py) |
| C5 | 实现面向适航验证的 **Web 工具链**：六个分析模块 + 噪声库模块，覆盖建模、检测、验证、语音／视觉通道评分与频谱回放 | [`frontend/src/views`](frontend/src/views) · [`backend/src/main/java/com/cockpit/controller`](backend/src/main/java/com/cockpit/controller) |

---

## 3. 方法学 · Methodology

详细推导见 [`noise_separation/noise_separation/README.md`](noise_separation/noise_separation/README.md)（方法学附录，含完整符号定义与代码定位）。

### 3.1 MC-MixIT：无标签条件下的分离目标

从数据集随机取两个混合片段 $m_1, m_2$，在时域相加得到"混合物的混合物"（Mixture of Mixtures, MoM）：$\mathrm{MoM}=m_1+m_2$。网络输出 $S=3$ 路双通道源 $\hat{s}_1,\hat{s}_2,\hat{s}_3$，穷举三种两源划分 $P=\{(0,1),(0,2),(1,2)\}$，**逐样本**取重构误差最小的划分作为伪标签：

$$
\mathcal{L}_{\mathrm{time}}=\min_{C\in P}\sum_{k}\frac{\|\hat{v}_k-m_k\|^2}{2T},\qquad
\hat{v}_k=\sum_{j\in C_k}\hat{s}_j
$$

逐样本取 $\min$ 是 MixIT 的关键——整批共用一个划分会使多数样本获得次优伪标签。总损失：

$$
\mathcal{L}=\lambda_{\mathrm{time}}\mathcal{L}_{\mathrm{time}}+\lambda_{\mathrm{snr}}\mathcal{L}_{\mathrm{snr}}+\lambda_{\mathrm{scm}}\mathcal{L}_{\mathrm{scm}}+\lambda_{\mathrm{div}}\mathcal{L}_{\mathrm{div}}
$$

其中 $\mathcal{L}_{\mathrm{snr}}=10\log_{10}(10^{-30/10}E_{\mathrm{ref}}+E_{\mathrm{err}})$ 抑制高能片段主导，$\mathcal{L}_{\mathrm{div}}$ 压住"一个源拆成两个高度相关分量"的退化解。

### 3.2 双麦空间一致性约束

对双通道 STFT $X_c(f,t)$ 计算交叉谱签名 $\mathrm{SCM}(f)=\mathrm{mean}_t\,|X_0(f,t)\cdot\overline{X_1(f,t)}|$。0.5 m 阵元间距在 340 m·s⁻¹ 声速下对应约 1.47 ms，即 65 536 Hz 采样率下最多 96 个采样点的确定性相位差；约束两侧 SCM 形状一致即可区分三路源的空间位置。两侧各自按平均能量归一，使该约束成为 O(1) 无量纲量，$\lambda_{\mathrm{scm}}=0.2$ 因而具有稳定物理意义。

### 3.3 物理先验对齐与 LAeq 能量守恒分解

| 物理源 | 频域判据 |
|---|---|
| 气动摩擦 | 2–12 kHz 能量占比最高 + 高频谱平坦 + 低频占比低 |
| 发动机 | 50–600 Hz 离散谱线尖锐度最高（叶片通过频率 BPF 谐波） |
| 环控空调 | <150 Hz 能量占比最高 + 低频短时平稳 |

对齐后按能量守恒将总 LAeq 分解为分路声压级：$\mathrm{LAeq}_j=10\log_{10}\!\big((E_j/\sum E)\cdot10^{\mathrm{LAeq}_{\mathrm{total}}/10}\big)$，结果回写数据库并生成合成器标签。

### 3.4 参数化合成与文本条件生成

合成器输入 16 维（12 维飞行参数 z-score 归一 + 4 维阶段 One-Hot），输出谱模板 $[3,2,1025]$、时域调制 $[3,2,641]$ 与三路 $\mathrm{Leq}[3]$；推理时以**互相独立**的随机相位配幅度谱做 iSTFT——共用相位会使混合 Leq 虚高 4–5 dB。文本条件模型 `TextToAudioModel` 则在单张图内完成数值槽解码与声学渲染，输出音频 $[B,2,327680]$、声谱图、31 频带 1/3 倍频程谱及各阶段/参数预测。

### 3.5 Kappa 通道分配一致性

语音／视觉通道分配工具对每条任务场景给出 0/1/2 适用性评分（视觉评分、语音评分、简短依据、任务类型、逻辑叶节点、证据），证据引用 C919-FCOM。评分结果支持 Cohen's $\kappa$ 一致性统计，并以 κ ≥ 0.8 作为工具目标指标。

---

## 4. 系统架构 · System Architecture

```mermaid
flowchart TB
    subgraph FE["前端 · Vue 3 + Vite (:5173)"]
        UI["交互设计工作台<br/>模块 1–6 / 噪声库 / 频谱 / 文本噪声"]
        SC["场景评分面板<br/>(xlsx 导入 · κ 一致性 · 导出)"]
    end

    subgraph BE["后端 · Spring Boot 2.7 (:8081)"]
        REST["REST Controllers<br/>12 个控制器 / 统一响应 R&lt;T&gt;"]
        LLM["LlmService<br/>OpenAI 兼容 Chat Completions"]
        DB[("SQLite cockpit.db<br/>schema.sql + seed SQL")]
        STATIC["静态挂载<br/>/audio/noise · /spectra/noise"]
    end

    subgraph PY["声学研究 · Python / PyTorch"]
        SEP["MC-MixIT 分离<br/>TDCN++ 多通道网络"]
        SYNTH["参数化合成器<br/>1.18M MLP"]
        ONNX["ONNX 静态图<br/>text → audio + spectrum"]
        RT["零依赖推理服务 (:8001)"]
    end

    UI --> REST
    SC --> REST
    REST --> DB
    REST --> LLM
    REST --> STATIC
    REST -->|"textNoise 反向代理"| RT
    RT --> ONNX
    SEP -->|"分离标签"| SYNTH
    SYNTH --> ONNX
```

**关键设计取舍**：

- 后端为纯 REST 服务，无服务端页面；数据库以 `schema.sql` + `data.sql` 在建表时自动初始化，便于一次性复现。
- 前端图表使用自定义 SVG/CSS 而非第三方图表库，降低离线部署依赖面。
- 文本噪声链路采用三段式反向代理（浏览器 → Java:8081 → Python:8001），避免向外暴露推理端口。
- 内网/离线场景下 `start-all.sh` 在 60 s 内检测 npm 可用性，失败则回退到零依赖 `serve-dist.mjs` 静态服务器。

---

## 5. 研究模块 · Research Modules

| 模块 | 路由 | 研究职责 | 主要 API |
|---|---|---|---|
| 仪表盘 | `/` | 项目与核心指标概览 | `GET /api/dashboard` |
| M1 多模态交互逻辑建模 | `/project/:id/module1` | 飞行场景 → 语音/触控/感知指令映射；11 个飞行阶段的 HMI 功能分配（A24C23） | `/api/module1/{scenarios,command-mappings,interaction-logics,timeline,report}` |
| M2 冲突检测与消解 | `/project/:id/module2` | 静态扫描 + 运行时动态监控，冲突事件与消解策略可视化 | `/api/module2/{issues,events,stats}` |
| M3 整体交互约束验证 | `/project/:id/module3` | 安全/时序/工作负荷约束建模，驱动数字人执行任务并检测违规 | `/api/module3/{constraint-models,tasks,violations}` |
| M4 语音交互约束分析 | `/project/:id/module4` | 加载噪声库、驱动 ASR 模型、输出 SNR–WER 性能曲线 | `/api/module4/{noises,asr-models,snr-wer,eval-progress}` |
| M5 感知交互约束分析 | `/project/:id/module5` | 候选模型六维雷达对比（精度/延迟/功耗等）与批次准确率 | `/api/module5/{candidates,datasets,radar,batch-accuracy}` |
| M6 通道分配一致性 | `/project/:id/module6` | 逐行 0/1/2 评分、批量生成、κ 一致性、Excel 导出 | `/api/scoring`, `/api/scoring/{batch,generate,generate/batch}` |
| M7 驾驶舱噪声库 | `/project/:id/moduleNoise` | 2,376 条噪声记录分页检索、5 s 音频跨页回放、三张频谱图 | 纯前端静态数据 + 静态资源挂载 |

> **职责边界**：M1 仅负责逻辑建模与人机功能分配；冲突检测与消解算法集中在 M2，避免模块间功能重叠。

---

## 6. 数据与评测 · Data & Evaluation

### 6.1 数据规模

| 项目 | 数值 | 口径 |
|---|---:|---|
| 噪声库记录 | 2,376 | `flight_noise_metadata.json` / `noise_library_data.sql` |
| 可用双通道 5 s 片段 | 2,356 | 20 段录音 × 120 段 × 2 通道 = 4,800 原始片段；20 条尾段未落盘并标记 `excluded=true` |
| 频谱图 | 14,136 | 每片段 3 张（A 计权时间历程 / 1/3 倍频程 / 窄带 FFT） |
| 网络输入 | 12 + 4 维 | 飞行参数 z-score + 阶段 One-Hot |
| 采样格式 | 16 bit / 44.1 kHz → 24 bit / 65 536 Hz / 2 ch | 训练时重采样 |
| 标定常数 | 112.82 dB | A 计权标定偏移 |

### 6.2 信号分析实现

[`tools/noise_spectrum/`](tools/noise_spectrum/) 提供可独立运行的频谱分析核心：A 计权 SOS 滤波、时间历程与 LAmax（0.5 s 分析窗）、31 频带 1/3 倍频程谱、2 Hz 分辨率窄带 FFT。示例结果：`LAmax = 80.31 dB(A) @ 2.826 s`，`Leq = 77.97 dB(A)`。示意图随仓库发布（`A计权声压级时间历程示意图.png` 等三张）。

### 6.3 验证边界（诚实声明）

- 无纯净源录音，因此**不能用 SI-SNR 直接评估分离质量**；当前采用物理一致性（SCM 形状、分路 Leq 守恒、三类频域先验）做可审计的间接校验。
- 单元测试与端到端冒烟在 CPU 上完成；4×L20 / 2×V100 的 CUDA + NCCL DDP 代码路径按标准 PyTorch 实现，但**完整收敛训练未在发布环境中复现**。
- 湿度为高度/温度的**物理代理值**（试飞数据无湿度传感器），不进入 12 维网络输入。
- ONNX/INT8 导出代码路径完整，量化耗时与精度需在有 `onnx`/`onnxruntime` 的构建机上实测。

---

## 7. 快速开始与可复现性 · Quick Start

### 7.1 环境要求

| 组件 | 版本 |
|---|---|
| JDK | 8+ |
| Maven | 3.6+（仓库含 `mvnw` 包装器） |
| Node.js / npm | 18+ / 9+ |
| Python | ≥ 3.9（建议 3.10）；PyTorch ≥ 2.1 |

### 7.2 启动 Web 平台

```bash
# 1) 配置大模型凭据（仅 M6 批量生成需要；不配置时其余模块正常工作）
export LLM_API_KEY="<your-api-key>"
export LLM_BASE_URL="http://127.0.0.1:8000/v1"   # 任意 OpenAI 兼容端点
export LLM_MODEL="your-model-name"

# 2) 后端：8081，首次启动自动建表并写入种子数据
cd backend && ./mvnw clean package -DskipTests
java -jar target/cockpit-backend-1.0.0.jar --server.port=8081

# 3) 前端：5173（另开终端）
cd frontend
npm install
npm run dev
```

访问 `http://localhost:5173`；后端状态 `http://localhost:8081/`，数据库结构 `http://localhost:8081/api/db-info`。若需连接非本机后端，设置 `VITE_BACKEND_ORIGIN=http://<host>:8081`。

### 7.3 复现声学研究

```bash
cd noise_separation/noise_separation

# 单元测试（数据库 / 数据集 / 网络与损失 / 合成推理 / 文本管线）
python -m pytest tests -q

# CPU 端到端冒烟，约 2–4 分钟，含 40 条真实片段分离
bash scripts/smoke_test.sh

# 完整八阶段流水线（自动识别 L20 / V100 并限制卡数）
bash scripts/run_pipeline.sh configs/default.yaml

# ONNX 导出 + INT8 动态量化
python scripts/export_onnx.py --config configs/default.yaml --quantize

# 零依赖文本噪声推理服务（:8001）
python runtime/text_noise_server.py
```

### 7.4 频谱分析工具

```bash
python3 -m pytest tools/noise_spectrum/test_noise_spectrum.py -v
python3 tools/noise_spectrum/plot_noise_clip.py <clip.wav> -o /tmp/noise_plot_test
```

---

## 8. 仓库结构 · Repository Layout

```text
.
├── README.md                       # 本文档
├── CITATION.cff                    # 机器可读引用元数据
├── .env.example                    # 环境变量模板（不含真实凭据）
├── backend/                        # Spring Boot 后端 · REST API / SQLite / 噪声种子
│   └── src/main/resources/db/      #   schema.sql、data.sql、noise_library_data.sql
├── frontend/                       # Vue 3 前端 · 七个模块工作台
│   ├── src/views/                  #   模块页面（M1–M6、噪声库、频谱、文本噪声）
│   └── serve-dist.mjs              #   零依赖离线静态服务器
├── noise_separation/               # 自监督分离与参数化合成研究代码
│   └── noise_separation/
│       ├── README.md               #   方法学附录（完整推导）
│       ├── noise_sep/              #   MC-MixIT / TDCN++ / 物理对齐 / ONNX 导出
│       ├── configs/                #   生产与冒烟配置
│       ├── runtime/                #   零依赖推理服务
│       ├── scripts/                #   训练、量化、离线打包脚本
│       └── tests/                  #   pytest 测试集
├── tools/noise_spectrum/           # A 计权 / 1/3 倍频程 / 窄带 FFT 出图工具
├── deploy/                         # 内外网构建与部署辅助脚本
├── figma_original/                 # 原始设计稿 React 参考实现与归属说明
├── skills/                         # 全栈 cockpit 生成器 Skill 定义
└── 发动机转速*.md                    # 飞参—声压级关联大表（研究原始数据）
```

> 大体积音频、频谱图、模型权重与离线 wheel 未纳入版本控制，详见 [Data Availability](#12-data-availability--ethics)。

---

## 9. 配置 · Configuration

| 变量 | 用途 | 默认值 |
|---|---|---|
| `LLM_API_KEY` | OpenAI 兼容网关凭据（**必填**，无内置默认值） | — |
| `LLM_BASE_URL` | Chat Completions 端点前缀 | `http://127.0.0.1:8000/v1` |
| `LLM_MODEL` | 生成评分所用模型 | `DeepSeek-V4-Flash-0731` |
| `LLM_MAX_TOKENS` | 单次生成 token 预算（不足时自动翻倍重试） | `8192` |
| `VITE_BACKEND_ORIGIN` | 前端代理的后端地址 | `http://127.0.0.1:8081` |

复制 [`.env.example`](.env.example) 后填写本地值；**请勿提交任何真实密钥**。后端启动脚本在未设置 `LLM_API_KEY` 时会直接报错退出。

---

## 10. 已知限制 · Limitations

1. 无纯净源 ground truth，分离质量依赖物理一致性间接校验；获得地面单源录音后可在 `extract.py` 后接入标准 SI-SDR 评估。
2. 合成器输出为准平稳幅度包络，不重建起落架收放等瞬态事件；如需瞬态可扩展为条件扩散／流匹配模型。
3. 飞行阶段标签由高度/空速/高度率/N1 规则与中值平滑推断，边界样本可能落入相邻阶段。
4. 离线构建环境未安装 `onnx`/`onnxruntime`，ONNX/INT8 路径仅完成代码级验证。
5. 完整收敛训练需在目标 GPU 训练机上执行，本仓库不包含预训练权重。

---

## 11. 引用与参考文献 · Citation

如使用本仓库的方法或数据，请引用：

```bibtex
@software{intelligent_cockpit_design_research,
  title  = {Intelligent Cockpit Design Research: Multi-modal Interaction Verification and Self-supervised Cockpit Noise Modelling},
  author = {Li, Bo},
  year   = {2026},
  url    = {https://github.com/libo8621696/intelligent_cockpit_design_research},
  note   = {Research codebase; accessed via GitHub}
}
```

机器可读版本见 [`CITATION.cff`](CITATION.cff)。

**理论基础**

1. S. Wisdom et al., *Unsupervised Sound Separation Using Mixture Invariant Training*, NeurIPS 2020.
2. S. Wisdom et al., *Differentiable Consistency Constraints for Improved Deep Speech Enhancement*, ICASSP 2019.
3. Google Research, `sound-separation` — MixIT / TDCN++ / mixture consistency 参考实现。

**相关技术报告**（内部资料，未随本仓库公开）：《智能驾驶舱交互设计工具鉴定技术研究》《驾驶舱噪声频谱分析与飞行参数对齐分析报告》《0920v6 版软件内网部署架构设计》。

---

## 12. Data Availability & Ethics

**公开范围**：源码、数据库模式与种子 SQL、2,376 条记录的元数据 JSON、频谱分析工具、方法学文档与单元测试。

**未公开资产**：

- `backend/noise_clips/` 下 4,712 个 5 s WAV（约 2.0 GB）与 `backend/spectrum_plots/` 下 14,136 张 PNG（约 360 MB）；
- `noise_separation/**/runs/` 下的模型权重与 ONNX 图、`dist/` 下的离线部署包、`wheels/` 下的 cp311 离线依赖；
- 含员工工号、内部网络拓扑与未脱密结论的 Word 报告与运维日志。

**复现途径**：音频与频谱图可按 `tools/noise_spectrum/plot_noise_clip.py --all` 从原始录音重建；元数据 JSON 与 SQL 种子已可支撑数据集/损失/推理单元测试与 CPU 冒烟。需要完整数据资产用于非商业学术研究者，请通过仓库 Issue 联系维护者并说明用途与数据合规承诺。

**伦理与合规**：本仓库不含任何真实密钥、口令或个人身份信息；所有内部主机名、IP 与账号均已替换为占位符。使用者应自行确认所接入大模型网关的授权范围，并遵守适航/保密相关管理规定。

---

## 13. 路线图 · Roadmap

- [ ] 发布可复现的最小音频样本集（每类源 10 段）与对应频谱图
- [ ] 补充 κ 统计量的完整推导与 DAL 阈值映射的开放版本
- [ ] 在目标 GPU 训练机上补齐 30/60 epoch 收敛曲线与 SI-SDR（若获得单源参考）
- [ ] 增加瞬态建模的条件扩散/流匹配基线
- [ ] 提供 Docker Compose 一键复现环境

---

## 14. 致谢 · Acknowledgements

感谢参与试飞数据采集、飞行参数勘正与驾驶舱交互设计评审的全体工程人员；感谢 Google Research 开源 `sound-separation` 参考实现，以及 MixIT 系列工作为本研究的自监督分离方法提供的理论基础。

---

*本仓库以研究可复现性为首要目标。若发现数据口径或方法描述的不一致，欢迎提交 Issue 或 Pull Request。*
