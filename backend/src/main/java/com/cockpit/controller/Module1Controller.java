package com.cockpit.controller;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.cockpit.common.R;
import com.cockpit.entity.M1Scenario;
import com.cockpit.entity.M1CommandMapping;
import com.cockpit.entity.M1InteractionLogic;
import com.cockpit.entity.M1Timeline;
import com.cockpit.mapper.M1ScenarioMapper;
import com.cockpit.mapper.M1CommandMappingMapper;
import com.cockpit.mapper.M1InteractionLogicMapper;
import com.cockpit.mapper.M1TimelineMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/module1")
public class Module1Controller {
    @Autowired
    private M1ScenarioMapper scenarioMapper;
    @Autowired
    private M1CommandMappingMapper commandMappingMapper;
    @Autowired
    private M1InteractionLogicMapper interactionLogicMapper;
    @Autowired
    private M1TimelineMapper timelineMapper;

    @GetMapping("/scenarios")
    public R<List<M1Scenario>> scenarios() {
        return R.ok(scenarioMapper.selectList(null));
    }

    @GetMapping("/scenarios/{id}")
    public R<M1Scenario> getScenario(@PathVariable Integer id) {
        return R.ok(scenarioMapper.selectById(id));
    }

    @PostMapping("/scenarios")
    public R<M1Scenario> createScenario(@RequestBody M1Scenario scenario) {
        scenario.setId(null);
        scenarioMapper.insert(scenario);
        return R.ok(scenario);
    }

    /**
     * Batch create scenarios with optimized SQLite insert.
     * Uses multi-VALUES INSERT to avoid per-row overhead.
     * Splits into sub-batches of 40 rows to stay under SQLite's 999-param limit.
     */
    @Transactional
    @PostMapping("/scenarios/batch")
    public R<List<M1Scenario>> createScenarios(@RequestBody List<M1Scenario> scenarios) {
        final int BATCH_SIZE = 40; // SQLite parameter limit: 999; 40 rows × ~20 cols = ~800 params
        for (int i = 0; i < scenarios.size(); i += BATCH_SIZE) {
            int end = Math.min(i + BATCH_SIZE, scenarios.size());
            List<M1Scenario> batch = scenarios.subList(i, end);
            for (M1Scenario s : batch) {
                s.setId(null);
            }
            scenarioMapper.insertBatch(batch);
        }
        return R.ok(scenarios);
    }

    @PutMapping("/scenarios/{id}")
    public R<Void> updateScenario(@PathVariable Integer id, @RequestBody M1Scenario scenario) {
        scenario.setId(id);
        scenarioMapper.updateById(scenario);
        return R.ok(null);
    }

    @DeleteMapping("/scenarios/all")
    public R<Void> deleteAllScenarios() {
        scenarioMapper.delete(null);
        return R.ok(null);
    }

    @GetMapping("/command-mappings")
    public R<List<M1CommandMapping>> commandMappings() {
        return R.ok(commandMappingMapper.selectList(null));
    }

    @GetMapping("/command-mappings/{id}")
    public R<M1CommandMapping> getCommandMapping(@PathVariable Integer id) {
        return R.ok(commandMappingMapper.selectById(id));
    }

    @PutMapping("/command-mappings/{id}")
    public R<Void> updateCommandMapping(@PathVariable Integer id, @RequestBody M1CommandMapping mapping) {
        mapping.setId(id);
        commandMappingMapper.updateById(mapping);
        return R.ok(null);
    }

    @GetMapping("/interaction-logics")
    public R<List<M1InteractionLogic>> interactionLogics() {
        return R.ok(interactionLogicMapper.selectList(null));
    }

    @GetMapping("/interaction-logics/{id}")
    public R<M1InteractionLogic> getInteractionLogic(@PathVariable Integer id) {
        return R.ok(interactionLogicMapper.selectById(id));
    }

    @PutMapping("/interaction-logics/{id}")
    public R<Void> updateInteractionLogic(@PathVariable Integer id, @RequestBody M1InteractionLogic logic) {
        logic.setId(id);
        interactionLogicMapper.updateById(logic);
        return R.ok(null);
    }

    @GetMapping("/timeline")
    public R<List<M1Timeline>> timeline(@RequestParam(defaultValue = "1") Integer scenarioId) {
        return R.ok(timelineMapper.selectList(
            new LambdaQueryWrapper<M1Timeline>()
                .eq(M1Timeline::getScenarioId, scenarioId)
                .orderByAsc(M1Timeline::getTimeOffset)
        ));
    }

    @GetMapping("/report")
    public R<Map<String, Object>> report() {
        Map<String, Object> data = new HashMap<>();

        List<Map<String, Object>> sections = new ArrayList<>();
        sections.add(createSection("1. 执行摘要", "#00b4d8",
            "本次建模覆盖17个飞行任务场景，建立了12条交互指令到多模态的映射关系，覆盖航前、推出、滑行、起飞、爬升、巡航、下降、进近、着陆、复飞、航后11个飞行阶段。\n" +
            "语音交互平均响应时间0.23s，触控交互平均响应时间0.18s，感知交互平均响应时间0.46s。\n" +
            "多模态交互逻辑建模覆盖率达87%，人机功能分配方案覆盖所有飞行阶段，符合A24C23单机组运行人机功能分配要求。"));
        sections.add(createSection("2. 场景覆盖与模态分配", "#06d6a0",
            "• 航前阶段：完整覆盖，模态分配以触控为主、语音为辅、感知增强\n" +
            "• 推出/滑行阶段：覆盖率100%，语音主导ATC通信，触控辅助程序确认\n" +
            "• 起飞/进近/着陆/复飞：覆盖率100%，人主导关键决策，触控+语音并列主模态，感知提供告警增强\n" +
            "• 爬升/巡航/下降：覆盖率100%，人机协同模式，触控为主管理航路，系统辅助监控\n" +
            "• 航后阶段：覆盖率100%，机辅助人，系统自动记录数据，人进行审核确认"));
        sections.add(createSection("3. 交互指令映射统计", "#f77f00",
            "触控主导指令：7条（占58%）—— 适用于航前检查、系统管理、巡航航路管理\n" +
            "语音主导指令：3条（占25%）—— 适用于地面通信、故障处理协作、ATC指令\n" +
            "感知增强覆盖：12条（100%）—— 所有指令均配置感知传感器增强反馈\n" +
            "备用模态配置：语音备用5条，触控备用7条，感知备用2条"));
        sections.add(createSection("4. 人机功能分配方案", "#7209b7",
            "• 人在环主导：起飞/进近/着陆/复飞等关键安全阶段，机组保持最终决策权和操作权\n" +
            "• 人机协同：爬升/巡航/下降/航后阶段，机执行自动驾驶/数据记录，人监控和必要接管\n" +
            "• 机辅助人：感知传感器自动监测环境/系统状态，减少机组工作负荷\n" +
            "参考：人机功能分配-A24C23，符合单机组运行安全要求"));
        sections.add(createSection("5. 建模改进建议", "#ef233c",
            "① 补充爬升/下降阶段的交互逻辑建模细粒度\n" +
            "② 建立动态模态切换策略，根据飞行阶段和机组状态自动调整主/辅模态\n" +
            "③ 增加感知模态的备用模态配置，提升系统冗余度\n" +
            "④ 建议将交互逻辑建模响应时间目标设定为<200ms"));
        data.put("sections", sections);

        List<Map<String, Object>> metrics = new ArrayList<>();
        metrics.add(createMetric("交互指令映射率", 87, "#00b4d8"));
        metrics.add(createMetric("场景逻辑覆盖率", 83, "#f77f00"));
        metrics.add(createMetric("人机功能分配明确率", 95, "#06d6a0"));
        metrics.add(createMetric("模型完整性", 92, "#7209b7"));
        data.put("metrics", metrics);

        return R.ok(data);
    }

    private Map<String, Object> createSection(String title, String color, String content) {
        Map<String, Object> sec = new HashMap<>();
        sec.put("title", title);
        sec.put("color", color);
        sec.put("content", content);
        return sec;
    }

    private Map<String, Object> createMetric(String label, int value, String color) {
        Map<String, Object> m = new HashMap<>();
        m.put("label", label);
        m.put("value", value);
        m.put("color", color);
        return m;
    }
}
