# 结构化数据库说明

本目录的两份 JSON 由 `python -m noise_sep.build_database` 从**仓库根的
`backend/` 数据**自动构建，训练/分离/推理代码开箱即用。

| 文件 | 形式 | 用途 |
|---|---|---|
| `flight_noise_metadata.json` | **对象列表**（List of Objects） | 严格符合 docx 示例：每条 13 个键，顺序固定 |
| `noise_database.json` | 富数据库（顶层元数据 + `records`） | 训练/分离/审计使用，保留录音、时刻、双通道 Leq、N1/N2、音频路径等溯源字段 |
| `schema.json` | JSON Schema | 严格列表的机器可校验定义 |

## 1. 权威数据源（与根文件夹严格一致）

```
<仓库根>/backend/cockpit.db                  # SQLite
  ├─ noise_library_recording                  # 录音 → 飞行阶段、对齐时间窗
  └─ noise_library_row                        # 逐 5 s 的 18 列噪声/飞行参数
<仓库根>/backend/noise_clips/                 # 音频
  └─ recording_X_ch{1,2}/recording_X_ch{1,2}_segNNNN.wav
<仓库根>/*.md                                 # 仅用于补充 SQLite 未存的 N2
```

`noise_library_row` 的 18 列包括：双通道 LAeq / LApeak、ch1/ch2 音频 URL、
左/右发 N1、俯仰、滚转、CAS、TAS、Mach、SAT、TAT、气压高度、绝对高度。
`noise_clips` 片段为 **16 bit / 44.1 kHz / 单声道 / 5.0 s**；训练时按
0.5 m 双麦配对，重采样到 65.536 kHz 并拼成 `(2, 327680)` 双通道波形。

## 2. 严格记录格式（docx 要求）

```json
[
  {
    "file_path": "./backend/noise_clips/recording_4_ch1/recording_4_ch1_seg0001.wav",
    "leq": 77.77,
    "N1": 76.6,
    "N2": 98.5,
    "pitch": 3.0,
    "roll": 15.6,
    "ias": 261.1,
    "tas": 396.1,
    "mach": 0.7,
    "sat": -32.3,
    "tat": -11.6,
    "hp": 27004.0,
    "alt": 27478.0,
    "stage_idx": 2
  }
]
```

- `file_path` 为 ch1 片段；富数据库额外提供 `ch2_path`（ch2 片段）；
- 12 个参数全部为有限数值，**不允许 NaN/null**；
- `stage_idx` 取 0–3，对应 `ground / takeoff_climb / cruise / descent_approach`。

## 3. 构建口径

| 参数 | 来源 | 单位 |
|---|---|---|
| `leq` | `noise_library_row.laeq_ch1/ch2` 的能量平均 `10·log10((10^(L1/10)+10^(L2/10))/2)` | dB(A) |
| `N1` | `noise_library_row.n1_l/n1_r` 均值 | %N1 |
| `N2` | SQLite 无此列 → 从仓库根 Markdown 关联表按 `(recording, time_label)` 补入 `N2_L/N2_R` 均值；缺失时退化为 `N2=N1` 代理 | %N2 |
| `pitch` / `roll` | `noise_library_row.pitch / roll` | deg |
| `ias` / `tas` / `mach` | `noise_library_row.cas / tas / mach` | kt / kt / — |
| `sat` / `tat` | `noise_library_row.sat / tat` | °C |
| `hp` / `alt` | `noise_library_row.pressure_alt / abs_alt` | ft |
| 高度率 | 相邻 5 s `abs_alt` 差分 `Δalt/5×60` | ft/min |
| `stage_idx` | 高度、空速、高度率、N1 的物理规则 + 5 s 中值平滑 | — |

每条富记录写入 `n2_source`（`markdown_supplement` / `proxy_from_n1`）、
`source_clip_url_ch1/ch2`（后端 `/audio/noise/...` URL）、
`source_sample_rate=44100`、`source_bit_depth=16` 与 `source_num_channels=1`，
便于与后端数据逐条对账。

## 4. 数据规模与已知边界

- 20 段驾驶舱录音（`recording_4` … `recording_23`），共 **2 376** 条 5 s 记录；
- 其中 **2 356** 条有完整 ch1/ch2 片段；每段录音最后一行（`seg0120`，
  `recording_23` 为 `seg0096`）没有片段，标记 `audio_exists=false /
  excluded=true`，训练自动跳过；
- 关联表**没有相对湿度传感器**。富数据库写入的 `humidity` 是随高度/温度
  变化的**物理代理**，标注 `humidity_source="proxy_from_altitude"`；该字段
  不属于 12 维网络输入，不会污染模型。

## 5. 重新构建

```bash
cd noise_separation/noise_separation     # 含 noise_sep/ configs/ scripts/
python -m noise_sep.build_database       # 默认读 ../../backend/cockpit.db + noise_clips
python -m noise_sep.build_database --help
```

构建过程会用 `allow_nan=False` 写盘，并在写盘前执行键集合、数值有限性、
`stage_idx` 范围校验；`build_report` 中记录记录数、可用音频数、各阶段计数、
N2 来源计数与数据源绝对路径。

部署位置不是「仓库根/backend」时，可用 `NOISE_SEP_DATA_ROOT=/path/to/repo`
显式指定数据根。
