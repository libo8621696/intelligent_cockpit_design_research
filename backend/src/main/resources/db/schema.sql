-- ============================================================
-- 民用飞机智能驾驶舱交互设计工具平台 - 数据库 Schema
-- 使用 CREATE TABLE IF NOT EXISTS 确保数据持久化
-- ============================================================

CREATE TABLE IF NOT EXISTS projects (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL DEFAULT '',
  aircraft_model TEXT DEFAULT '',
  objective TEXT DEFAULT '',
  description TEXT DEFAULT '',
  phase TEXT DEFAULT '',
  manager TEXT DEFAULT '',
  operator TEXT DEFAULT '',
  created_at TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS sys_metrics (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  label TEXT NOT NULL,
  value TEXT NOT NULL,
  color TEXT NOT NULL,
  icon TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS m1_scenario (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  category TEXT,
  code TEXT,
  sub_scenario TEXT,
  scenario_desc TEXT,
  scenario_elements TEXT,
  flight_phase TEXT,
  flight_env TEXT,
  aircraft_status TEXT,
  crew_involved TEXT,
  related_participants TEXT,
  aircraft_systems TEXT,
  interaction_activities TEXT,
  interaction_constraints TEXT,
  interaction_commands TEXT,
  cmd_response_time REAL,
  cmd_accuracy INTEGER,
  touch_response_time REAL,
  touch_accuracy INTEGER,
  perception_response_time REAL,
  perception_accuracy INTEGER
);

CREATE TABLE IF NOT EXISTS m1_conflict (
  id TEXT PRIMARY KEY,
  conflict_type TEXT NOT NULL,
  severity TEXT NOT NULL,
  severity_reason TEXT NOT NULL,
  modal_a TEXT NOT NULL,
  modal_b TEXT NOT NULL,
  description TEXT,
  occurrence_time TEXT NOT NULL,
  flight_phase TEXT NOT NULL DEFAULT '巡航',
  reaction_time_ms INTEGER,
  status TEXT NOT NULL DEFAULT '待消解'
);

CREATE TABLE IF NOT EXISTS m1_strategy (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  description TEXT NOT NULL,
  effectiveness INTEGER NOT NULL,
  latency TEXT NOT NULL,
  applicable TEXT NOT NULL,
  color TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS m1_timeline (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  scenario_id INTEGER NOT NULL,
  time_offset REAL NOT NULL,
  modality TEXT NOT NULL,
  event_count INTEGER NOT NULL,
  event_type TEXT,
  description TEXT
);

CREATE TABLE IF NOT EXISTS m1_interaction_logic (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  scenario_id INTEGER NOT NULL,
  flight_phase TEXT,
  voice_logic TEXT,
  touch_logic TEXT,
  perception_logic TEXT,
  unified_command TEXT,
  logic_status TEXT,
  human_machine_role TEXT
);

CREATE TABLE IF NOT EXISTS m1_command_mapping (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  command_id TEXT NOT NULL,
  interaction_command TEXT,
  flight_phase TEXT,
  voice_representation TEXT,
  voice_interaction_action TEXT,
  voice_interaction_result TEXT,
  touch_representation TEXT,
  touch_interaction_action TEXT,
  touch_interaction_result TEXT,
  perception_representation TEXT,
  perception_interaction_action TEXT,
  perception_interaction_result TEXT,
  primary_modal TEXT,
  fallback_modal TEXT,
  applicable_condition TEXT
);

CREATE TABLE IF NOT EXISTS m2_issue (
  id TEXT PRIMARY KEY,
  file_name TEXT NOT NULL,
  line_no INTEGER NOT NULL,
  type TEXT NOT NULL,
  description TEXT NOT NULL,
  severity TEXT NOT NULL,
  rule_id TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS m2_event (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_time TEXT NOT NULL,
  type TEXT NOT NULL,
  description TEXT NOT NULL,
  severity TEXT NOT NULL,
  color TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS m3_constraint_model (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  version TEXT NOT NULL,
  rules INTEGER NOT NULL,
  status TEXT NOT NULL,
  coverage INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS m3_task (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  avatar TEXT NOT NULL,
  phase TEXT NOT NULL,
  progress INTEGER NOT NULL DEFAULT 0,
  violations INTEGER NOT NULL DEFAULT 0,
  color TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS m3_violation (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  violation_time TEXT NOT NULL,
  rule_id TEXT NOT NULL,
  description TEXT NOT NULL,
  severity TEXT NOT NULL,
  task_id TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS m4_noise (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  snr INTEGER NOT NULL,
  freq_range TEXT NOT NULL,
  samples INTEGER NOT NULL,
  category TEXT NOT NULL,
  level TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS m4_asr_model (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  type TEXT NOT NULL,
  params TEXT NOT NULL,
  lang TEXT NOT NULL,
  finetuned INTEGER NOT NULL DEFAULT 0,
  wer REAL NOT NULL,
  latency INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS m4_snr_wer (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  snr INTEGER NOT NULL,
  wl REAL NOT NULL,
  aa REAL NOT NULL,
  cc REAL NOT NULL,
  ds REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS m4_eval_progress (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  batch_name TEXT NOT NULL,
  processed INTEGER NOT NULL,
  wer REAL NOT NULL,
  cer REAL NOT NULL,
  rtf REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS m5_candidate (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  type TEXT NOT NULL,
  task TEXT NOT NULL,
  accuracy REAL NOT NULL,
  latency INTEGER NOT NULL,
  power REAL NOT NULL,
  size_mb TEXT NOT NULL,
  status TEXT NOT NULL,
  color TEXT NOT NULL,
  precision_val REAL NOT NULL,
  recall_val REAL NOT NULL,
  f1 REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS m5_dataset (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  samples INTEGER NOT NULL,
  classes INTEGER NOT NULL,
  source TEXT NOT NULL,
  status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS m5_radar_metric (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  metric TEXT NOT NULL,
  m_a INTEGER NOT NULL,
  m_b INTEGER NOT NULL,
  m_c INTEGER NOT NULL,
  m_d INTEGER NOT NULL,
  m_h INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS m5_batch_accuracy (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  batch_name TEXT NOT NULL,
  resnet REAL NOT NULL,
  vit REAL NOT NULL,
  yolo REAL NOT NULL,
  tiny_alert REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS scene_scoring (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id TEXT NOT NULL,
  row_no TEXT NOT NULL,
  visual_score INTEGER,
  voice_score INTEGER,
  brief_basis TEXT,
  task_type TEXT,
  leaf_node TEXT,
  evidence TEXT,
  updated_at TEXT
);

-- 模块6「语音视觉通道分配一致性分析工具」数据源：每个项目一份，
-- 保存用户导入的文件名、任务场景行数据（JSON）与通道分配准则（JSON），
-- 使刷新/返回主控台不丢数据，且其他用户登录后也能看到同一份数据。
CREATE TABLE IF NOT EXISTS scene_scoring_source (
  project_id TEXT PRIMARY KEY,
  file_name TEXT,
  rows_json TEXT,
  criteria_json TEXT,
  updated_at TEXT
);

-- ============================================================
-- 模块7「驾驶舱噪声库」—— 永久保存在 SQLite 中
-- 飞行阶段/状态 ↔ 录音文件 ↔ 逐时刻 18 列关联数据（含 1/2 通道噪声音频片段链接）
-- 2026-10-14 起：数据不再来自前端静态文件，改由后端 SQLite 提供。
-- 音频片段切分见项目根 gen_noise_db.py（backend/noise_clips/recording_X_chY/）。
-- ============================================================

-- 飞行阶段/状态（保持需求 §3 的顺序）
CREATE TABLE IF NOT EXISTS noise_library_phase (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  label TEXT NOT NULL UNIQUE,
  sort_order INTEGER NOT NULL DEFAULT 0
);

-- 每一段录音（对应 NOISE_recording_X 及其两个通道的 wav）
CREATE TABLE IF NOT EXISTS noise_library_recording (
  id TEXT PRIMARY KEY,
  label TEXT NOT NULL,
  phase TEXT DEFAULT '',
  align_window_start TEXT DEFAULT '',
  align_window_end TEXT DEFAULT '',
  clip_base_url TEXT DEFAULT ''
);

-- 逐时刻数据行（18 列）：
--   序号ID（seq_id，全局唯一） | 1通道噪声音频片段 | 1通道等效声级 | 1通道峰值声级 | 2通道噪声音频片段 | 2通道等效声级 | 2通道峰值声级
--   | 左发低压转速N1_L | 右发低压转速N1_R | 俯仰 | 滚转 | 修正空速CAS | 真实空速TAS | 马赫数Mach
--   | 静温SAT | 全温TAT | 气压高度 | 绝对高度GNSS
-- ch1_audio / ch2_audio 为后端静态资源 URL（/audio/noise/...），最后一行无片段为 NULL（前端显示 "-"）。
--
-- 2026-10-19：主界面首列由「时刻」改为「序号ID」。
--   seq_id  —— 全部 noise_library_row 行中全局连续且唯一（1..2376），是表格展示与行定位的唯一键；
--   seq_no  —— 表内行序（每段录音内 1..N，用于片段号 segNNNN 与音频切片对齐）；
--   time_label —— 录音对齐时刻（HH:MM:SS），保留用于音频片段与飞行参数的时刻对齐（非表格列）。
CREATE TABLE IF NOT EXISTS noise_library_row (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  seq_id INTEGER NOT NULL,
  recording_id TEXT NOT NULL,
  seq_no INTEGER NOT NULL,
  time_label TEXT NOT NULL,
  ch1_audio TEXT,
  laeq_ch1 TEXT,
  lpeak_ch1 TEXT,
  ch2_audio TEXT,
  laeq_ch2 TEXT,
  lpeak_ch2 TEXT,
  n1_l TEXT,
  n1_r TEXT,
  pitch TEXT,
  roll TEXT,
  cas TEXT,
  tas TEXT,
  mach TEXT,
  sat TEXT,
  tat TEXT,
  pressure_alt TEXT,
  abs_alt TEXT,
  UNIQUE (recording_id, seq_no),
  UNIQUE (seq_id)
);

-- 2026-10-19 升级兼容：老库的 noise_library_row 没有 seq_id 列。schema.sql 因 CREATE TABLE
-- IF NOT EXISTS 不会自动补列，故由 NoiseLibraryDataSeeder 启动时检测并执行
--   ALTER TABLE noise_library_row ADD COLUMN seq_id INTEGER
-- 再用 db/noise_library_data.sql（含 seq_id 与 DELETE）重新装载，exec_sql 不会失败。
-- 补列无法带 UNIQUE 约束，因此另由 seeder 在数据装载后补建
--   uq_noise_library_row_seq_id 唯一索引，在数据库层面强制「每行序号ID唯一」。
-- （不能写在本文件中：schema.sql 先于 seeder 执行，老库此时尚无 seq_id 列会报错。）
-- 新库的 UNIQUE (seq_id) 表约束已提供同等保证。
CREATE INDEX IF NOT EXISTS idx_noise_library_row_recording ON noise_library_row (recording_id, seq_no);
