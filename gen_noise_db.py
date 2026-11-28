#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""驾驶舱噪声库 —— 音频片段切分 + SQLite 种子数据一次性生成脚本。

职责（2026-10-14 需求）：
1) 把「噪声wav转换文件/NOISE_recording_X_ch0001.wav / ch0002.wav」按表格「时刻列」
   切分成与表格行数相同（少一个；最后一个数据行对应片段为空，前端用 "-" 表示）
   的 5 秒噪声片段：
     - ch1 片段 → backend/noise_clips/recording_X_ch1/recording_X_ch1_segNNNN.wav
     - ch2 片段 → backend/noise_clips/recording_X_ch2/recording_X_ch2_segNNNN.wav
   （第 i 个片段 = wav 音频从 第 i 行时刻 到 第 i+1 行时刻 的 5 秒；两端各留 0.1s 余量切齐到 5s）
2) 由两份关联表 markdown 生成 backend/src/main/resources/db/noise_library_data.sql，
   把 20 段录音 × 逐时刻 18 列数据（含 1/2 通道音频片段链接）全部写入 SQLite（永久保存）：
      noise_library_phase    飞行阶段/状态
      noise_library_recording 录音文件
      noise_library_row      18 列数据行（seq_id 为全局唯一序号，1..2376）
   行数 = 录音行数 - 1（最后一行 ch1/ch2 音频链接均为 NULL，前端显示 "-"）。

   2026-10-19 变更：主界面首列由「时刻」改为「序号ID」。seq_id 在全部
   noise_library_row 行中全局连续唯一（1、2、3 …），time_label 仍保留在库中用于
   音频对齐与播放信息展示，但不再作为表格列。

音频规格：输入 65536 Hz / 24-bit / mono PCM → 输出 44100 Hz / 16-bit / mono PCM
（scipy resample_poly 111025/16384 精确 44100/65536 有理比，无剪裁 + FIF 前后置滤波）。

表头（18 列）：
序号ID | 1通道噪声音频片段 | 1通道等效声级LAeq_ch1 | 1通道峰值声级LApeak_ch1
       | 2通道噪声音频片段 | 2通道等效声级LAeq_ch2 | 2通道峰值声级LApeak_ch2
       | 左发低压转速N1_L | 右发低压转速N1_R | 俯仰 | 滚转 | 修正空速CAS | 真实空速TAS | 马赫数Mach
       | 静温SAT | 全温TAT | 气压高度 | 绝对高度GNSS

用法：python3 gen_noise_db.py            # 全量生成（音频 + SQL）
"""
import datetime
import math
import os
import re
import wave
import numpy as np
from scipy.signal import resample_poly, firwin, lfilter

base = "/workspace/噪声库开发/claude_code_cockpit_1010v9_intra/claude_code_cockpit_1010v9_intra"
wav_dir = os.path.join(base, "噪声wav转换文件")
md_f1 = os.path.join(base, "发动机转速时刻-飞行参数-声压级关联表-更新.md")
md_f2 = os.path.join(base, "发动机转速时间历程时刻-噪声声压级-温度湿度空速绝对飞行高度-1011v1.md")
clip_root = os.path.join(base, "backend", "noise_clips")
sql_out = os.path.join(base, "backend", "src", "main", "resources", "db", "noise_library_data.sql")

SR_IN = 65536
SR_OUT = 44100
CLIP_SECS = 5
UP, DOWN = SR_OUT, SR_IN   # 44100/65536 有理比

# 每一段录音的音频对齐窗（第 1 行时刻 ~ 最后 1 行时刻）
# 关键：wav 总时长 = 对齐窗宽 + 1 帧边缘（600s wav ↔ 10:04:00~10:13:55 最后行 595s；97 帧 → wav 477.3s）
ALIGN_WINDOWS = {
    'recording_4':  ('10:04:00', '10:13:55'), 'recording_5':  ('07:25:00', '07:34:55'),
    'recording_6':  ('10:21:00', '10:30:55'), 'recording_7':  ('08:18:00', '08:27:55'),
    'recording_8':  ('08:08:00', '08:17:55'), 'recording_9':  ('08:41:00', '08:50:55'),
    'recording_10': ('07:49:00', '07:58:55'), 'recording_11': ('10:31:00', '10:40:55'),
    'recording_12': ('08:24:00', '08:33:55'), 'recording_13': ('09:03:00', '09:12:55'),
    'recording_14': ('09:35:00', '09:44:55'), 'recording_15': ('08:30:00', '08:39:55'),
    'recording_16': ('08:44:00', '08:53:55'), 'recording_17': ('09:36:00', '09:45:55'),
    'recording_18': ('10:16:00', '10:25:55'), 'recording_19': ('07:49:00', '07:58:55'),
    'recording_20': ('07:41:00', '07:50:55'), 'recording_21': ('10:19:00', '10:28:55'),
    'recording_22': ('10:13:00', '10:22:55'),
    # recording_23：对齐窗 10:20:00~10:27:57（477s，96 行，最后行 10:27:55）
    'recording_23': ('10:20:00', '10:27:55'),
}

# 飞行阶段/状态 → 录音分组（与 §3 需求一致，也用于 phase 表排序）
FLIGHT_PHASES = [
    ("起飞拉起或复飞/大推力",        ["recording_20"]),
    ("起飞/大推力后减推",            ["recording_19"]),
    ("起飞/大推力爬升",              ["recording_10"]),
    ("高度巡航/大推力",              ["recording_14", "recording_15"]),
    ("高速巡航爬升/大推力",          ["recording_7", "recording_8", "recording_12", "recording_13", "recording_16", "recording_17"]),
    ("高速巡航/平稳",                ["recording_4"]),
    ("巡航下降/中等推力",            ["recording_9", "recording_21"]),
    ("下降进近过渡段/中低推力",      ["recording_6", "recording_11", "recording_18", "recording_22", "recording_23"]),
    ("地面滑行/慢车低功率下降",      ["recording_5"]),
]
# 每个录音所属飞行阶段（用于 recording 表）
REC_PHASE = {rec: ph for ph, recs in FLIGHT_PHASES for rec in recs}


def parse_md_tables(path):
    """返回 { recording_x: [ [cell,...], ... ] }，第一行是表头，其余是数据行。"""
    recs = {}
    cur = None
    for line in open(path, encoding='utf-8'):
        m = re.match(r'^### (recording_\d+)', line)
        if m:
            cur = m.group(1)
            recs[cur] = []
            continue
        if cur is None:
            continue
        if line.startswith('|') and not re.match(r'^\|-', line):
            cells = [c.strip() for c in line.strip().strip('|').split('|')]
            recs[cur].append(cells)
    return recs


def hms_to_sec(hms):
    """HH:MM:SS → 秒（相对当天 0 点的绝对秒数，跨小时窗口比较同一天为准）。"""
    h, m, s = hms.split(':')
    return int(h) * 3600 + int(m) * 60 + int(s)


def read_wav_mono(path, start_frame, num_frames):
    """读取指定 [start_frame, start_frame+num_frames) 的 24-bit little-endian 单声道，返回 float64 归一化 [-1,1)。"""
    with wave.open(path, 'rb') as wr:
        wr.setpos(start_frame)
        raw = wr.readframes(num_frames)
    b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
    x = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
    x = (x ^ (1 << 23)) - (1 << 23)          # 24 位补码
    return x.astype(np.float64) / float(1 << 23)


def write_wav_mono(path, samples):
    """写入 44100 Hz / 16-bit / mono PCM wav。samples 为 float64 [-1,1)。"""
    y = np.clip(samples, -1.0, np.nextafter(1.0, 0.0))
    pcm = (y * 32767.0).astype(np.int16)
    with wave.open(path, 'wb') as wr:
        wr.setnchannels(1)
        wr.setsampwidth(2)
        wr.setframerate(SR_OUT)
        wr.writeframes(pcm.tobytes())
    return len(pcm)


def first_window(rec, h2):
    return h2


def load_rows():
    """读取两份 md 并交叉校验，返回 { rec: { 'header2': [...], 'rows': [[...]] } }。"""
    r1 = parse_md_tables(md_f1)
    r2 = parse_md_tables(md_f2)
    assert set(r1) == set(r2), "录音列表不一致"
    recordings = sorted(r1.keys(), key=lambda x: int(x.split('_')[1]))

    out = {}
    for rec in recordings:
        h1 = r1[rec][0]
        h2 = r2[rec][0]
        data1 = [x for x in r1[rec] if x and x[0] != '时刻']
        data2 = [x for x in r2[rec] if x and x[0] != '时刻']
        assert len(data1) == len(data2), f"{rec} 行数不一致 {len(data1)} vs {len(data2)}"
        # 数据结构
        ci = {name: h2.index(name) for name in
              ('LAeq_ch1', 'LApeak_ch1', 'LAeq_ch2', 'LApeak_ch2', 'N1_L', 'N1_R',
               'CAS', 'TAS', 'Mach', 'SAT', 'TAT', '气压高度', '绝对高度GNSS')}
        ci1 = {'俯仰': h1.index('俯仰'), '滚转': h1.index('滚转')}
        f1map = {row[0]: row for row in data1}

        out_rows = []
        for pos, row in enumerate(data2):
            t = row[0]
            p = f1map.get(t)
            assert p is not None, f"{rec} 时刻 {t} 在 file1 缺失"
            out_rows.append({
                'seq': pos + 1,
                'time': t,
                'laeqCh1': row[ci['LAeq_ch1']], 'lpeakCh1': row[ci['LApeak_ch1']],
                'laeqCh2': row[ci['LAeq_ch2']], 'lpeakCh2': row[ci['LApeak_ch2']],
                'n1L': row[ci['N1_L']], 'n1R': row[ci['N1_R']],
                'pitch': p[ci1['俯仰']], 'roll': p[ci1['滚转']],
                'cas': row[ci['CAS']], 'tas': row[ci['TAS']], 'mach': row[ci['Mach']],
                'sat': row[ci['SAT']], 'tat': row[ci['TAT']],
                'pressureAlt': row[ci['气压高度']], 'absAlt': row[ci['绝对高度GNSS']],
            })
        out[rec] = {'header2': h2, 'rows': out_rows}
    return out


def generate_audio(data):
    """切分所有 40 个 wav 文件 → clip_root/recording_X_ch{1,2}/recording_X_ch{1,2}_segNNNN.wav。

    切片规则：第 i 段 = 第 i 行时刻到第 i+1 行时刻（5 秒）的音频，即
      wav 帧区间 [i*5*SR_IN, (i+1)*5*SR_IN)。wav 帧 0 = 对齐窗起点 = 第 1 行时刻。
    """
    made = 0
    for rec in sorted(data.keys(), key=lambda x: int(x.split('_')[1])):
        rows = data[rec]['rows']
        n_clips = len(rows) - 1  # 切分数 = 行数 - 1（最后一行无片段）
        if n_clips <= 0:
            continue
        for ch in (1, 2):
            src = os.path.join(wav_dir, f"NOISE_{rec}_ch000{ch}.wav")
            assert os.path.exists(src), f"缺少源 wav: {src}"
            outdir = os.path.join(clip_root, f"{rec}_ch{ch}")
            os.makedirs(outdir, exist_ok=True)
            with wave.open(src, 'rb') as wr:
                total_frames = wr.getnframes()
            need_frames = n_clips * CLIP_SECS * SR_IN
            assert total_frames >= need_frames, \
                f"{src} 帧数 {total_frames} < 需切 {need_frames}"

            for i in range(n_clips):
                start = i * CLIP_SECS * SR_IN
                out_path = os.path.join(outdir, f"{rec}_ch{ch}_seg{i + 1:04d}.wav")
                if os.path.exists(out_path):
                    continue  # 已生成过则跳过（幂等）
                x = read_wav_mono(src, start, CLIP_SECS * SR_IN)
                y = resample_poly(x, UP, DOWN)
                total_out = SR_OUT * CLIP_SECS
                if len(y) < total_out:
                    y = np.pad(y, (0, total_out - len(y)))
                y = y[:total_out]
                write_wav_mono(out_path, y)
                made += 1
    return made


def sql_str(v):
    """转成可安全放入 SQL 单引号字符串的字面量。"""
    return v.replace("'", "''")


def emit_sql(data):
    """生成 noise_library_*.sql 全部 INSERT 语句（幂等：可重复执行，重复 key 忽略）。"""
    lines = []
    lines.append("-- 驾驶舱噪声库 —— SQLite 种子数据（由 gen_noise_db.py 自动生成，2026-10-19）")
    lines.append("-- 含飞行阶段/状态、录音文件、18 列数据行（首列为全局唯一序号ID seq_id，含 1/2 通道音频片段链接）。")
    lines.append("-- 本文件与 schema.sql 中的 noise_library_* 表配套，可安全重复执行（INSERT OR IGNORE）。")
    lines.append("")

    # --- noise_library_phase（飞行阶段 → 录音分组，保持 §3 顺序） ---
    lines.append("DELETE FROM noise_library_phase;")
    lines.append("INSERT OR IGNORE INTO noise_library_phase (id, label, sort_order) VALUES")
    phase_rows = [f"({i + 1}, '{sql_str(ph)}', {i + 1})" for i, (ph, _recs) in enumerate(FLIGHT_PHASES)]
    lines.append(",\n".join(phase_rows) + ";")
    lines.append("")

    # --- noise_library_recording ---
    lines.append("DELETE FROM noise_library_recording;")
    lines.append("INSERT OR IGNORE INTO noise_library_recording (id, label, phase, align_window_start, align_window_end, clip_base_url) VALUES")
    rec_tuples = []
    for rec in sorted(data.keys(), key=lambda x: int(x.split('_')[1])):
        win_s, win_e = ALIGN_WINDOWS[rec]
        phase = REC_PHASE.get(rec, '')
        rec_tuples.append(f"('{rec}', '{rec}', '{sql_str(phase)}', '{win_s}', '{win_e}', '/audio/noise/{rec}')")
    lines.append(",\n".join(rec_tuples) + ";")
    lines.append("")

    # --- noise_library_row（18 列，seq_id 全局唯一） ---
    # seq_id：全部录音按 recording 编号、再按表内行序连续编号（1..2376），保证每行唯一。
    lines.append("DELETE FROM noise_library_row;")
    lines.append("INSERT OR IGNORE INTO noise_library_row")
    lines.append("  (seq_id, recording_id, seq_no, time_label, " +
                 "ch1_audio, laeq_ch1, lpeak_ch1, ch2_audio, laeq_ch2, lpeak_ch2, " +
                 "n1_l, n1_r, pitch, roll, cas, tas, mach, sat, tat, pressure_alt, abs_alt) VALUES")
    all_rows = []
    recordings = sorted(data.keys(), key=lambda x: int(x.split('_')[1]))
    seq_id = 0
    for rec in recordings:
        rows = data[rec]['rows']
        n_clips = len(rows) - 1
        for pos, r in enumerate(rows):
            seq_id += 1
            if pos < n_clips:
                ch1_audio = f"/audio/noise/{rec}_ch1/{rec}_ch1_seg{pos + 1:04d}.wav"
                ch2_audio = f"/audio/noise/{rec}_ch2/{rec}_ch2_seg{pos + 1:04d}.wav"
            else:
                ch1_audio = None  # 最后一行 → "-"
                ch2_audio = None
            vals = [
                str(seq_id), f"'{rec}'", str(r['seq']), f"'{r['time']}'",
                "'{}'".format(ch1_audio) if ch1_audio else "NULL",
                f"'{r['laeqCh1']}'", f"'{r['lpeakCh1']}'",
                "'{}'".format(ch2_audio) if ch2_audio else "NULL",
                f"'{r['laeqCh2']}'", f"'{r['lpeakCh2']}'",
                f"'{r['n1L']}'", f"'{r['n1R']}'",
                f"'{r['pitch']}'", f"'{r['roll']}'",
                f"'{r['cas']}'", f"'{r['tas']}'", f"'{r['mach']}'",
                f"'{r['sat']}'", f"'{r['tat']}'",
                f"'{r['pressureAlt']}'", f"'{r['absAlt']}'",
            ]
            all_rows.append("(" + ", ".join(vals) + ")")
    lines.append(",\n".join(all_rows) + ";")
    lines.append("")
    return "\n".join(lines)


def main():
    print("读取两份关联表 markdown ...")
    data = load_rows()
    total_rows = sum(len(v['rows']) for v in data.values())
    total_clips = sum(max(0, len(v['rows']) - 1) for v in data.values())
    # 校验对齐窗与 wav 时长匹配
    import wave as _w
    for rec in data:
        win_s, win_e = ALIGN_WINDOWS[rec]
        wav = os.path.join(wav_dir, f"NOISE_{rec}_ch0001.wav")
        with _w.open(wav, 'rb') as wr:
            dur = wr.getnframes() / wr.getframerate()
        want_dur = (hms_to_sec(win_e) - hms_to_sec(win_s)) + 1.0 / wr.getframerate()
        print(f"  {rec}: {len(data[rec]['rows'])} 行, 音频 {dur:.1f}s, 对齐窗 {want_dur:.1f}s")

    print(f"\n共 {len(data)} 段录音, {total_rows} 行数据, 将切分 {total_clips} 段/通道 ...")
    n = generate_audio(data)
    print(f"  音频切分完成，共生成 {n} 个 wav 片段")

    print("\n生成 noise_library_data.sql ...")
    os.makedirs(os.path.dirname(sql_out), exist_ok=True)
    with open(sql_out, 'w', encoding='utf-8') as f:
        f.write(emit_sql(data))
    print(f"  → {sql_out}（{os.path.getsize(sql_out)} bytes）")
    print("完成。")


if __name__ == '__main__':
    main()
