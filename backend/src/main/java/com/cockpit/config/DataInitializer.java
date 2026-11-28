package com.cockpit.config;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.CommandLineRunner;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.datasource.init.ResourceDatabasePopulator;
import org.springframework.stereotype.Component;

import javax.sql.DataSource;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.Statement;

/**
 * 首次启动时自动加载演示数据。
 * 如果数据库已有数据（sys_metrics 表非空），则跳过加载。
 */
@Component
public class DataInitializer implements CommandLineRunner {

    private static final Logger log = LoggerFactory.getLogger(DataInitializer.class);

    @Autowired
    private DataSource dataSource;

    @Override
    public void run(String... args) throws Exception {
        // Enable SQLite WAL mode and performance pragmas for faster batch inserts
        optimizeSqlite();

        if (isDataAlreadySeeded()) {
            log.info("演示数据已存在，跳过初始化。");
            return;
        }

        log.info("首次启动，正在加载演示数据...");
        try {
            ResourceDatabasePopulator populator = new ResourceDatabasePopulator();
            populator.addScript(new ClassPathResource("db/data.sql"));
            populator.addScript(new ClassPathResource("db/scenario_data.sql"));
            populator.setContinueOnError(false);
            populator.populate(dataSource.getConnection());
            log.info("演示数据加载完成。");
        } catch (Exception e) {
            log.error("演示数据加载失败: {}", e.getMessage());
        }
    }

    /**
     * Apply SQLite performance pragmas for faster batch writes.
     * WAL mode allows concurrent reads during writes, and synchronous=NORMAL
     * reduces fsync calls while maintaining safety.
     */
    private void optimizeSqlite() {
        try (Connection conn = dataSource.getConnection();
             Statement stmt = conn.createStatement()) {
            stmt.execute("PRAGMA journal_mode=WAL");
            stmt.execute("PRAGMA synchronous=NORMAL");
            stmt.execute("PRAGMA cache_size=-8000");  // 8MB cache
            stmt.execute("PRAGMA temp_store=MEMORY");
            stmt.execute("PRAGMA busy_timeout=5000");
            log.info("SQLite performance pragmas applied (WAL mode, NORMAL sync, 8MB cache).");
        } catch (Exception e) {
            log.warn("Could not set SQLite pragmas: {}", e.getMessage());
        }
    }

    private boolean isDataAlreadySeeded() {
        try (Connection conn = dataSource.getConnection();
             Statement stmt = conn.createStatement();
             ResultSet rs = stmt.executeQuery("SELECT COUNT(*) FROM sys_metrics")) {
            if (rs.next()) {
                int count = rs.getInt(1);
                return count > 0;
            }
        } catch (Exception e) {
            // 表可能还不存在（第一次运行时 schema.sql 在此之前执行）
            log.debug("检查已存在数据时出错（可能表尚未创建）: {}", e.getMessage());
        }
        return false;
    }
}
