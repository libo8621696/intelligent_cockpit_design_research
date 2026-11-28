# 噪声音频片段频谱分析出图脚本

以**一段噪声音频片段的 wav 文件**为输入，生成「驾驶舱噪声库」频谱分析页所需的三张图：

| 输出文件 | 内容（对应报告图 2/3/4） |
| --- | --- |
| `LAmax_with_time.png` | A 计权声压级时间历程图（LA(t)，标注 LAmax / LAmin / 0.5 s 分析窗） |
| `SPLA_at_LAmax_time.png` | LAmax 时刻的 1/3 倍频程 A 计权声压级谱（31 个标准频带） |
| `SPLA_narrowband.png` | LAmax 时刻的窄带（FFT）A 计权声压级谱（分辨率 2 Hz） |

## 文件

- `plot_noise_clip.py` —— **入口脚本**（单片段 / 单录音 / 全量批量）
- `noise_spectrum_core.py` —— 信号处理核心（numpy + scipy）
- `plot_noise_clip_pillow.py` —— 无 matplotlib 时的 Pillow 出图回退
- `test_noise_spectrum.py` —— pytest 自检

## 快速测试

```bash
cd <项目根>

# 单片段（最常用）
python3 tools/noise_spectrum/plot_noise_clip.py \
    backend/noise_clips/recording_4_ch1/recording_4_ch1_seg0001.wav -o /tmp/noise_plot_test

# 只算数值不出图
python3 tools/noise_spectrum/plot_noise_clip.py \
    backend/noise_clips/recording_4_ch1/recording_4_ch1_seg0001.wav --no-plot

# 给后端页面批量出图（输出到 backend/spectrum_plots/**，/spectra/noise/** 可访问）
python3 tools/noise_spectrum/plot_noise_clip.py --recording recording_4 --ch 1
python3 tools/noise_spectrum/plot_noise_clip.py --all

# 自检
python3 -m pytest tools/noise_spectrum/test_noise_spectrum.py -v
```

依赖：`numpy`、`scipy` 必需；`matplotlib` 可选（缺失时自动用 Pillow 出图；`--no-plot` 时两者都不需要）。

**纯内网 x86_64 / Ubuntu 22.04 / Python 3.11 离线安装**：使用本目录的 `requirements-offline.txt`，
在外网机按 `manylinux2014_x86_64 + cp311` 下载 wheel，再拷入内网 `pip install --no-index`。
完整命令见项目根 `README-update.md` **§8.8.8**；脚本用法与部署流程见 §8.8.5 / §8.8.6。
