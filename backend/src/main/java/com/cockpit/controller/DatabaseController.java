package com.cockpit.controller;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import javax.sql.DataSource;
import java.sql.*;
import java.util.*;

@RestController
@RequestMapping("/api/database")
public class DatabaseController {

    @Autowired
    private DataSource dataSource;

    @GetMapping("/tables")
    public List<Map<String, Object>> getTables() throws SQLException {
        List<Map<String, Object>> tables = new ArrayList<>();
        String sql = "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name";
        try (Connection conn = dataSource.getConnection();
             Statement stmt = conn.createStatement();
             ResultSet rs = stmt.executeQuery(sql)) {
            while (rs.next()) {
                String tableName = rs.getString("name");
                Map<String, Object> table = new LinkedHashMap<>();
                table.put("name", tableName);
                table.put("columns", getColumns(conn, tableName));
                table.put("rowCount", getRowCount(conn, tableName));
                tables.add(table);
            }
        }
        return tables;
    }

    @GetMapping("/tables/{tableName}")
    public Map<String, Object> getTableData(
            @PathVariable String tableName,
            @RequestParam(defaultValue = "1") int page,
            @RequestParam(defaultValue = "50") int size) throws SQLException {
        Map<String, Object> result = new LinkedHashMap<>();
        try (Connection conn = dataSource.getConnection()) {
            List<Map<String, String>> columns = getColumns(conn, tableName);
            result.put("columns", columns);

            int offset = (page - 1) * size;
            String dataSql = "SELECT rowid, * FROM \"" + tableName + "\" LIMIT " + size + " OFFSET " + offset;
            List<Map<String, Object>> rows = new ArrayList<>();
            try (Statement stmt = conn.createStatement();
                 ResultSet rs = stmt.executeQuery(dataSql)) {
                ResultSetMetaData meta = rs.getMetaData();
                while (rs.next()) {
                    Map<String, Object> row = new LinkedHashMap<>();
                    row.put("_rowid", rs.getInt("rowid"));
                    for (int i = 2; i <= meta.getColumnCount(); i++) {
                        row.put(meta.getColumnName(i), rs.getObject(i));
                    }
                    rows.add(row);
                }
            }
            result.put("rows", rows);
            result.put("totalRows", getRowCount(conn, tableName));
        }
        return result;
    }

    @PutMapping("/tables/{tableName}/row/{rowid}")
    public Map<String, Object> updateRow(
            @PathVariable String tableName,
            @PathVariable int rowid,
            @RequestBody Map<String, Object> data) throws SQLException {
        if (data.isEmpty()) {
            throw new IllegalArgumentException("No fields to update");
        }
        StringBuilder setClause = new StringBuilder();
        List<Object> values = new ArrayList<>();
        for (Map.Entry<String, Object> entry : data.entrySet()) {
            if ("_rowid".equals(entry.getKey())) continue;
            if (setClause.length() > 0) setClause.append(", ");
            setClause.append("\"").append(entry.getKey()).append("\" = ?");
            values.add(entry.getValue());
        }
        values.add(rowid);
        String sql = "UPDATE \"" + tableName + "\" SET " + setClause + " WHERE rowid = ?";

        try (Connection conn = dataSource.getConnection();
             PreparedStatement ps = conn.prepareStatement(sql)) {
            for (int i = 0; i < values.size(); i++) {
                ps.setObject(i + 1, values.get(i));
            }
            ps.executeUpdate();
        }
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("success", true);
        return result;
    }

    @PostMapping("/tables/{tableName}/row")
    public Map<String, Object> insertRow(
            @PathVariable String tableName,
            @RequestBody Map<String, Object> data) throws SQLException {
        if (data.isEmpty()) {
            throw new IllegalArgumentException("No fields to insert");
        }
        StringBuilder cols = new StringBuilder();
        StringBuilder vals = new StringBuilder();
        List<Object> values = new ArrayList<>();
        for (Map.Entry<String, Object> entry : data.entrySet()) {
            if ("_rowid".equals(entry.getKey())) continue;
            if (cols.length() > 0) { cols.append(", "); vals.append(", "); }
            cols.append("\"").append(entry.getKey()).append("\"");
            vals.append("?");
            values.add(entry.getValue());
        }
        String sql = "INSERT INTO \"" + tableName + "\" (" + cols + ") VALUES (" + vals + ")";

        try (Connection conn = dataSource.getConnection();
             PreparedStatement ps = conn.prepareStatement(sql)) {
            for (int i = 0; i < values.size(); i++) {
                ps.setObject(i + 1, values.get(i));
            }
            ps.executeUpdate();
        }
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("success", true);
        return result;
    }

    @DeleteMapping("/tables/{tableName}/row/{rowid}")
    public Map<String, Object> deleteRow(
            @PathVariable String tableName,
            @PathVariable int rowid) throws SQLException {
        String sql = "DELETE FROM \"" + tableName + "\" WHERE rowid = ?";
        try (Connection conn = dataSource.getConnection();
             PreparedStatement ps = conn.prepareStatement(sql)) {
            ps.setInt(1, rowid);
            ps.executeUpdate();
        }
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("success", true);
        return result;
    }

    private List<Map<String, String>> getColumns(Connection conn, String tableName) throws SQLException {
        List<Map<String, String>> columns = new ArrayList<>();
        String sql = "PRAGMA table_info(\"" + tableName + "\")";
        try (Statement stmt = conn.createStatement();
             ResultSet rs = stmt.executeQuery(sql)) {
            while (rs.next()) {
                Map<String, String> col = new LinkedHashMap<>();
                col.put("name", rs.getString("name"));
                col.put("type", rs.getString("type"));
                col.put("pk", rs.getString("pk"));
                columns.add(col);
            }
        }
        return columns;
    }

    private int getRowCount(Connection conn, String tableName) throws SQLException {
        String sql = "SELECT COUNT(*) FROM \"" + tableName + "\"";
        try (Statement stmt = conn.createStatement();
             ResultSet rs = stmt.executeQuery(sql)) {
            return rs.getInt(1);
        }
    }
}
