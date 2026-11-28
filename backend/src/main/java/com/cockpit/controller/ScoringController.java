package com.cockpit.controller;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.cockpit.common.R;
import com.cockpit.entity.SceneScoring;
import com.cockpit.entity.SceneScoringSource;
import com.cockpit.mapper.SceneScoringMapper;
import com.cockpit.mapper.SceneScoringSourceMapper;
import com.cockpit.service.LlmService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/scoring")
public class ScoringController {

    @Autowired
    private SceneScoringMapper sceneScoringMapper;

    @Autowired
    private SceneScoringSourceMapper sceneScoringSourceMapper;

    @Autowired
    private LlmService llmService;

    @GetMapping
    public R<List<SceneScoring>> list(@RequestParam(required = false) String projectId) {
        LambdaQueryWrapper<SceneScoring> qw = new LambdaQueryWrapper<>();
        if (projectId != null && !projectId.isEmpty()) {
            qw.eq(SceneScoring::getProjectId, projectId);
        }
        qw.orderByAsc(SceneScoring::getRowNo);
        return R.ok(sceneScoringMapper.selectList(qw));
    }

    /** 单行保存与批量保存共用：按 projectId + rowNo upsert。 */
    @PostMapping("/batch")
    public R<Void> batch(@RequestBody List<SceneScoring> list) {
        if (list != null) {
            for (SceneScoring s : list) {
                if (s.getProjectId() == null || s.getRowNo() == null) {
                    continue;
                }
                s.setUpdatedAt(new SimpleDateFormat("yyyy-MM-dd HH:mm:ss").format(new Date()));
                List<SceneScoring> existing = sceneScoringMapper.selectList(
                    new LambdaQueryWrapper<SceneScoring>()
                        .eq(SceneScoring::getProjectId, s.getProjectId())
                        .eq(SceneScoring::getRowNo, s.getRowNo()));
                if (existing != null && !existing.isEmpty()) {
                    s.setId(existing.get(0).getId());
                    sceneScoringMapper.updateById(s);
                } else {
                    sceneScoringMapper.insert(s);
                }
            }
        }
        return R.ok();
    }

    /** 「全部清空」：删除某项目下所有已保存评分与数据源（未指定 projectId 时删除全部）。 */
    @DeleteMapping
    public R<Void> clear(@RequestParam(required = false) String projectId) {
        LambdaQueryWrapper<SceneScoring> qw = new LambdaQueryWrapper<>();
        if (projectId != null && !projectId.isEmpty()) {
            qw.eq(SceneScoring::getProjectId, projectId);
        }
        sceneScoringMapper.delete(qw);

        LambdaQueryWrapper<SceneScoringSource> qs = new LambdaQueryWrapper<>();
        if (projectId != null && !projectId.isEmpty()) {
            qs.eq(SceneScoringSource::getProjectId, projectId);
        }
        sceneScoringSourceMapper.delete(qs);
        return R.ok();
    }

    /** 读取某项目的数据源（导入的文件名 + 任务场景行 JSON + 通道分配准则 JSON）。 */
    @GetMapping("/source")
    public R<SceneScoringSource> source(@RequestParam(required = false) String projectId) {
        if (projectId == null || projectId.isEmpty()) {
            return R.ok();
        }
        return R.ok(sceneScoringSourceMapper.selectById(projectId));
    }

    /** 保存/更新某项目的数据源（按 projectId upsert）。 */
    @PostMapping("/source")
    public R<Void> saveSource(@RequestBody SceneScoringSource source) {
        if (source == null || source.getProjectId() == null || source.getProjectId().isEmpty()) {
            return R.ok();
        }
        source.setUpdatedAt(new SimpleDateFormat("yyyy-MM-dd HH:mm:ss").format(new Date()));
        SceneScoringSource existing = sceneScoringSourceMapper.selectById(source.getProjectId());
        if (existing != null) {
            sceneScoringSourceMapper.updateById(source);
        } else {
            sceneScoringSourceMapper.insert(source);
        }
        return R.ok();
    }

    /** 调大模型生成单行评分字段。 */
    @PostMapping("/generate")
    public R<Map<String, Object>> generate(@RequestBody Map<String, Object> body) {
        Map<String, Object> row = asMap(body.get("row"));
        Map<String, Object> voiceCriteria = asMap(body.get("voiceCriteria"));
        Map<String, Object> visualCriteria = asMap(body.get("visualCriteria"));
        return R.ok(llmService.generate(row, voiceCriteria, visualCriteria));
    }

    /**
     * 批量语音视觉通道分配：一次为多行任务场景生成评分字段。
     * 请求体：{ rows: [...], voiceCriteria: {...}, visualCriteria: {...}, concurrency?: int }
     * 响应：与 rows 同顺序的结果列表，失败行包含 {index, error} 标记。
     */
    @PostMapping("/generate/batch")
    public R<List<Map<String, Object>>> generateBatch(@RequestBody Map<String, Object> body) {
        List<Map<String, Object>> rows = new java.util.ArrayList<>();
        Object rawRows = body.get("rows");
        if (rawRows instanceof java.util.List) {
            for (Object item : (java.util.List<?>) rawRows) {
                rows.add(asMap(item));
            }
        }
        Map<String, Object> voiceCriteria = asMap(body.get("voiceCriteria"));
        Map<String, Object> visualCriteria = asMap(body.get("visualCriteria"));
        int concurrency = body.get("concurrency") instanceof Number
                ? ((Number) body.get("concurrency")).intValue() : 0;
        return R.ok(llmService.generateBatch(rows, voiceCriteria, visualCriteria, concurrency));
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> asMap(Object o) {
        if (o instanceof Map) {
            return (Map<String, Object>) o;
        }
        return new HashMap<>();
    }

    /** 捕获大模型生成等业务异常，返回统一 R 结构，便于前端展示提示并降级为手动填写。 */
    @ExceptionHandler(IllegalStateException.class)
    public R<Object> handleIllegalState(IllegalStateException e) {
        R<Object> r = new R<>();
        r.setCode(500);
        r.setMsg(e.getMessage());
        r.setData(null);
        return r;
    }
}
