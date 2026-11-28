#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""驾驶舱噪声音频片段频谱图生成脚本（三张图，与报告口径一致）。

输入：**一段噪声音频片段的 wav 文件**
（推荐使用后端已切分好的片段：backend/noise_clips/recording_X_chY/recording_X_chY_segNNNN.wav；
也支持直接传入 噪声wav转换文件/NOISE_recording_X_ch000Y.wav 整段母带做验证）。

输出（与《驾驶舱噪声频谱分析与飞行参数对齐分析报告-20260923.docx》图 2/3/4 对应）：
  1. <前缀>_LAmax_with_time.png
       A 计权声压级时间历程图：横轴时间（s），纵轴 dB(A)，蓝线 LA(t)，
       红点标注 LAmax（数值 + 时刻），灰线标注 LAmin，虚线框标出
       LAmax 时刻截取的 0.5 s 频谱分析窗。
  2. <前缀>_SPLA_at_LAmax_time.png
       LAmax 时刻的 1/3 倍频程 A 计权声压级谱：横轴频率（对数，20 Hz~20 kHz），
       纵轴 dB，蓝色带圆点曲线，31 个标准频带。
  3. <前缀>_SPLA_narrowband.png
       LAmax 时刻的窄带（FFT）A 计权声压级谱：横轴频率（对数，20~10000 Hz），
       纵轴 dB，橙色曲线，频率分辨率 2 Hz。

用法（在项目根目录执行）：
  # ① 单片段测试（最常用）：生成三张图并打印 LAmax / Leq 等数值
  python3 tools/noise_spectrum/plot_noise_clip.py \
      backend/noise_clips/recording_4_ch1/recording_4_ch1_seg0001.wav -o /tmp/plots

  # ② 只打印数值、不出图（无 matplotlib 的机器也能跑，用于核对算法）
  python3 tools/noise_spectrum/plot_noise_clip.py \
      backend/noise_clips/recording_4_ch1/recording_4_ch1_seg0001.wav --no-plot

  # ③ 整段母带校验：recording_4 ch1 的 LAmax 应为 92.99 dB(A)（与报告一致）
  python3 tools/noise_spectrum/plot_noise_clip.py \
      噪声wav转换文件/NOISE_recording_4_ch0001.wav -o /tmp/plots_master

  # ④ 为目标录音批量生成全部片段的三张图（后端 /spectra/noise/** 静态目录）
  python3 tools/noise_spectrum/plot_noise_clip.py --recording recording_4 --ch 1

  # ⑤ 生成全部 20 段录音 × 2 通道 × 全部片段的图（约 4712 组；耗时较长，支持断点续跑）
  python3 tools/noise_spectrum/plot_noise_clip.py --all

  # ⑥ 已生成图的片段可 --overwrite 强制重算

依赖：numpy + scipy（必需，算法核心）；matplotlib（仅出图时需要，--no-plot 不需要）。
"""
from __future__ import annotations

import argparse
import os
import sys
from typing import Iterable, List, Optional

# 允许以 `python3 tools/noise_spectrum/plot_noise_clip.py` 直接运行
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from noise_spectrum_core import (  # noqa: E402
    CAL_OFFSET_DB, THIRD_OCTAVE_CENTERS, ClipAnalysis, analyze_clip, summary_dict,
)

# 项目根 = tools/noise_spectrum 的上两级
PROJECT_ROOT = os.path.abspath(os.path.join(_HERE, '..', '..'))
DEFAULT_CLIP_ROOT = os.path.join(PROJECT_ROOT, 'backend', 'noise_clips')
DEFAULT_OUT_ROOT = os.path.join(PROJECT_ROOT, 'backend', 'spectrum_plots')

# 三张图的文件名（后端 /spectra/noise/** 按此命名提供，前端新页面直接引用）
FIG_TIME = 'LAmax_with_time.png'
FIG_THIRD_OCTAVE = 'SPLA_at_LAmax_time.png'
FIG_NARROWBAND = 'SPLA_narrowband.png'
FIGURE_FILES = (FIG_TIME, FIG_THIRD_OCTAVE, FIG_NARROWBAND)

# 中文标签（matplotlib 缺少中文字体时自动回退英文，见 _setup_fonts）
ZH = {
    'A计权声压级时间历程': 'A计权声压级时间历程',
    '时间': '时间 (s)', '声压级': '声压级 (dB(A))',
    'LAmax': 'LAmax', 'LAmin': 'LAmin', '分析窗': 'LAmax 时刻 0.5 s 分析窗',
    '三分之一倍频程': 'LAmax 时刻的 1/3 倍频程 A 计权声压级谱',
    '窄带': 'LAmax 时刻的窄带 (FFT) A 计权声压级谱',
    '频率': '频率 (Hz)', '声压级dB': 'A 计权声压级 (dB)',
    '总声级': '总声级',
}


def _setup_fonts() -> bool:
    """尝试启用中文字体；找不到时返回 False（图内文字回退英文，避免方块字）。"""
    import matplotlib
    from matplotlib import font_manager
    candidates = [
        'Noto Sans CJK SC', 'Noto Sans SC', 'Source Han Sans SC', 'Source Han Sans CN',
        'WenQuanYi Zen Hei', 'WenQuanYi Micro Hei', 'Microsoft YaHei', 'SimHei',
        'PingFang SC', 'Heiti SC', 'STHeiti', 'Arial Unicode MS', 'Droid Sans Fallback',
        'AR PL UMing CN', 'AR PL UKai CN',
    ]
    available = {f.name for f in font_manager.fontManager.ttflist}
    for name in candidates:
        if name in available:
            matplotlib.rcParams['font.sans-serif'] = [name] + matplotlib.rcParams['font.sans-serif']
            matplotlib.rcParams['axes.unicode_minus'] = False
            return True
    matplotlib.rcParams['axes.unicode_minus'] = False
    return False


def _label(zh: str, en: str, has_cjk_font: bool) -> str:
    return zh if has_cjk_font else en


def plot_all(a: ClipAnalysis, out_dir: str, title_prefix: str = '',
             dpi: int = 150) -> List[str]:
    """为一组分析结果绘制三张图，返回生成的文件路径列表。

    优先使用 matplotlib；部署机若未安装 matplotlib（内网 aarch64 常见），
    自动回退到 plot_noise_clip_pillow.py（纯 Pillow，输出文件名/尺寸一致）。
    """
    try:
        import matplotlib  # noqa: F401
    except ModuleNotFoundError:
        from plot_noise_clip_pillow import plot_all_fallback
        print('  [info] 未检测到 matplotlib，改用 Pillow 出图（plot_noise_clip_pillow.py）')
        return plot_all_fallback(a, out_dir, title_prefix=title_prefix, dpi=dpi)

    return _plot_all_matplotlib(a, out_dir, title_prefix=title_prefix, dpi=dpi)


def _plot_all_matplotlib(a: ClipAnalysis, out_dir: str, title_prefix: str = '',
                         dpi: int = 150) -> List[str]:
    """matplotlib 出图实现（plot_all 的内部实现）。"""
    import matplotlib
    matplotlib.use('Agg')                    # 无显示环境（服务器/内网部署机）
    import matplotlib.pyplot as plt
    import numpy as np

    has_cjk = _setup_fonts()
    os.makedirs(out_dir, exist_ok=True)
    paths: List[str] = []

    t = a.th.t
    la = a.th.la
    win_lo = a.win_start_s
    win_hi = a.win_start_s + 0.5
    prefix = f'{title_prefix} ' if title_prefix else ''

    # ---------------- 图 1：A 计权声压级时间历程 ----------------
    fig, ax = plt.subplots(figsize=(9.12, 4.72))          # 1368×708 @150dpi，与示意图同比
    ax.plot(t, la, color='#1f4e79', lw=2.2, label='LA(t)')
    ax.axhline(a.th.la_min, color='#8c8c8c', lw=1.0, ls='--',
               label=f'{_label(ZH["LAmin"], "LAmin", has_cjk)} {a.th.la_min:.2f} dB(A)')
    # 0.5 s 分析窗（LAmax 时刻）
    ax.axvspan(win_lo, win_hi, color='#f4a261', alpha=0.22, lw=0)
    ax.axvline(win_lo, color='#e76f51', lw=1.0, ls=':')
    ax.axvline(win_hi, color='#e76f51', lw=1.0, ls=':')
    ax.plot([a.lamax_time_s], [a.th.la_max], 'o', ms=8, mfc='#d62828', mec='#ffffff', mew=1.2, zorder=5)
    ax.annotate(
        f'{_label(ZH["LAmax"], "LAmax", has_cjk)} = {a.th.la_max:.2f} dB(A)\n'
        f'{_label("时刻", "at", has_cjk)} {a.lamax_time_s:.2f} s',
        xy=(a.lamax_time_s, a.th.la_max),
        xytext=(-12, 14), textcoords='offset points', ha='right', va='bottom',
        fontsize=9, color='#d62828',
    )
    ax.annotate(
        f'{_label(ZH["分析窗"], "0.5 s spectrum window", has_cjk)}',
        xy=(win_lo, np.min(la)), xytext=(4, 4), textcoords='offset points',
        fontsize=8, color='#e76f51', va='bottom',
    )

    y_lo = float(np.floor(np.min(la) / 2.0) * 2.0)
    y_hi = float(np.ceil((a.th.la_max + 2.0) / 2.0) * 2.0)
    ax.set_ylim(y_lo, max(y_hi, y_lo + 4.0))
    ax.set_xlim(0.0, max(0.1, a.wav.duration))
    ax.set_xlabel(_label(ZH['时间'], 'Time (s)', has_cjk))
    ax.set_ylabel(_label(ZH['声压级'], 'Sound level (dB(A))', has_cjk))
    ax.set_title(f'{prefix}{_label(ZH["A计权声压级时间历程"], "A-weighted sound level vs time", has_cjk)}'
                 f'  ·  Leq = {a.th.leq:.2f} dB(A)', fontsize=12, fontweight='bold')
    ax.grid(True, ls='--', lw=0.6, alpha=0.55)
    ax.legend(loc='lower left', fontsize=8, framealpha=0.85)
    fig.tight_layout()
    p1 = os.path.join(out_dir, FIG_TIME)
    fig.savefig(p1, dpi=dpi)
    plt.close(fig)
    paths.append(p1)

    # ---------------- 图 2：LAmax 时刻 1/3 倍频程 A 计权声压级谱 ----------------
    fig, ax = plt.subplots(figsize=(9.04, 4.76))          # 1356×714 @150dpi
    fc = np.asarray(a.th_oct_centers)
    lv = np.asarray(a.th_oct_levels)
    ok = np.isfinite(lv)
    ax.plot(fc[ok], lv[ok], '-o', color='#1f4e79', lw=1.8, ms=4.5,
            mfc='#4a7fb5', mec='#1f4e79', label='1/3 octave')
    ax.plot([], [], ' ', label=f'{_label(ZH["总声级"], "Overall", has_cjk)} = {a.overall_level:.2f} dB(A)')
    ax.set_xscale('log')
    ax.set_xlim(20.0, 20000.0)
    ax.set_xticks([20, 31.5, 50, 80, 125, 200, 315, 500, 800, 1250, 2000, 3150, 5000, 8000, 12500, 20000])
    ax.set_xticklabels(['20', '31.5', '50', '80', '125', '200', '315', '500', '800', '1250', '2000',
                        '3150', '5000', '8000', '12500', '20000'], fontsize=8)
    ax.set_ylim(30.0, 110.0)
    ax.set_xlabel(_label(ZH['频率'], 'Frequency (Hz)', has_cjk))
    ax.set_ylabel(_label(ZH['声压级dB'], 'A-weighted SPL (dB)', has_cjk))
    ax.set_title(f'{prefix}{_label(ZH["三分之一倍频程"], "1/3-octave A-weighted spectrum at LAmax", has_cjk)}',
                 fontsize=12, fontweight='bold')
    ax.grid(True, which='major', ls='--', lw=0.6, alpha=0.55)
    ax.legend(loc='lower left', fontsize=8, framealpha=0.85)
    fig.tight_layout()
    p2 = os.path.join(out_dir, FIG_THIRD_OCTAVE)
    fig.savefig(p2, dpi=dpi)
    plt.close(fig)
    paths.append(p2)

    # ---------------- 图 3：LAmax 时刻窄带（FFT）A 计权声压级谱 ----------------
    fig, ax = plt.subplots(figsize=(9.11, 4.76))          # 1367×714 @150dpi
    f = np.asarray(a.nb_freqs)
    lb = np.asarray(a.nb_levels)
    ax.plot(f, lb, color='#e07000', lw=1.0, label='Narrowband (2 Hz)')
    i_pk = int(np.argmax(lb)) if len(lb) else 0
    if len(lb):
        ax.plot([f[i_pk]], [lb[i_pk]], 'o', ms=4, mfc='#b34700', mec='#ffffff', mew=0.8, zorder=5)
        ax.annotate(f'{f[i_pk]:.0f} Hz / {lb[i_pk]:.1f} dB',
                    xy=(f[i_pk], lb[i_pk]), xytext=(6, 6), textcoords='offset points',
                    fontsize=8, color='#b34700')
    ax.set_xscale('log')
    ax.set_xlim(20.0, 10000.0)
    ax.set_xticks([20, 50, 100, 200, 500, 1000, 2000, 5000, 10000])
    ax.set_xticklabels(['20', '50', '100', '200', '500', '1000', '2000', '5000', '10000'], fontsize=8)
    ax.set_xlabel(_label(ZH['频率'], 'Frequency (Hz)', has_cjk))
    ax.set_ylabel(_label(ZH['声压级dB'], 'A-weighted SPL (dB)', has_cjk))
    ax.set_title(f'{prefix}{_label(ZH["窄带"], "Narrowband (FFT) A-weighted spectrum at LAmax", has_cjk)}',
                 fontsize=12, fontweight='bold')
    ax.grid(True, which='major', ls='--', lw=0.6, alpha=0.55)
    ax.legend(loc='lower left', fontsize=8, framealpha=0.85)
    fig.tight_layout()
    p3 = os.path.join(out_dir, FIG_NARROWBAND)
    fig.savefig(p3, dpi=dpi)
    plt.close(fig)
    paths.append(p3)

    return paths


def _print_summary(a: ClipAnalysis) -> None:
    s = summary_dict(a)
    print(f'  file        : {s["file"]}')
    print(f'  fs / 时长   : {s["fs"]} Hz / {s["duration_s"]} s')
    print(f'  LAmax       : {s["LAmax"]:.2f} dB(A)  @ {s["LAmax_time_s"]:.3f} s')
    print(f'  LAmin / Leq : {s["LAmin"]:.2f} / {s["Leq"]:.2f} dB(A)')
    print(f'  频谱分析窗  : {s["spectrum_window_s"][0]:.3f} ~ {s["spectrum_window_s"][1]:.3f} s（0.5 s）')
    print(f'  1/3 倍频程总声级（LAmax 时刻）: {s["LAmax_overall_level"]:.2f} dB(A)')


def process_file(wav_path: str, out_dir: str, do_plot: bool = True,
                 overwrite: bool = False, dpi: int = 150,
                 title_prefix: str = '') -> bool:
    """分析一个片段并（可选）出图。返回是否成功。"""
    names = [os.path.join(out_dir, n) for n in FIGURE_FILES]
    if do_plot and not overwrite and all(os.path.exists(p) for p in names):
        print(f'[skip] 已存在三张图：{out_dir}')
        return True
    print(f'[analyze] {wav_path}')
    a = analyze_clip(wav_path)
    _print_summary(a)
    if do_plot:
        for p in plot_all(a, out_dir, title_prefix=title_prefix, dpi=dpi):
            print(f'  → {p}')
    return True


def _run_job(job):
    """批量模式的工作单元（模块级函数，multiprocessing 需要可 pickle）。

    job = ((wav 路径, 输出目录), (do_plot, overwrite, dpi))
    """
    (wav_path, out_dir), (do_plot, overwrite, dpi) = job
    try:
        process_file(wav_path, out_dir, do_plot=do_plot, overwrite=overwrite, dpi=dpi)
        return wav_path, None
    except Exception as e:                           # noqa: BLE001 — 单片段失败不中断批量
        return wav_path, e


def _iter_recordings(clip_root: str, recordings: Optional[Iterable[str]],                     chans: Iterable[int]) -> List[str]:
    """列出要处理的 wav：clip_root/recording_X_chY/recording_X_chY_segNNNN.wav。"""
    if not os.path.isdir(clip_root):
        raise SystemExit(f'片段目录不存在：{clip_root}')
    dirs = sorted(os.listdir(clip_root))
    wanted = set(recordings) if recordings else None
    out: List[str] = []
    for d in dirs:
        if not d.startswith('recording_') or '_ch' not in d:
            continue
        rec, ch = d.rsplit('_ch', 1)
        if wanted is not None and rec not in wanted:
            continue
        if int(ch) not in set(chans):
            continue
        for fn in sorted(os.listdir(os.path.join(clip_root, d))):
            if fn.endswith('.wav'):
                out.append(os.path.join(clip_root, d, fn))
    return out


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description='驾驶舱噪声音频片段频谱分析出图（A 计权时间历程 / LAmax 1/3 倍频程谱 / LAmax 窄带 FFT 谱）',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__)
    ap.add_argument('wav', nargs='?', help='单片段 wav 路径（与 --all/--recording 二选一）')
    ap.add_argument('-o', '--out-dir', help='输出目录（单文件默认与 wav 同目录下的 <文件名>_spectrum/）')
    ap.add_argument('--all', action='store_true', help='批量：处理 backend/noise_clips 下全部片段')
    ap.add_argument('--recording', action='append', metavar='recording_X',
                    help='批量：只处理指定录音（可重复），如 --recording recording_4')
    ap.add_argument('--ch', type=int, choices=(1, 2), action='append',
                    help='批量：只处理指定通道（可重复，默认 1 和 2）')
    ap.add_argument('--clip-root', default=DEFAULT_CLIP_ROOT, help='片段根目录（默认 backend/noise_clips）')
    ap.add_argument('--out-root', default=DEFAULT_OUT_ROOT,
                    help='批量输出根目录（默认 backend/spectrum_plots，与后端 /spectra/noise/** 对应）')
    ap.add_argument('--no-plot', action='store_true', help='只打印数值、不出图（无需 matplotlib）')
    ap.add_argument('--overwrite', action='store_true', help='已存在的图也重新生成')
    ap.add_argument('--dpi', type=int, default=150, help='出图分辨率（默认 150）')
    ap.add_argument('--jobs', type=int, default=0,
                    help='批量模式的并行进程数（默认 0 = 自动，最多 8；1 = 串行）')
    args = ap.parse_args(argv)

    chan = args.ch or [1, 2]

    # ---- 单文件模式 ----
    if args.wav:
        wav = os.path.abspath(args.wav)
        if not os.path.exists(wav):
            raise SystemExit(f'wav 不存在：{wav}')
        out_dir = args.out_dir or os.path.join(os.path.dirname(wav), os.path.splitext(os.path.basename(wav))[0] + '_spectrum')
        try:
            process_file(wav, out_dir, do_plot=not args.no_plot,
                         overwrite=True, dpi=args.dpi)
        except ModuleNotFoundError as e:
            print(f'[error] {e}：出图需要 matplotlib 或 Pillow。'
                  f'联网机可 pip install matplotlib（或 pillow），或用 --no-plot 只校验数值。')
            return 2
        return 0

    # ---- 批量模式 ----
    if not (args.all or args.recording):
        ap.print_help()
        return 1

    files = _iter_recordings(args.clip_root, args.recording, chan)
    if not files:
        raise SystemExit('未找到要处理的片段 wav，请检查 --clip-root / --recording / --ch。')
    print(f'共 {len(files)} 个片段待处理，输出根目录：{args.out_root}')

    # 批量任务：(wav 路径, 输出目录)；断点续跑：已存在三张图的片段直接跳过
    do_plot = not args.no_plot
    jobs = []
    for path in files:
        # 片段目录结构： <clip_root>/recording_X_chY/xxx.wav  →  <out_root>/recording_X_chY/xxx/
        rel_dir = os.path.basename(os.path.dirname(path))
        seg = os.path.splitext(os.path.basename(path))[0]
        out_dir = os.path.join(args.out_root, rel_dir, seg)
        if do_plot and not args.overwrite and all(
                os.path.exists(os.path.join(out_dir, n)) for n in FIGURE_FILES):
            continue
        jobs.append((path, out_dir))

    skipped = len(files) - len(jobs)
    if skipped:
        print(f'已有 {skipped} 个片段的三张图，跳过（--overwrite 可强制重算）。')
    if not jobs:
        print('没有需要处理的片段。')
        return 0

    # numpy/scipy 在 FFT 上单线程最快，用多进程并行；默认最多 8 进程
    workers = args.jobs if args.jobs and args.jobs > 0 else min(8, os.cpu_count() or 1)
    args_tuple = (do_plot, args.overwrite, args.dpi)

    pool = None
    ok = fail = 0
    if workers == 1 or len(jobs) == 1:
        results = map(lambda j: _run_job((j, args_tuple)), jobs)
    else:
        from multiprocessing import Pool
        pool = Pool(processes=workers)
        results = pool.imap_unordered(_run_job, ((j, args_tuple) for j in jobs), chunksize=4)
        print(f'使用 {workers} 个进程并行出图。')
    try:
        for i, (path, err) in enumerate(results, 1):
            if err is None:
                ok += 1
            else:
                fail += 1
                print(f'[fail] {path}: {err}')
            if i % 50 == 0 or i == len(jobs):
                print(f'  进度 {i}/{len(jobs)}')
    finally:
        if pool is not None:
            pool.close()
            pool.join()
    print(f'完成：成功 {ok}，失败 {fail}。')
    return 0 if fail == 0 else 3


if __name__ == '__main__':
    raise SystemExit(main())
