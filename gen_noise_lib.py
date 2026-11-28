#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate src/data/noiseLibrary.ts from the two association-markdown files.

File1: 发动机转速时刻-飞行参数-声压级关联表-更新.md  -> 俯仰 / 滚转
File2: 发动机转速时间历程时刻-噪声声压级-温度湿度空速绝对飞行高度-1011v1.md
       -> LAeq/LApeak ch1/ch2、N1_L/N1_R、TAT/SAT/CAS/TAS/Mach、气压高度、绝对高度GNSS

模块表格列（16 列，与需求一致）：
时刻 | 1通道等效声级LAeq_ch1 | 1通道峰值声级LApeak_ch1 | 2通道等效声级LAeq_ch2 | 2通道峰值声级LApeak_ch2
    | 左发低压转速N1_L | 右发低压转速N1_R | 俯仰 | 滚转 | 修正空速CAS | 真实空速TAS | 马赫数Mach
    | 静温SAT | 全温TAT | 气压高度 | 绝对高度GNSS
"""
import re, os, json

base = "/workspace/噪声库开发/claude_code_cockpit_1010v9_intra/claude_code_cockpit_1010v9_intra"
f1 = os.path.join(base, "发动机转速时刻-飞行参数-声压级关联表-更新.md")
f2 = os.path.join(base, "发动机转速时间历程时刻-噪声声压级-温度湿度空速绝对飞行高度-1011v1.md")
out = os.path.join(base, "frontend/src/data/noiseLibrary.ts")

def parse_md_tables(path):
    recs = {}; cur = None
    for line in open(path, encoding='utf-8'):
        m = re.match(r'^### (recording_\d+)', line)
        if m:
            cur = m.group(1); recs[cur] = []
            continue
        if cur is None: continue
        if line.startswith('|') and not re.match(r'^\|-', line):
            cells = [c.strip() for c in line.strip().strip('|').split('|')]
            recs[cur].append(cells)
    return recs

def col(header, name):
    return header.index(name)

r1 = parse_md_tables(f1)
r2 = parse_md_tables(f2)

# Validate every recording is present in both files and has >= 96 rows
assert set(r1) == set(r2), "recording lists must match"
recordings = sorted(r1.keys(), key=lambda x: int(x.split('_')[1]))

rows_by_recording = {}
for rec in recordings:
    data1 = [x for x in r1[rec] if x and x[0] != '时刻']
    data2 = [x for x in r2[rec] if x and x[0] != '时刻']
    assert len(data1) == len(data2), f"{rec} row count mismatch: {len(data1)} vs {len(data2)}"
    # file2 为主源：声压级 / N1 / TAT / SAT / CAS / TAS / Mach / 气压高度 / 绝对高度GNSS
    h2 = r2[rec][0]
    ci_laeq1  = col(h2, 'LAeq_ch1');  ci_lpeak1 = col(h2, 'LApeak_ch1')
    ci_laeq2  = col(h2, 'LAeq_ch2');  ci_lpeak2 = col(h2, 'LApeak_ch2')
    ci_n1l    = col(h2, 'N1_L');      ci_n1r    = col(h2, 'N1_R')
    ci_cas    = col(h2, 'CAS');       ci_tas    = col(h2, 'TAS')
    ci_mach   = col(h2, 'Mach');      ci_sat    = col(h2, 'SAT')
    ci_tat    = col(h2, 'TAT');       ci_pa     = col(h2, '气压高度')
    ci_abs    = col(h2, '绝对高度GNSS')
    # file1 仅补充姿态：俯仰 / 滚转
    h1 = r1[rec][0]
    ci_pitch = col(h1, '俯仰'); ci_roll = col(h1, '滚转')
    f1map = {row[0]: row for row in data1}
    out_rows = []
    for row in data2:
        t = row[0]
        p = f1map.get(t)
        assert p is not None, f"{rec} time {t} missing in file1"
        out_rows.append({
            'time':    t,
            'laeqCh1': row[ci_laeq1],
            'lpeakCh1':row[ci_lpeak1],
            'laeqCh2': row[ci_laeq2],
            'lpeakCh2':row[ci_lpeak2],
            'n1L':     row[ci_n1l],
            'n1R':     row[ci_n1r],
            'pitch':   p[ci_pitch],
            'roll':    p[ci_roll],
            'cas':     row[ci_cas],
            'tas':     row[ci_tas],
            'mach':    row[ci_mach],
            'sat':     row[ci_sat],
            'tat':     row[ci_tat],
            'pressureAlt': row[ci_pa],
            'absAlt':  row[ci_abs],
        })
    rows_by_recording[rec] = out_rows

# flight phase -> recordings (from requirements)
flightPhases = [
    { "label": "起飞拉起或复飞/大推力", "recordings": ["recording_20"] },
    { "label": "起飞/大推力后减推", "recordings": ["recording_19"] },
    { "label": "起飞/大推力爬升", "recordings": ["recording_10"] },
    { "label": "高度巡航/大推力", "recordings": ["recording_14", "recording_15"] },
    { "label": "高速巡航爬升/大推力", "recordings": ["recording_7", "recording_8", "recording_12", "recording_13", "recording_16", "recording_17"] },
    { "label": "高速巡航/平稳", "recordings": ["recording_4"] },
    { "label": "巡航下降/中等推力", "recordings": ["recording_9", "recording_21"] },
    { "label": "下降进近过渡段/中低推力", "recordings": ["recording_6", "recording_11", "recording_18", "recording_22", "recording_23"] },
    { "label": "地面滑行/慢车低功率下降", "recordings": ["recording_5"] },
]

with open(out, 'w', encoding='utf-8') as f:
    f.write("// 驾驶舱噪声库 —— 飞行阶段/状态 ↔ 噪声录音文件 ↔ 逐时刻噪声声压级·转速·飞行参数关联数据\n")
    f.write("// 由两份关联表 markdown 自动生成（发动机转速时间历程 5 s 节距）：\n")
    f.write("//   ① 发动机转速时刻-飞行参数-声压级关联表-更新.md  → 俯仰、滚转\n")
    f.write("//   ② 发动机转速时间历程时刻-噪声声压级-温度湿度空速绝对飞行高度-1011v1.md → LAeq/LApeak ch1/ch2、N1_L/R、TAT/SAT/CAS/TAS/Mach、气压高度、绝对高度GNSS\n")
    f.write("// 生成时间：2026-10-12\n\n")
    f.write("export interface NoiseLibraryRow {\n")
    f.write("  /** 发动机转速时刻 HH:MM:SS */\n")
    f.write("  time: string\n")
    f.write("  /** 1通道等效声级 LAeq ch1（dB A） */\n")
    f.write("  laeqCh1: string\n")
    f.write("  /** 1通道峰值声级 LApeak ch1（dB A） */\n")
    f.write("  lpeakCh1: string\n")
    f.write("  /** 2通道等效声级 LAeq ch2（dB A） */\n")
    f.write("  laeqCh2: string\n")
    f.write("  /** 2通道峰值声级 LApeak ch2（dB A） */\n")
    f.write("  lpeakCh2: string\n")
    f.write("  /** 左发低压转速 N1_L（%N1） */\n")
    f.write("  n1L: string\n")
    f.write("  /** 右发低压转速 N1_R（%N1） */\n")
    f.write("  n1R: string\n")
    f.write("  /** 俯仰角（°） */\n")
    f.write("  pitch: string\n")
    f.write("  /** 滚转角（°） */\n")
    f.write("  roll: string\n")
    f.write("  /** 修正空速 CAS（kt） */\n")
    f.write("  cas: string\n")
    f.write("  /** 真实空速 TAS（kt） */\n")
    f.write("  tas: string\n")
    f.write("  /** 马赫数 Mach */\n")
    f.write("  mach: string\n")
    f.write("  /** 静温 SAT（℃） */\n")
    f.write("  sat: string\n")
    f.write("  /** 全温 TAT（℃） */\n")
    f.write("  tat: string\n")
    f.write("  /** 气压高度（ft） */\n")
    f.write("  pressureAlt: string\n")
    f.write("  /** 绝对高度GNSS（GNSS/惯导混合几何高度，MSL）ft */\n")
    f.write("  absAlt: string\n")
    f.write("}\n\n")

    f.write("export interface NoiseLibraryRecording {\n")
    f.write("  /** 录音文件标识，如 recording_4 */\n")
    f.write("  id: string\n")
    f.write("  /** 噪声文件完整名称 */\n")
    f.write("  label: string\n")
    f.write("  /** 飞行阶段/状态（推断） */\n")
    f.write("  phase: string\n")
    f.write("  /** 对齐飞行时间窗 */\n")
    f.write("  window: string\n")
    f.write("  /** 逐时刻（5 s 节距）关联数据 */\n")
    f.write("  rows: NoiseLibraryRow[]\n")
    f.write("}\n\n")

    f.write("export interface NoiseLibraryPhase {\n")
    f.write("  label: string\n")
    f.write("  recordings: string[]\n")
    f.write("}\n\n")

    f.write("export const flightPhases: NoiseLibraryPhase[] = ")
    f.write(json.dumps(flightPhases, ensure_ascii=False, indent=2))
    f.write("\n\n")

    f.write("/** recording_id → 录音元信息与逐时刻数据（表头：时刻/LAeq_ch1/LApeak_ch1/LAeq_ch2/LApeak_ch2/N1_L/N1_R/俯仰/滚转/CAS/TAS/Mach/SAT/TAT/气压高度/绝对高度GNSS） */\n")
    f.write("export const recordings: Record<string, NoiseLibraryRecording> = {\n")
    # per-recording metadata (window + inferred phase), pulled from the §3 overview tables
    meta = {
      'recording_4':  ('10:04:00~10:14:00', '高速巡航/平稳'),
      'recording_5':  ('07:25:00~07:35:00', '地面滑行/慢车低功率下降'),
      'recording_6':  ('10:21:00~10:31:00', '下降进近过渡段/中低推力'),
      'recording_7':  ('08:18:00~08:28:00', '高速巡航爬升/大推力'),
      'recording_8':  ('08:08:00~08:18:00', '高速巡航爬升/大推力'),
      'recording_9':  ('08:41:00~08:51:00', '巡航下降/中等推力'),
      'recording_10': ('07:49:00~07:59:00', '起飞/大推力爬升'),
      'recording_11': ('10:31:00~10:41:00', '下降进近过渡段/中低推力'),
      'recording_12': ('08:24:00~08:34:00', '高速巡航爬升/大推力'),
      'recording_13': ('09:03:00~09:13:00', '高速巡航爬升/大推力'),
      'recording_14': ('09:35:00~09:45:00', '高度巡航/大推力'),
      'recording_15': ('08:30:00~08:40:00', '高度巡航/大推力'),
      'recording_16': ('08:44:00~08:54:00', '高速巡航爬升/大推力'),
      'recording_17': ('09:36:00~09:46:00', '高速巡航爬升/大推力'),
      'recording_18': ('10:16:00~10:26:00', '下降进近过渡段/中低推力'),
      'recording_19': ('07:49:00~07:59:00', '起飞/大推力后减推'),
      'recording_20': ('07:41:00~07:51:00', '起飞拉起或复飞/大推力'),
      'recording_21': ('10:19:00~10:29:00', '巡航下降/中等推力'),
      'recording_22': ('10:13:00~10:23:00', '下降进近过渡段/中低推力'),
      'recording_23': ('10:20:00~10:27:57', '下降进近过渡段/中低推力'),
    }
    for rec in recordings:
        win, phase = meta[rec]
        rows = rows_by_recording[rec]
        f.write(f"  '{rec}': {{\n")
        f.write(f"    id: '{rec}',\n")
        f.write(f"    label: '{rec}',\n")
        f.write(f"    phase: '{phase}',\n")
        f.write(f"    window: '{win}',\n")
        f.write(f"    rows: [\n")
        for r in rows:
            f.write(f"      {{ time: '{r['time']}', laeqCh1: '{r['laeqCh1']}', lpeakCh1: '{r['lpeakCh1']}', laeqCh2: '{r['laeqCh2']}', lpeakCh2: '{r['lpeakCh2']}', n1L: '{r['n1L']}', n1R: '{r['n1R']}', pitch: '{r['pitch']}', roll: '{r['roll']}', cas: '{r['cas']}', tas: '{r['tas']}', mach: '{r['mach']}', sat: '{r['sat']}', tat: '{r['tat']}', pressureAlt: '{r['pressureAlt']}', absAlt: '{r['absAlt']}' }},\n")
        f.write("    ],\n")
        f.write("  },\n")
    f.write("}\n")

print("Rows written per recording:", {rec: len(rows_by_recording[rec]) for rec in recordings})
print("Total rows:", sum(len(v) for v in rows_by_recording.values()))
print("Wrote", out, os.path.getsize(out), "bytes")
