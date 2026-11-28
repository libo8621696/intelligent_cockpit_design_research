package com.cockpit.config;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.CommandLineRunner;
import org.springframework.core.annotation.Order;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.datasource.init.ResourceDatabasePopulator;
import org.springframework.stereotype.Component;

import javax.sql.DataSource;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.Statement;

/**
 * 模块7「驾驶舱噪声库」种子数据装载。
 *
 * 数据源：db/noise_library_data.sql（由项目根 gen_noise_db.py 从两份关联表 markdown
 * 自动生成，含飞行阶段/录音/逐时刻 18 列与音频片段链接）。
 *
 * 幂等策略：
 *   1) 老库升级：noise_library_row 若缺 seq_id 列（2026-10-19 前建库），先 ALTER 补列，
 *      再装载新种子 SQL（SQL 中自带 DELETE，等于用「序号ID」新版数据整体替换）；
 *   2) 数据齐全且已含 seq_id 时仅在表空时装载，避免每次启动都 DELETE + 重建。
 *
 * 注：频谱图（2026-10-20 新增的 /spectra/noise/**）不需要改表——图片 URL 由后端按
 * 「音频片段 URL → /spectra/noise/<同目录>/<同片段名>/」规则即时推导，
 * 因此本类与 schema.sql 对本功能无需改动。
 */
@Component
@Order(2) // 在 DataInitializer 之后执行，避免与演示数据初始化顺序冲突
public class NoiseLibraryDataSeeder implements CommandLineRunner {

    private static final Logger log = LoggerFactory.getLogger(NoiseLibraryDataSeeder.class);

    @Autowired
    private DataSource dataSource;

    @Override
    public void run(String... args) throws Exception {
        if (!isNoiseLibrarySeeded()) {
            loadSeed();
            return;
        }
        if (!hasColumn("noise_library_row", "seq_id")) {
            // 2026-10-19 前的老库：补列（种子 SQL 以 DELETE 开头，随后整表替换为全局唯一序号）
            log.info("[NoiseLibrary] 检测到旧版 noise_library_row（缺 seq_id 列），升级为「序号ID」结构并重新装载数据。");
            try (Connection conn = dataSource.getConnection();
                 Statement stmt = conn.createStatement()) {
                stmt.execute("ALTER TABLE noise_library_row ADD COLUMN seq_id INTEGER");
                stmt.execute("CREATE INDEX IF NOT EXISTS idx_noise_library_row_recording "
                        + "ON noise_library_row (recording_id, seq_no)");
            }
            loadSeed();
            ensureSeqIdUniqueIndex();
            return;
        }
        if (isSeqIdIncomplete()) {
            // 列已补但未写入有效序号（旧 ALTER 迁移 / 旧种子 SQL 遗留）：重载新种子 SQL 补齐
            log.info("[NoiseLibrary] noise_library_row.seq_id 存在空值或重复，重新装载「序号ID」种子数据。");
            loadSeed();
            ensureSeqIdUniqueIndex();
            return;
        }
        ensureSeqIdUniqueIndex();
        log.info("[NoiseLibrary] 噪声库数据已存在（noise_library_row 非空且含 seq_id），跳过装载。");
    }

    /**
     * 保证 seq_id 由数据库层面强制唯一。
     *
     * 老库执行 ALTER TABLE ADD COLUMN 时无法同时加 UNIQUE 约束，故在数据装载完成后补建
     * 唯一索引（新库由 schema.sql 的 UNIQUE (seq_id) 约束保证，IF NOT EXISTS 不重复创建）。
     */
    private void ensureSeqIdUniqueIndex() {
        try (Connection conn = dataSource.getConnection();
             Statement stmt = conn.createStatement()) {
            stmt.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_noise_library_row_seq_id "
                    + "ON noise_library_row (seq_id)");
        } catch (Exception e) {
            log.warn("[NoiseLibrary] 建立 seq_id 唯一索引失败（可能存在重复序号）: {}", e.getMessage());
        }
    }

    private void loadSeed() {
        try {
            ResourceDatabasePopulator populator = new ResourceDatabasePopulator();
            populator.addScript(new ClassPathResource("db/noise_library_data.sql"));
            populator.setContinueOnError(false);
            populator.populate(dataSource.getConnection());
            log.info("[NoiseLibrary] 噪声库种子数据装载完成。");
        } catch (Exception e) {
            // 资源文件缺失时（老构建未打包新 SQL），仅告警不阻断启动
            log.error("[NoiseLibrary] 噪声库种子数据装载失败: {}", e.getMessage());
        }
    }

    /** 表是否存在且含指定列（PRAGMA table_info）。 */
    private boolean hasColumn(String table, String column) {
        try (Connection conn = dataSource.getConnection();
             Statement stmt = conn.createStatement();
             ResultSet rs = stmt.executeQuery("PRAGMA table_info(" + table + ")")) {
            while (rs.next()) {
                if (column.equalsIgnoreCase(rs.getString("name"))) {
                    return true;
                }
            }
        } catch (Exception e) {
            log.debug("[NoiseLibrary] 查询列信息失败（可能表尚不存在）: {}", e.getMessage());
        }
        return false;
    }

    /** seq_id 是否存在空值或重复（老库迁移遗留 / 旧种子 SQL 未写入序号）。 */
    private boolean isSeqIdIncomplete() {
        try (Connection conn = dataSource.getConnection();
             Statement stmt = conn.createStatement();
             ResultSet rs = stmt.executeQuery(
                     "SELECT COUNT(*) AS total, COUNT(DISTINCT seq_id) AS uniq, "
                             + "SUM(CASE WHEN seq_id IS NULL THEN 1 ELSE 0 END) AS nulls FROM noise_library_row")) {
            if (rs.next()) {
                return rs.getInt("nulls") > 0 || rs.getInt("uniq") != rs.getInt("total");
            }
        } catch (Exception e) {
            log.debug("[NoiseLibrary] 检查 seq_id 完整性失败: {}", e.getMessage());
        }
        return false;
    }

    private boolean isNoiseLibrarySeeded() {
        try (Connection conn = dataSource.getConnection();
             Statement stmt = conn.createStatement();
             ResultSet rs = stmt.executeQuery("SELECT COUNT(*) FROM noise_library_row")) {
            if (rs.next()) {
                return rs.getInt(1) > 0;
            }
        } catch (Exception e) {
            // 表可能尚未创建（schema.sql 在此之后才执行或执行失败）
            log.debug("[NoiseLibrary] 检查噪声库数据时出错（可能表尚不存在）: {}", e.getMessage());
        }
        return false;
    }
}
