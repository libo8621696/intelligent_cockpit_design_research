package com.cockpit.controller;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 模块7「驾驶舱噪声库」数据接口。
 *
 * 所有数据均持久化在 SQLite 的 noise_library_phase / noise_library_recording /
 * noise_library_row 表中（种子数据见 db/noise_library_data.sql，由项目根
 * gen_noise_db.py 从两份关联表 markdown + wav 音频自动生成）。
 *
 * 接口：
 *   GET /api/noise-library/phases        → 飞行阶段/状态列表（含每阶段可选录音）
 *   GET /api/noise-library/recordings    → 全部录音元信息
 *   GET /api/noise-library/{recordingId} → 某段录音的 18 列数据（首列为全局唯一序号ID seq）
 *
 * 音频片段本身由 NoiseLibraryWebConfig 以静态资源方式挂载在 /audio/noise/**：
 *   /audio/noise/recording_X_ch1/recording_X_ch1_segNNNN.wav
 * 频谱分析图（A 计权时间历程 / LAmax 1/3 倍频程谱 / LAmax 窄带谱）由
 * tools/noise_spectrum/plot_noise_clip.py 预生成为 png，挂在 /spectra/noise/**：
 *   /spectra/noise/recording_X_chY/recording_X_chY_segNNNN/
 *       LAmax_with_time.png | SPLA_at_LAmax_time.png | SPLA_narrowband.png
 * 接口在每行的 ch1Spectrum / ch2Spectrum 中直接返回该片段对应的
 * /spectra/noise/<目录>/<片段名>/ 前缀，前端「频谱分析」新页面据此拼接三张图。
 */
@RestController
@RequestMapping("/api/noise-library")
public class NoiseLibraryController {

    @Autowired
    private JdbcTemplate jdbcTemplate;

    /** 飞行阶段 → 可选录音文件（保序，与需求 §3 一致）。 */
    @GetMapping("/phases")
    public Map<String, Object> phases() {
        Map<String, Object> result = new LinkedHashMap<>();
        // noise_library_phase 行数 = recording 表 phase 去重后的阶段数
        List<Map<String, Object>> phaseList = jdbcTemplate.query(
                "SELECT id, label, sort_order FROM noise_library_phase ORDER BY sort_order ASC",
                (rs, i) -> {
                    Map<String, Object> m = new LinkedHashMap<>();
                    m.put("id", rs.getInt("id"));
                    m.put("label", rs.getString("label"));
                    m.put("sortOrder", rs.getInt("sort_order"));
                    return m;
                });
        for (Map<String, Object> phase : phaseList) {
            String label = (String) phase.get("label");
            List<String> recs = jdbcTemplate.queryForList(
                    "SELECT id FROM noise_library_recording WHERE phase = ? ORDER BY id ASC",
                    String.class, label);
            phase.put("recordings", recs);
        }
        result.put("code", 200);
        result.put("msg", "success");
        result.put("data", phaseList);
        return result;
    }

    /** 全部录音元信息。 */
    @GetMapping("/recordings")
    public Map<String, Object> recordings() {
        List<Map<String, Object>> list = jdbcTemplate.query(
                "SELECT id, label, phase, align_window_start, align_window_end, clip_base_url " +
                        "FROM noise_library_recording " +
                        "ORDER BY CAST(substr(id, 11) AS INTEGER) ASC, id ASC",
                (rs, i) -> {
                    Map<String, Object> m = new LinkedHashMap<>();
                    m.put("id", rs.getString("id"));
                    m.put("label", rs.getString("label"));
                    m.put("phase", rs.getString("phase"));
                    m.put("windowStart", rs.getString("align_window_start"));
                    m.put("windowEnd", rs.getString("align_window_end"));
                    m.put("clipBaseUrl", rs.getString("clip_base_url"));
                    return m;
                });
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("code", 200);
        result.put("msg", "success");
        result.put("data", list);
        return result;
    }

    /** 某段录音的 18 列数据（首列 seq_id 为全局唯一序号ID，含音频片段链接与频谱图前缀）。 */
    @GetMapping("/{recordingId}")
    public Map<String, Object> recordingRows(@PathVariable String recordingId) {
        Map<String, Object> result = new LinkedHashMap<>();
        Map<String, Object> meta = jdbcTemplate.query(
                "SELECT id, label, phase, align_window_start, align_window_end " +
                        "FROM noise_library_recording WHERE id = ?",
                new Object[]{recordingId},
                rs -> {
                    if (!rs.next()) {
                        return null;
                    }
                    Map<String, Object> m = new LinkedHashMap<>();
                    m.put("id", rs.getString("id"));
                    m.put("label", rs.getString("label"));
                    m.put("phase", rs.getString("phase"));
                    m.put("windowStart", rs.getString("align_window_start"));
                    m.put("windowEnd", rs.getString("align_window_end"));
                    return m;
                });
        if (meta == null) {
            result.put("code", 404);
            result.put("msg", "recording not found: " + recordingId);
            result.put("data", null);
            return result;
        }

        List<Map<String, Object>> rows = jdbcTemplate.query(
                "SELECT seq_id, seq_no, time_label, ch1_audio, laeq_ch1, lpeak_ch1, ch2_audio, laeq_ch2, lpeak_ch2, " +
                        "n1_l, n1_r, pitch, roll, cas, tas, mach, sat, tat, pressure_alt, abs_alt " +
                        "FROM noise_library_row WHERE recording_id = ? ORDER BY seq_id ASC",
                new Object[]{recordingId},
                (rs, i) -> {
                    Map<String, Object> m = new LinkedHashMap<>();
                    // 表格首列：全局唯一序号ID（展示用）
                    m.put("seq", rs.getInt("seq_id"));
                    // 表内行序：用于片段编号 segNNNN 与音频时刻对齐（非展示列）
                    m.put("rowNo", rs.getInt("seq_no"));
                    m.put("time", rs.getString("time_label"));
                    String ch1Audio = rs.getString("ch1_audio");
                    String ch2Audio = rs.getString("ch2_audio");
                    m.put("ch1Audio", ch1Audio);
                    m.put("laeqCh1", rs.getString("laeq_ch1"));
                    m.put("lpeakCh1", rs.getString("lpeak_ch1"));
                    m.put("ch2Audio", ch2Audio);
                    m.put("laeqCh2", rs.getString("laeq_ch2"));
                    m.put("lpeakCh2", rs.getString("lpeak_ch2"));
                    // 频谱分析新页面的三张图前缀（最后一行无片段时为 null）
                    m.put("ch1Spectrum", spectrumUrl(ch1Audio));
                    m.put("ch2Spectrum", spectrumUrl(ch2Audio));
                    m.put("n1L", rs.getString("n1_l"));
                    m.put("n1R", rs.getString("n1_r"));
                    m.put("pitch", rs.getString("pitch"));
                    m.put("roll", rs.getString("roll"));
                    m.put("cas", rs.getString("cas"));
                    m.put("tas", rs.getString("tas"));
                    m.put("mach", rs.getString("mach"));
                    m.put("sat", rs.getString("sat"));
                    m.put("tat", rs.getString("tat"));
                    m.put("pressureAlt", rs.getString("pressure_alt"));
                    m.put("absAlt", rs.getString("abs_alt"));
                    return m;
                });

        Map<String, Object> data = new LinkedHashMap<>();
        data.put("recording", meta);
        data.put("rows", rows);
        result.put("code", 200);
        result.put("msg", "success");
        result.put("data", data);
        return result;
    }

    /**
     * 由音频片段 URL 推出该片段的频谱图前缀（目录/片段名与 wav 一一对应）。
     *
     * 例：/audio/noise/recording_4_ch1/recording_4_ch1_seg0003.wav
     *   → /spectra/noise/recording_4_ch1/recording_4_ch1_seg0003
     * 前端再拼接 /LAmax_with_time.png、/SPLA_at_LAmax_time.png、/SPLA_narrowband.png。
     * 图片由 tools/noise_spectrum/plot_noise_clip.py 预生成到 backend/spectrum_plots/，
     * 再由 NoiseLibraryWebConfig 挂载为 /spectra/noise/**。
     */
    private static String spectrumUrl(String audioUrl) {
        if (audioUrl == null || audioUrl.trim().isEmpty()) {
            return null;
        }
        String path = audioUrl;
        if (path.startsWith("/audio/noise/")) {
            path = path.substring("/audio/noise/".length());
        } else if (path.startsWith("/")) {
            path = path.substring(1);
        }
        if (path.toLowerCase().endsWith(".wav")) {
            path = path.substring(0, path.length() - 4);
        }
        return "/spectra/noise/" + path;
    }
}
