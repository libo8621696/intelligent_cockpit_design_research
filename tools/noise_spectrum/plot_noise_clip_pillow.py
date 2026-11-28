#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""驾驶舱噪声音频片段频谱分析 —— 无 matplotlib 环境的出图后端（纯 Pillow 实现）。

用途
----
本脚本只为**没有 matplotlib 的部署机**提供一个可选的出图实现（例如内网 aarch64 机器、
仅装了 numpy/scipy/Pillow 的环境），用于本地生成/核对三张 PNG 后放入
`backend/spectrum_plots/`，再由后端 `/spectra/noise/**` 静态托管给前端新页面。

**优先使用 `plot_noise_clip.py`（matplotlib）**，它的视觉质量更好；
本模块在 `plot_noise_clip.py` 里作为自动回退被调用——两者输出文件名完全一致：

    <片段名>_LAmax_with_time.png       A 计权声压级时间历程
    <片段名>_SPLA_at_LAmax_time.png    LAmax 时刻的 1/3 倍频程 A 计权声压级谱
    <片段名>_SPLA_narrowband.png       LAmax 时刻的窄带 (FFT) A 计权声压级谱

图像采用 1356×714 左右的白底、黑框、网格风格，与《驾驶舱噪声频谱分析与飞行参数
对齐分析报告-20260923.docx》中的示例图一致（默认使用等宽字体绘制刻度与数值，
机器上装有中文字体时自动使用菜单位置字体绘制中文标题）。

数值口径完全来自 noise_spectrum_core.py（A 计权、τ=0.5 s、calOffset=112.82 dB、
0.5 s 矩形窗 1/3 倍频程、2 Hz 汉宁窗窄带谱），本模块只负责把它们画出来。
"""
from __future__ import annotations

import math
import os
from typing import List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from noise_spectrum_core import ClipAnalysis

# 三张图的文件名（与 plot_noise_clip.py 保持一致）
FIG_TIME = 'LAmax_with_time.png'
FIG_THIRD_OCTAVE = 'SPLA_at_LAmax_time.png'
FIG_NARROWBAND = 'SPLA_narrowband.png'
FIGURE_FILES = (FIG_TIME, FIG_THIRD_OCTAVE, FIG_NARROWBAND)

W, H = 1356, 714
MARGIN_L, MARGIN_R, MARGIN_T, MARGIN_B = 92, 34, 52, 58

# 绘图配色（与报告示例图一致：深蓝曲线 + 红色 LAmax 点；橙色窄带曲线）
C_BLUE = (31, 78, 121)
C_BLUE_LIGHT = (74, 127, 181)
C_RED = (214, 40, 40)
C_ORANGE = (224, 112, 0)
C_GREY = (140, 140, 140)
C_GRID = (176, 176, 176)
C_AXIS = (0, 0, 0)
C_WINDOW = (244, 162, 97)

# 1/3 倍频程 31 个中心频率（与 core 中的顺序一致）
_CENTERS = (20.0, 25.0, 31.5, 40.0, 50.0, 63.0, 80.0, 100.0, 125.0, 160.0, 200.0,
            250.0, 315.0, 400.0, 500.0, 630.0, 800.0, 1000.0, 1250.0, 1600.0, 2000.0,
            2500.0, 3150.0, 4000.0, 5000.0, 6300.0, 8000.0, 10000.0, 12500.0, 16000.0,
            20000.0)

# 常见中文字体路径（找到即用于中文标题；找不到则用英文标题）
_CJK_FONT_PATHS = [
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
    '/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf',
    '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',
    '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc',
    '/usr/share/fonts/truetype/arphic/uming.ttc',
    'C:/Windows/Fonts/msyh.ttc',
    'C:/Windows/Fonts/simhei.ttf',
    '/System/Library/Fonts/PingFang.ttc',
    '/Library/Fonts/Arial Unicode.ttf',
]
# 拉丁/数字字体（PIL 自带位图字体以外，优先找系统内的 DejaVu / Liberation）
_LATIN_FONT_PATHS = [
    '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
    '/usr/share/fonts/dejavu/DejaVuSans.ttf',
    'C:/Windows/Fonts/consola.ttf',
    '/Library/Fonts/DejaVuSans.ttf',
]


def _find_font(paths: Sequence[str]) -> Optional[str]:
    for p in paths:
        if os.path.exists(p):
            return p
    return None


class _Fonts:
    """字体缓存：标题用中文字体（若可用），刻度用拉丁字体，兜底 PIL 内置字体。"""

    def __init__(self) -> None:
        self.cjk_path = _find_font(_CJK_FONT_PATHS)
        self.latin_path = _find_font(_LATIN_FONT_PATHS)
        self._cache: dict = {}

    def get(self, size: int, cjk: bool = False):
        key = (size, cjk and bool(self.cjk_path))
        if key not in self._cache:
            path = self.cjk_path if (cjk and self.cjk_path) else self.latin_path
            try:
                if path:
                    self._cache[key] = ImageFont.truetype(path, size)
                else:
                    # Pillow ≥ 10.1 的 load_default(size=...) 自带可缩放字体
                    self._cache[key] = ImageFont.load_default(size=size)
            except Exception:                                     # noqa: BLE001 — 字体损坏时兜底
                self._cache[key] = ImageFont.load_default()
        return self._cache[key]

    @property
    def has_cjk(self) -> bool:
        return bool(self.cjk_path)


FONTS = _Fonts()


def _txt(x: float, y: float, s: str, size: int = 12, color=C_AXIS,
         anchor: str = 'lt', cjk: bool = False) -> None:
    """在 Draw 上下文中绘制文字（由调用方通过全局 draw 传递）。"""
    draw = _CTX['draw']
    draw.text((x, y), s, font=FONTS.get(size, cjk), fill=color, anchor=anchor)


_CTX: dict = {}


def _new_canvas() -> Tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new('RGB', (W, H), 'white')
    return img, ImageDraw.Draw(img)


def _title(draw: ImageDraw.ImageDraw, zh: str, en: str, prefix: str = '') -> None:
    s = (prefix + ' ' if prefix else '') + (zh if FONTS.has_cjk else en)
    _txt(W / 2, MARGIN_T * 0.45, s, size=15, anchor='mm', cjk=True)


def _frame(draw: ImageDraw.ImageDraw, x0: float, y0: float, x1: float, y1: float) -> None:
    draw.rectangle([x0, y0, x1, y1], outline=C_AXIS, width=1)


def _hline(draw, x0, x1, y, color=C_GRID, dash=(6, 4)) -> None:
    x = x0
    while x < x1:
        draw.line([(x, y), (min(x + dash[0], x1), y)], fill=color, width=1)
        x += dash[0] + dash[1]


def _vline(draw, x, y0, y1, color=C_GRID, dash=(6, 4)) -> None:
    y = y0
    while y < y1:
        draw.line([(x, y), (x, min(y + dash[0], y1))], fill=color, width=1)
        y += dash[0] + dash[1]


def _nice_ticks(lo: float, hi: float, target: int = 8) -> List[float]:
    """生成「好看」的线性刻度（1/2/5 × 10^k）。"""
    span = hi - lo
    if span <= 0:
        return [lo]
    raw = span / max(1, target)
    mag = 10.0 ** math.floor(math.log10(raw))
    for m in (1.0, 2.0, 2.5, 5.0, 10.0):
        step = m * mag
        if span / step <= target * 1.4:
            break
    start = math.ceil(lo / step) * step
    ticks = []
    v = start
    while v <= hi + step * 1e-9:
        ticks.append(round(v, 6))
        v += step
    return ticks


def _logx(f: float, f_lo: float, f_hi: float, x0: float, x1: float) -> float:
    return x0 + (math.log10(f) - math.log10(f_lo)) / (math.log10(f_hi) - math.log10(f_lo)) * (x1 - x0)


def _clip_line(p0, p1, rect):
    """Liang–Barsky 线段裁剪（窄带谱点很多，裁剪可大幅加速）。"""
    x0, y0 = p0
    x1, y1 = p1
    rx0, ry0, rx1, ry1 = rect
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 - rx0), (dx, rx1 - x0), (-dy, y0 - ry0), (dy, ry1 - y0)):
        if p == 0:
            if q < 0:
                return None
            continue
        r = q / p
        if p < 0:
            if r > t1:
                return None
            t0 = max(t0, r)
        else:
            if r < t0:
                return None
            t1 = min(t1, r)
    if t0 > t1:
        return None
    return (x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy)


# ----------------------------------------------------------------------------
# 图 1：A 计权声压级时间历程
# ----------------------------------------------------------------------------
def draw_time_history(a: ClipAnalysis, path: str, prefix: str = '') -> str:
    img, draw = _new_canvas()
    _CTX['draw'] = draw
    x0, y0 = MARGIN_L, MARGIN_T
    x1, y1 = W - MARGIN_R, H - MARGIN_B
    rect = (x0, y0, x1, y1)

    t = np.asarray(a.th.t)
    la = np.asarray(a.th.la)
    t_hi = max(0.5, a.wav.duration)
    y_lo = math.floor(a.th.la_min / 2.0) * 2.0 - 1.0
    y_hi = math.ceil(a.th.la_max / 2.0) * 2.0 + 2.0

    def px(tt):
        return x0 + (tt / t_hi) * (x1 - x0)

    def py(v):
        return y1 - (v - y_lo) / (y_hi - y_lo) * (y1 - y0)

    # 网格与刻度
    for v in _nice_ticks(y_lo, y_hi, 7):
        y = py(v)
        _hline(draw, x0, x1, y)
        _txt(x0 - 8, y, f'{v:g}', size=11, anchor='rm')
    # 时间轴：0.5 s 片段用 0.1 s 步长，长至 600 s 时自动改为「好看」步长
    t_ticks = _nice_ticks(0.0, t_hi, 10) if t_hi > 20.0 else [k * 0.5 for k in range(int(t_hi / 0.5) + 1)]
    for v in t_ticks:
        x = px(v)
        _vline(draw, x, y0, y1)
        _txt(x, y1 + 8, f'{v:g}', size=11, anchor='ma')
    _frame(draw, x0, y0, x1, y1)

    # LAmax 0.5 s 分析窗（浅橙色填充）
    wx0, wx1 = px(a.win_start_s), px(a.win_start_s + 0.5)
    draw.rectangle([wx0, y0, wx1, y1], fill=C_WINDOW)
    draw.line([(wx0, y0), (wx0, y1)], fill=(231, 111, 81), width=1)
    draw.line([(wx1, y0), (wx1, y1)], fill=(231, 111, 81), width=1)
    _txt(wx0 + 4, y1 - 6, 'LAmax 0.5 s 窗' if FONTS.has_cjk else '0.5 s window',
         size=10, color=(231, 111, 81), anchor='lb', cjk=True)

    # LAmin 参考线
    y_min = py(a.th.la_min)
    _hline(draw, x0, x1, y_min, color=C_GREY, dash=(4, 4))
    _txt(x0 + 4, y_min - 3, f'LAmin {a.th.la_min:.2f} dB(A)',
         size=10, color=(100, 100, 100), anchor='lb')

    # LA(t) 曲线
    pts = [(px(tt), py(vv)) for tt, vv in zip(t, la)]
    if len(pts) > 1:
        draw.line(pts, fill=C_BLUE, width=3, joint='curve')

    # LAmax 红点 + 标注
    xm, ym = px(a.lamax_time_s), py(a.th.la_max)
    draw.ellipse([xm - 5, ym - 5, xm + 5, ym + 5], fill=C_RED, outline='white')
    label = (f'LAmax = {a.th.la_max:.2f} dB(A)\n时刻 {a.lamax_time_s:.2f} s' if FONTS.has_cjk
             else f'LAmax = {a.th.la_max:.2f} dB(A)\nat {a.lamax_time_s:.2f} s')
    lx = min(xm + 8, x1 - 150)
    ly = max(y0 + 6, ym - 34)
    # Pillow 的多行文字不支持 anchor，逐行绘制（行高 14 px）
    for k, line in enumerate(label.split('\n')):
        _txt(lx, ly + k * 14, line, size=11, color=C_RED, anchor='lt', cjk=True)

    # 坐标轴标题
    _txt((x0 + x1) / 2, H - 14, '时间 (s)' if FONTS.has_cjk else 'Time (s)',
         size=12, anchor='ms', cjk=True)
    draw.text((16, y0 + 20), '声压级 (dB(A))' if FONTS.has_cjk else 'Sound level (dB(A))',
              font=FONTS.get(12, True), fill=C_AXIS)
    _title(draw, 'A计权声压级时间历程', 'A-weighted sound level vs time', prefix)

    img.save(path)
    return path


# ----------------------------------------------------------------------------
# 图 2：LAmax 时刻 1/3 倍频程 A 计权声压级谱
# ----------------------------------------------------------------------------
def draw_third_octave(a: ClipAnalysis, path: str, prefix: str = '') -> str:
    img, draw = _new_canvas()
    _CTX['draw'] = draw
    x0, y0 = MARGIN_L, MARGIN_T
    x1, y1 = W - MARGIN_R, H - MARGIN_B

    f_lo, f_hi = 20.0, 20000.0
    lv = np.asarray(a.th_oct_levels, dtype=float)
    finite = lv[np.isfinite(lv)]
    top = float(np.max(finite)) if finite.size else 100.0
    y_lo, y_hi = 30.0, max(110.0, math.ceil((top + 5) / 10.0) * 10.0)

    def px(f):
        return _logx(f, f_lo, f_hi, x0, x1)

    def py(v):
        return y1 - (v - y_lo) / (y_hi - y_lo) * (y1 - y0)

    for v in _nice_ticks(y_lo, y_hi, 7):
        y = py(v)
        _hline(draw, x0, x1, y)
        _txt(x0 - 8, y, f'{v:g}', size=11, anchor='rm')
    xlabels = [20, 31.5, 50, 80, 125, 200, 315, 500, 800, 1250, 2000,
               3150, 5000, 8000, 12500, 20000]
    for f in xlabels:
        x = px(f)
        _vline(draw, x, y0, y1)
        _txt(x, y1 + 8, f'{f:g}', size=10, anchor='ma')
    _frame(draw, x0, y0, x1, y1)

    # 曲线 + 圆点
    pts = [(px(fc), py(v)) for fc, v in zip(_CENTERS, lv) if np.isfinite(v)]
    if len(pts) > 1:
        draw.line(pts, fill=C_BLUE, width=2, joint='curve')
    for x, y in pts:
        draw.ellipse([x - 3.2, y - 3.2, x + 3.2, y + 3.2], fill=C_BLUE_LIGHT, outline=C_BLUE)

    _txt((x0 + x1) / 2, H - 14, '频率 (Hz)' if FONTS.has_cjk else 'Frequency (Hz)',
         size=12, anchor='ms', cjk=True)
    draw.text((16, y0 + 20), '声压级 (dB)' if FONTS.has_cjk else 'A-weighted SPL (dB)',
              font=FONTS.get(12, True), fill=C_AXIS)
    _txt(x0 + 10, y1 - 8, f'{"" if not FONTS.has_cjk else "总声级 "}{a.overall_level:.2f} dB(A)',
         size=11, color=C_BLUE, anchor='lb', cjk=True)
    _title(draw, 'LAmax 时刻的 1/3 倍频程 A 计权声压级谱',
           '1/3-octave A-weighted spectrum at LAmax', prefix)

    img.save(path)
    return path


# ----------------------------------------------------------------------------
# 图 3：LAmax 时刻窄带（FFT）A 计权声压级谱
# ----------------------------------------------------------------------------
def draw_narrowband(a: ClipAnalysis, path: str, prefix: str = '') -> str:
    img, draw = _new_canvas()
    _CTX['draw'] = draw
    x0, y0 = MARGIN_L, MARGIN_T
    x1, y1 = W - MARGIN_R, H - MARGIN_B
    rect = (x0, y0, x1, y1)

    f_lo, f_hi = 20.0, 10000.0
    f = np.asarray(a.nb_freqs, dtype=float)
    lb = np.asarray(a.nb_levels, dtype=float)
    y_lo, y_hi = 10.0, 100.0

    def px(fr):
        return _logx(fr, f_lo, f_hi, x0, x1)

    def py(v):
        return y1 - (v - y_lo) / (y_hi - y_lo) * (y1 - y0)

    for v in _nice_ticks(y_lo, y_hi, 6):
        y = py(v)
        _hline(draw, x0, x1, y)
        _txt(x0 - 8, y, f'{v:g}', size=11, anchor='rm')
    for fr in (20, 50, 100, 200, 500, 1000, 2000, 5000, 10000):
        x = px(fr)
        _vline(draw, x, y0, y1)
        _txt(x, y1 + 8, f'{fr:g}', size=10, anchor='ma')
    _frame(draw, x0, y0, x1, y1)

    # 窄带谱：逐点折线段 + 裁剪（频率分辨率 2 Hz，5 s 片段约 5000 点）
    if len(f) > 1:
        segs = []
        for i in range(len(f) - 1):
            seg = _clip_line((px(f[i]), py(lb[i])), (px(f[i + 1]), py(lb[i + 1])), rect)
            if seg:
                segs.append(seg)
        # 批量画线（Pillow 的 line 支持多段折线；此处逐段以保证裁剪后的形状正确）
        for s0, s1 in segs:
            draw.line([s0, s1], fill=C_ORANGE, width=1)

    # 峰值标注
    if len(lb):
        i = int(np.argmax(lb))
        if f_lo <= f[i] <= f_hi:
            xm, ym = px(f[i]), py(lb[i])
            draw.ellipse([xm - 3, ym - 3, xm + 3, ym + 3], fill=(179, 71, 0), outline='white')
            _txt(min(xm + 6, x1 - 80), max(ym - 4, y0 + 2),
                 f'{f[i]:.0f} Hz / {lb[i]:.1f} dB', size=10, color=(179, 71, 0), anchor='lb')

    _txt((x0 + x1) / 2, H - 14, '频率 (Hz)' if FONTS.has_cjk else 'Frequency (Hz)',
         size=12, anchor='ms', cjk=True)
    draw.text((16, y0 + 20), '声压级 (dB)' if FONTS.has_cjk else 'A-weighted SPL (dB)',
              font=FONTS.get(12, True), fill=C_AXIS)
    _title(draw, 'LAmax 时刻的窄带 (FFT) A 计权声压级谱',
           'Narrowband (FFT) A-weighted spectrum at LAmax', prefix)

    img.save(path)
    return path


# ----------------------------------------------------------------------------
# 统一入口（与 plot_noise_clip.plot_all 的签名一致）
# ----------------------------------------------------------------------------
def plot_all_fallback(a: ClipAnalysis, out_dir: str, title_prefix: str = '',
                      dpi: int = 150) -> List[str]:
    """用 Pillow 生成三张图（dpi 参数保留以兼容 matplotlib 版本签名，PNG 实际像素固定）。"""
    os.makedirs(out_dir, exist_ok=True)
    p1 = draw_time_history(a, os.path.join(out_dir, FIG_TIME), title_prefix)
    p2 = draw_third_octave(a, os.path.join(out_dir, FIG_THIRD_OCTAVE), title_prefix)
    p3 = draw_narrowband(a, os.path.join(out_dir, FIG_NARROWBAND), title_prefix)
    return [p1, p2, p3]


if __name__ == '__main__':
    # 便捷自测：python3 plot_noise_clip_pillow.py <wav> [输出目录]
    import sys
    from noise_spectrum_core import analyze_clip
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)
    wav = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
        os.path.dirname(os.path.abspath(wav)),
        os.path.splitext(os.path.basename(wav))[0] + '_spectrum')
    ana = analyze_clip(wav)
    for p in plot_all_fallback(ana, out):
        print(p)
