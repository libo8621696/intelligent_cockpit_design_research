package com.cockpit.config;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.servlet.config.annotation.ResourceHandlerRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

import java.io.File;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;

/**
 * 模块7「驾驶舱噪声库」静态资源挂载。
 *
 * 切分好的 wav 片段位于 backend/noise_clips/recording_X_chY/ 目录，
 * 通过 http 暴露为 /audio/noise/** 以便前端 <audio> 标签 / 进度条直接播放：
 *   GET /audio/noise/recording_X_ch1/recording_X_ch1_seg0001.wav
 *
 * 频谱分析结果图（由 tools/noise_spectrum/plot_noise_clip.py 预生成）位于
 * backend/spectrum_plots/recording_X_chY/recording_X_chY_segNNNN/，
 * 暴露为 /spectra/noise/**，供「噪声音频片段频谱分析」新页面展示：
 *   GET /spectra/noise/recording_X_ch1/recording_X_ch1_seg0001/LAmax_with_time.png
 *   GET /spectra/noise/recording_X_ch1/recording_X_ch1_seg0001/SPLA_at_LAmax_time.png
 *   GET /spectra/noise/recording_X_ch1/recording_X_ch1_seg0001/SPLA_narrowband.png
 *
 * 目录定位顺序（兼容从项目根或 backend/ 目录启动）：
 *   1）系统属性/环境变量 cockpit.noise.clip-dir / cockpit.noise.spectrum-dir
 *   2）当前工作目录下 noise_clips/、spectrum_plots/
 *   3）当前工作目录下 backend/noise_clips/、backend/spectrum_plots/
 * 找不到时仅告警（接口数据仍在，资源 404，便于诊断），不阻断启动。
 */
@Configuration
public class NoiseLibraryWebConfig implements WebMvcConfigurer {

    private static final Logger log = LoggerFactory.getLogger(NoiseLibraryWebConfig.class);

    @Value("${cockpit.noise.clip-dir:}")
    private String clipDirOverride;

    @Value("${cockpit.noise.spectrum-dir:}")
    private String spectrumDirOverride;

    @Override
    public void addResourceHandlers(ResourceHandlerRegistry registry) {
        String clipDir = resolveDir(clipDirOverride, "noise_clips");
        if (clipDir == null) {
            log.warn("[NoiseLibrary] 未找到 noise_clips 目录，/audio/noise/** 将 404。"
                    + "请将切分好的片段放到 backend/noise_clips/ 下，或用 -Dcockpit.noise.clip-dir=... 指定。");
        } else {
            // 归一为以 / 结尾的 file: URL（ResourceHandler 要求以 / 结尾）
            String location = "file:" + clipDir.replace(File.separatorChar, '/') + "/";
            registry.addResourceHandler("/audio/noise/**")
                    .addResourceLocations(location);
            log.info("[NoiseLibrary] 音频静态资源挂载：/audio/noise/** -> {}", location);
        }

        String spectrumDir = resolveDir(spectrumDirOverride, "spectrum_plots");
        if (spectrumDir == null) {
            log.warn("[NoiseLibrary] 未找到 spectrum_plots 目录，/spectra/noise/** 将 404。"
                    + "运行 python3 tools/noise_spectrum/plot_noise_clip.py --all 生成，"
                    + "或用 -Dcockpit.noise.spectrum-dir=... 指定。");
        } else {
            String location = "file:" + spectrumDir.replace(File.separatorChar, '/') + "/";
            registry.addResourceHandler("/spectra/noise/**")
                    .addResourceLocations(location);
            log.info("[NoiseLibrary] 频谱图静态资源挂载：/spectra/noise/** -> {}", location);
        }
    }

    /** 解析静态资源目录：显式指定 → cwd/<name> → cwd/backend/<name> → cwd/../<name>。 */
    private String resolveDir(String override, String dirName) {
        if (override != null && !override.trim().isEmpty()) {
            Path p = Paths.get(override.trim()).toAbsolutePath();
            if (Files.isDirectory(p)) {
                return p.toString();
            }
            log.warn("[NoiseLibrary] 指定的 {} 目录不存在: {}", dirName, p);
        }
        Path cwd = Paths.get("").toAbsolutePath();
        Path[] candidates = {
                cwd.resolve(dirName),
                cwd.resolve("backend").resolve(dirName),
                cwd.resolve("..").resolve(dirName),
        };
        for (Path p : candidates) {
            if (Files.isDirectory(p)) {
                return p.toAbsolutePath().normalize().toString();
            }
        }
        return null;
    }
}
