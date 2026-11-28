package com.cockpit.controller;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

import javax.sql.DataSource;
import java.sql.Connection;
import java.sql.DatabaseMetaData;
import java.sql.ResultSet;
import java.sql.Statement;
import java.util.*;

@RestController
public class RootController {

    @Autowired
    private DataSource dataSource;

    @GetMapping("/")
    public Map<String, Object> index() {
        Map<String, Object> info = new LinkedHashMap<>();
        info.put("app", "Cockpit Backend");
        info.put("version", "1.0.0");
        info.put("status", "running");
        info.put("database", "SQLite (file: cockpit.db)");
        info.put("dbFile", "backend/cockpit.db");
        info.put("apiPrefix", "/api");
        info.put("llmGateway", System.getenv().getOrDefault("LLM_BASE_URL", "not-configured")
            + " (OpenAI-compatible Chat Completions)");
        info.put("llmModel", "DeepSeek-V4-Flash-0731");
        info.put("endpoints", Arrays.asList(
            "/api/dashboard",
            "/api/projects",
            "/api/module1/scenarios",
            "/api/module1/command-mappings",
            "/api/module1/interaction-logics",
            "/api/module1/timeline",
            "/api/module1/report",
            "/api/module2/issues",
            "/api/module2/events",
            "/api/module2/stats",
            "/api/module3/constraint-models",
            "/api/module3/tasks",
            "/api/module3/violations",
            "/api/module3/report",
            "/api/module4/noises",
            "/api/module4/asr-models",
            "/api/module4/snr-wer",
            "/api/module4/eval-progress",
            "/api/module5/candidates",
            "/api/module5/datasets",
            "/api/module5/radar",
            "/api/module5/batch-accuracy",
            "/api/scoring",
            "/api/scoring/source",
            "/api/scoring/generate",
            "/api/scoring/generate/batch",
            "/api/db-info"
        ));
        return info;
    }

    @GetMapping("/api/db-info")
    public List<Map<String, Object>> dbInfo() {
        List<Map<String, Object>> tables = new ArrayList<>();
        try (Connection conn = dataSource.getConnection()) {
            DatabaseMetaData meta = conn.getMetaData();
            try (ResultSet rs = meta.getTables(null, "PUBLIC", "%", new String[]{"TABLE"})) {
                while (rs.next()) {
                    String tableName = rs.getString("TABLE_NAME");
                    Map<String, Object> tableInfo = new LinkedHashMap<>();
                    tableInfo.put("tableName", tableName);

                    List<Map<String, String>> columns = new ArrayList<>();
                    try (ResultSet cols = meta.getColumns(null, "PUBLIC", tableName, null)) {
                        while (cols.next()) {
                            Map<String, String> col = new LinkedHashMap<>();
                            col.put("name", cols.getString("COLUMN_NAME"));
                            col.put("type", cols.getString("TYPE_NAME"));
                            col.put("size", String.valueOf(cols.getInt("COLUMN_SIZE")));
                            columns.add(col);
                        }
                    }
                    tableInfo.put("columns", columns);

                    try (Statement stmt = conn.createStatement();
                         ResultSet cntRs = stmt.executeQuery("SELECT COUNT(*) FROM " + tableName)) {
                        if (cntRs.next()) {
                            tableInfo.put("rowCount", cntRs.getInt(1));
                        }
                    }
                    tableInfo.put("module", moduleOf(tableName));
                    tables.add(tableInfo);
                }
            }
        } catch (Exception e) {
            Map<String, Object> err = new LinkedHashMap<>();
            err.put("error", e.getMessage());
            tables.add(err);
        }
        return tables;
    }

    private String moduleOf(String tableName) {
        if (tableName.startsWith("M1_")) return "Module1 - 多模态交互逻辑建模";
        if (tableName.startsWith("M2_")) return "Module2 - 规范符合性检查";
        if (tableName.startsWith("M3_")) return "Module3 - 交互约束求解器";
        if (tableName.startsWith("M4_")) return "Module4 - ASR模型评估";
        if (tableName.startsWith("M5_")) return "Module5 - 模型选型决策";
        if (tableName.startsWith("SYS_")) return "Dashboard - 系统概览";
        return "Other";
    }
}
