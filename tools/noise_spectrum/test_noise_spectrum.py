#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tools/noise_spectrum 的算法与出图自检（pytest，numpy/scipy 必需；matplotlib 可选）。

运行（项目根目录）：

    python3 -m pytest tools/noise_spectrum/test_noise_spectrum.py -v

覆盖内容：
  1. 报告校验值：NOISE_recording_4_ch0001 整段母带的 LAmax = 92.99 dB(A)、出现在 325.3 s 附近；
  2. 片段 wav（44100 Hz/16-bit）可由 CLI 分析并输出三张 PNG（文件名与后端约定一致）；
  3. 1/3 倍频程谱：31 个频带、同一信号的频带能量之和等于分析窗总声级；
  4. A 计权滤波器 1000 Hz 处增益归一化为 0 dB（偏差 < 0.1 dB）；
  5. 窄带谱频率分辨率 2 Hz（零填充后）且频率上限 10 kHz（默认口径）。
如测试机器没有对应 wav，相关用例自动 skip。
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from noise_spectrum_core import (  # noqa: E402
    CAL_OFFSET_DB, THIRD_OCTAVE_CENTERS, a_weight, a_weighting_sos,
    analyze_clip, narrowband_spectrum, read_wav, third_octave_spectrum,
)
from plot_noise_clip import FIGURE_FILES, process_file  # noqa: E402

PROJECT_ROOT = os.path.abspath(os.path.join(_HERE, '..', '..'))
CLIP_DIR = os.path.join(PROJECT_ROOT, 'backend', 'noise_clips')
MASTER_WAV = os.path.join(PROJECT_ROOT, '噪声wav转换文件', 'NOISE_recording_4_ch0001.wav')
CLIP_WAV = os.path.join(CLIP_DIR, 'recording_4_ch1', 'recording_4_ch1_seg0001.wav')


def test_master_lamax_matches_report():
    """报告校验值：recording_4 ch1 整段母带 LAmax = 92.99 dB(A)。"""
    if not os.path.exists(MASTER_WAV):
        pytest.skip('缺少母带 wav')
    a = analyze_clip(MASTER_WAV)
    assert abs(a.th.la_max - 92.99) < 0.05, f'LAmax={a.th.la_max:.2f}'
    assert 320.0 < a.lamax_time_s < 330.0, f'LAmax 时刻={a.lamax_time_s:.1f}s'
    assert a.th.la_min < a.th.la_max
    assert a.th.la_min < a.th.leq < a.th.la_max


def test_clip_analysis_and_figures(tmp_path):
    """片段 wav → 三张 PNG（文件名与 /spectra/noise/** 目录约定一致）。"""
    if not os.path.exists(CLIP_WAV):
        pytest.skip('缺少片段 wav（先运行 gen_noise_db.py）')
    a = analyze_clip(CLIP_WAV)
    assert a.wav.fs == 44100
    assert abs(a.wav.duration - 5.0) < 0.01
    assert len(a.th_oct_levels) == 31

    out_dir = str(tmp_path / 'fig')
    process_file(CLIP_WAV, out_dir, do_plot=True, overwrite=True)
    for name in FIGURE_FILES:
        p = os.path.join(out_dir, name)
        assert os.path.exists(p) and os.path.getsize(p) > 5000, p


def test_a_weighting_zero_db_at_1khz():
    """A 计权滤波器在 1000 Hz 处应归一化为 0 dB。"""
    fs = 44100
    n = fs  # 1 s
    t = np.arange(n) / fs
    x = np.sin(2.0 * np.pi * 1000.0 * t)
    y = a_weight(x, fs)
    # 去掉启动瞬态后比较有效值
    g = 20.0 * np.log10(np.std(y[n // 2:]) / np.std(x[n // 2:]))
    assert abs(g) < 0.1, f'1 kHz 增益={g:.3f} dB'
    # SOS 结构稳定：系数有限
    assert np.all(np.isfinite(a_weighting_sos(fs)))


def test_third_octave_energy_sums_to_overall():
    """1/3 倍频程各频带能量之和 == 谱总声级（Parseval 口径）。"""
    if not os.path.exists(CLIP_WAV):
        pytest.skip('缺少片段 wav')
    wav = read_wav(CLIP_WAV)
    at = a_weight(wav.samples, wav.fs)
    win = at[len(at) // 2 - wav.fs // 4: len(at) // 2 + wav.fs // 4]  # 0.5 s
    centers, levels = third_octave_spectrum(win, wav.fs)
    assert tuple(centers) == THIRD_OCTAVE_CENTERS
    overall = 10.0 * np.log10(np.sum(np.power(10.0, levels / 10.0)))
    # 与「未加窗 FFT 全频带均方」直接换算的一致性
    direct = 10.0 * np.log10(np.mean(win ** 2)) + CAL_OFFSET_DB
    assert abs(overall - direct) < 0.5, f'{overall:.2f} vs {direct:.2f}'


def test_narrowband_resolution_and_band():
    """窄带谱：频率分辨率 2 Hz（含零填充），默认上限 10 kHz。"""
    if not os.path.exists(CLIP_WAV):
        pytest.skip('缺少片段 wav')
    wav = read_wav(CLIP_WAV)
    at = a_weight(wav.samples, wav.fs)
    win = at[10000:10000 + wav.fs // 2]
    f, level = narrowband_spectrum(win, wav.fs, f_max=10000.0)
    df = float(np.median(np.diff(f)))
    assert abs(df - 2.0) < 0.01, f'df={df}'
    assert f[0] >= 10.0 and f[-1] <= 10000.0
    assert np.all(np.isfinite(level))
