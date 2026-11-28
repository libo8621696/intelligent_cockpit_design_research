package com.cockpit.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestTemplate;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.*;
import java.util.stream.Collectors;

/**
 * 大模型评分服务：调用 OpenAI 兼容的 Chat Completions API（GPUStack / vLLM 网关），
 * 根据语音/视觉通道分配准则与任务行内容生成 6 个评分字段，支持单行与批量两种调用。
 *
 * <p>凭据不入库：请通过环境变量 LLM_API_KEY / LLM_BASE_URL / LLM_MODEL 注入。
 * 未设置 LLM_API_KEY 时相关功能返回明确错误，而不是回退到任何内置密钥。</p>
 */
@Service
public class LlmService {

    private static final String DEFAULT_MODEL = "DeepSeek-V4-Flash-0731";
    private static final String DEFAULT_BASE_URL = "http://127.0.0.1:8000/v1";

    // 推理模型的 reasoning 内容与正文共享 max_tokens 预算，预算需同时覆盖思考与正文 JSON
    private static final int DEFAULT_MAX_TOKENS = 8192;
    // 批量生成的默认并发：每行一个请求，4 个并发线程轮流取任务
    private static final int DEFAULT_BATCH_CONCURRENCY = 4;

    private final RestTemplate restTemplate;
    private final ObjectMapper objectMapper = new ObjectMapper();

    public LlmService() {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(10000);
        // 网关负载高时单行生成实测可达 70s+，极端排队可能更久；读超时给足 300s，
        // 避免慢网关在 180s 处把本可成功的行判为失败。
        factory.setReadTimeout(300000);
        this.restTemplate = new RestTemplate(factory);
    }

    /**
     * 根据评分准则与任务行生成评分字段（单行）。
     *
     * @param row            任务行（源表列名 -> 值）
     * @param voiceCriteria  语音通道准则 {zero, one, two}
     * @param visualCriteria 视觉通道准则 {zero, one, two}
     * @return {visualScore, voiceScore, briefBasis, taskType, leafNode, evidence}
     */
    public Map<String, Object> generate(Map<String, Object> row,
                                        Map<String, Object> voiceCriteria,
                                        Map<String, Object> visualCriteria) {
        String apiKey = System.getenv("LLM_API_KEY");
        if (apiKey == null || apiKey.trim().isEmpty()) {
            throw new IllegalStateException("未配置 LLM_API_KEY：请通过环境变量注入大模型网关凭据");
        }
        String model = envOr("LLM_MODEL", DEFAULT_MODEL);
        String baseUrl = envOr("LLM_BASE_URL", DEFAULT_BASE_URL);

        Map<String, Object> body = new LinkedHashMap<>();
        body.put("model", model);

        List<Map<String, Object>> messages = new ArrayList<>();
        Map<String, Object> sys = new LinkedHashMap<>();
        sys.put("role", "system");
        sys.put("content", systemPrompt());
        messages.add(sys);

        Map<String, Object> userMsg = new LinkedHashMap<>();
        userMsg.put("role", "user");
        userMsg.put("content", buildUserPrompt(row, voiceCriteria, visualCriteria));
        messages.add(userMsg);
        body.put("messages", messages);
        body.put("stream", false);

        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);
        headers.set("Authorization", "Bearer " + apiKey);

        HttpEntity<Map<String, Object>> entity = new HttpEntity<>(body, headers);

        // 推理模型把输出拆成 reasoning 内容 + text 正文，二者共享 max_tokens 预算；
        // 若预算太小，思考过程会先把 token 耗尽、正文 content 为空。这里给足预算，
        // 并在检测到正文为空 / 输出被截断（finish_reason == length）时翻倍预算重试，
        // 直至成功或重试次数用尽。
        int maxTokens = intEnv("LLM_MAX_TOKENS", DEFAULT_MAX_TOKENS);
        int maxAttempts = 3;
        for (int attempt = 1; ; attempt++) {
            body.put("max_tokens", maxTokens);
            try {
                ResponseEntity<String> resp =
                    restTemplate.postForEntity(baseUrl + "/chat/completions", entity, String.class);
                JsonNode root = objectMapper.readTree(resp.getBody());
                String text = extractContent(root);
                boolean truncated = "length".equals(root.path("choices").path(0).path("finish_reason").asText(""));
                if (!text.trim().isEmpty() && !truncated) {
                    return parseJson(text);
                }
                if (attempt >= maxAttempts) {
                    throw new IllegalStateException("模型未返回文本内容（思考过程已耗尽 token）");
                }
                maxTokens *= 2;
            } catch (Exception e) {
                throw new IllegalStateException("大模型评分生成失败：" + e.getMessage(), e);
            }
        }
    }

    /**
     * 批量语音视觉通道分配：为每一行调用一次生成接口，采用固定并发线程池。
     * 任一行失败仅将其结果标记为 {rowNo, error}，不影响其它行继续生成。
     *
     * @param rows           任务行列表（每项为源表列名 -> 值）
     * @param voiceCriteria  语音通道准则 {zero, one, two}
     * @param visualCriteria 视觉通道准则 {zero, one, two}
     * @param concurrency    并发度（<=0 时使用默认值）
     * @return 与输入 rows 同顺序的结果列表，每项为 {rowNo?, visualScore, voiceScore,
     *         briefBasis, taskType, leafNode, evidence}，失败项为 {index, error}
     */
    public List<Map<String, Object>> generateBatch(List<Map<String, Object>> rows,
                                                   Map<String, Object> voiceCriteria,
                                                   Map<String, Object> visualCriteria,
                                                   int concurrency) {
        if (rows == null || rows.isEmpty()) {
            return new ArrayList<>();
        }
        int poolSize = concurrency > 0 ? concurrency : DEFAULT_BATCH_CONCURRENCY;
        ExecutorService executor = Executors.newFixedThreadPool(poolSize);
        List<Future<Map<String, Object>>> futures = rows.stream()
            .map(row -> executor.submit(() -> runOne(row, voiceCriteria, visualCriteria)))
            .collect(Collectors.toList());
        executor.shutdown();

        List<Map<String, Object>> results = new ArrayList<>(rows.size());
        for (int i = 0; i < futures.size(); i++) {
            try {
                // 与读超时对齐：单行最长等 300s，整批超时才判该行超时
                Map<String, Object> r = futures.get(i).get(300, TimeUnit.SECONDS);
                if (r != null) {
                    r.put("index", i);
                    results.add(r);
                } else {
                    Map<String, Object> err = new LinkedHashMap<>();
                    err.put("index", i);
                    err.put("error", "生成结果为空");
                    results.add(err);
                }
            } catch (Exception e) {
                Map<String, Object> err = new LinkedHashMap<>();
                err.put("index", i);
                err.put("error", e instanceof TimeoutException
                        ? "生成超时（300s）" : "生成失败：" + e.getMessage());
                results.add(err);
            }
        }
        return results;
    }

    /** 批量内部使用的单行封装：任何异常都封装为错误结果，不让单行错误传播到调用线程。 */
    private Map<String, Object> runOne(Map<String, Object> row,
                                       Map<String, Object> voiceCriteria,
                                       Map<String, Object> visualCriteria) {
        try {
            return generate(row, voiceCriteria, visualCriteria);
        } catch (Exception e) {
            Map<String, Object> err = new LinkedHashMap<>();
            err.put("error", e.getMessage());
            return err;
        }
    }

    private Map<String, Object> parseJson(String text) throws Exception {
        String s = text == null ? "" : text.trim();
        if (s.startsWith("```")) {
            int i = s.indexOf('\n');
            s = i < 0 ? "" : s.substring(i + 1);
        }
        int end = s.lastIndexOf("```");
        if (end >= 0) {
            s = s.substring(0, end);
        }
        JsonNode node = objectMapper.readTree(s);
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("visualScore", node.path("visualScore").asInt(-1));
        result.put("voiceScore", node.path("voiceScore").asInt(-1));
        result.put("briefBasis", node.path("briefBasis").asText(""));
        result.put("taskType", node.path("taskType").asText(""));
        result.put("leafNode", node.path("leafNode").asText(""));
        result.put("evidence", node.path("evidence").asText(""));
        return result;
    }

    /**
     * 从 OpenAI 兼容 Chat Completions 响应中提取正文内容。
     * DeepSeek-V4-Flash-0731 等推理模型会把输出拆成 reasoning_content 与 content，
     * 正文 JSON 在 message.content 中。
     */
    private String extractContent(JsonNode root) {
        JsonNode choice = root.path("choices").path(0);
        JsonNode msg = choice.path("message");
        String content = msg.path("content").asText("");
        if (!content.trim().isEmpty()) {
            return content;
        }
        // 部分网关把正文放在 content 数组中（如 Anthropic 风格的块数组），兜底兼容
        if (msg.path("content").isArray()) {
            StringBuilder sb = new StringBuilder();
            for (JsonNode block : msg.path("content")) {
                if ("text".equals(block.path("type").asText(""))) {
                    sb.append(block.path("text").asText(""));
                }
            }
            return sb.toString();
        }
        return content;
    }

    private String systemPrompt() {
        return "你是一名民用飞机智能驾驶舱多模态交互设计评分专家。你的任务是判断每个飞行任务场景中的任务"
            + "更适合分配给“语音通道”还是“视觉通道”，并对两个通道分别给出 0/1/2 三级评分。\n\n"
            + "评分含义由用户在消息中提供的“语音通道评分准则”和“视觉通道评分准则”定义（0 表示不适合、1 表示部分适合、2 表示适合）。"
            + "你必须严格依据这些准则，并结合任务行的具体内容（交互指令文本、交互活动、涉及飞机系统、运行阶段、运行环境等）进行判断。\n\n"
            + "输出要求：只输出一个 JSON 对象（不要输出任何解释、不要 markdown 代码块），字段如下：\n"
            + "{\n"
            + "  \"visualScore\": 0或1或2,\n"
            + "  \"voiceScore\": 0或1或2,\n"
            + "  \"briefBasis\": \"简短依据：比评分准则更详细、更贴近该行任务场景具体情况，但要基本符合评分准则要求\",\n"
            + "  \"taskType\": \"任务类型（简短分类，如：外部人工目视、多项操作、单项直接读取、语音对话、告警确认等）\",\n"
            + "  \"leafNode\": \"逻辑叶节点（对该任务最终归类的描述，一句话）\",\n"
            + "  \"evidence\": \"证据、补全依据或设计缺失（引用 C919-FCOM 相应章节/页码作为依据；若没有直接依据，说明属于上下文补全或设计缺失）\"\n"
            + "}\n\n"
            + "visualScore 和 voiceScore 必须为 0、1、2 三个整数之一，不能是其它值。";
    }

    private String buildUserPrompt(Map<String, Object> row,
                                   Map<String, Object> voiceCriteria,
                                   Map<String, Object> visualCriteria) {
        StringBuilder sb = new StringBuilder();
        sb.append("【语音通道评分准则】\n");
        sb.append("- 0（不适合）：").append(str(voiceCriteria.get("zero"))).append("\n");
        sb.append("- 1（部分适合）：").append(str(voiceCriteria.get("one"))).append("\n");
        sb.append("- 2（适合）：").append(str(voiceCriteria.get("two"))).append("\n\n");
        sb.append("【视觉通道评分准则】\n");
        sb.append("- 0（不适合）：").append(str(visualCriteria.get("zero"))).append("\n");
        sb.append("- 1（部分适合）：").append(str(visualCriteria.get("one"))).append("\n");
        sb.append("- 2（适合）：").append(str(visualCriteria.get("two"))).append("\n\n");

        sb.append("【待评分任务行】\n");
        try {
            sb.append(objectMapper.writeValueAsString(row));
        } catch (Exception e) {
            sb.append(String.valueOf(row));
        }
        sb.append("\n\n");

        sb.append("【评分示例（参考风格，不要照抄证据页码，需结合当前行实际系统与场景）】\n");
        sb.append(fewShot());
        sb.append("\n请根据上述准则，对【待评分任务行】输出 JSON 评分结果。");
        return sb.toString();
    }

    private String fewShot() {
        return "示例1：\n"
            + "输入：{序号:\"OP02-01-01-01\", 交互指令文本:\"请维修人员确认登机门、勤务门及货舱门全部关闭锁定\", "
            + "交互活动:\"维修或勤务人员在机外直接目视检查舱门、口盖或廊桥状态，并通过语音报告结果\", "
            + "涉及飞机本身系统:\"舱门/勤务口盖；通信系统\", 运行阶段:\"航前\"}\n"
            + "输出：{\"visualScore\":0,\"voiceScore\":2,\"briefBasis\":\"该任务归为外部人工目视（外部人员目视检查并语音报告）。"
            + "驾驶舱屏幕不能取得驾驶舱外人员的人工观察结果，视觉0；语音可提出检查请求并接收人员报告，语音2。\","
            + "\"taskType\":\"外部人工目视\",\"leafNode\":\"外部人员目视检查并语音报告\","
            + "\"evidence\":\"C919-FCOM PDF实际页序239-253、281-296及1731-1733（通信、内话、PA和标准通话）；"
            + "C919-FCOM PDF实际页序1257-1259、1305-1311（舱门及其状态）；评分依据外部人工目视规则。\"}\n\n"
            + "示例2：\n"
            + "输入：{序号:\"OP02-01-01-02\", 交互指令文本:\"维修人员目视检查起落架和机轮外观；飞行机组核对起落架位置和刹车温度指示\", "
            + "涉及飞机本身系统:\"起落架系统/机轮刹车；显示系统；通信系统\", 运行阶段:\"航前\"}\n"
            + "输出：{\"visualScore\":2,\"voiceScore\":1,\"briefBasis\":\"该任务归为多项操作（含顺序、检查点或关键参数的组合操作）。"
            + "按安全要求最高、对交互限制最强的子任务评分。屏幕适合按序预览、核对关键参数和检查点，视觉2；"
            + "语音可输入或辅助但不应一句话直接完成全部执行，语音1。\","
            + "\"taskType\":\"多项操作\",\"leafNode\":\"含顺序、检查点或关键参数的组合操作\","
            + "\"evidence\":\"C919-FCOM PDF实际页序239-253、281-296及1731-1733（通信、内话、PA和标准通话）；"
            + "C919-FCOM对应系统说明及维护/同场景上下文；评分依据多项操作规则。\"}\n\n"
            + "示例3：\n"
            + "输入：{序号:\"OP02-01-01-03\", 交互指令文本:\"维修人员检查外部液压油量及有无泄漏；飞行机组在HYD简图页核对压力、泵状态和告警\", "
            + "涉及飞机本身系统:\"液压系统；显示系统；通信系统\", 运行阶段:\"航前\"}\n"
            + "输出：{\"visualScore\":2,\"voiceScore\":1,\"briefBasis\":\"该任务归为多项操作（含顺序、检查点或关键参数的组合操作）。"
            + "屏幕适合按序预览、核对关键参数和检查点，视觉2；语音可输入或辅助但不应一句话直接完成全部执行，语音1。\","
            + "\"taskType\":\"多项操作\",\"leafNode\":\"含顺序、检查点或关键参数的组合操作\","
            + "\"evidence\":\"上下文补全：C919-FCOM液压系统HYD简图页及外部检查章节；评分依据多项操作规则。\"}";
    }

    private String str(Object o) {
        return o == null ? "" : String.valueOf(o);
    }

    private String envOr(String key, String def) {
        String v = System.getenv(key);
        return (v == null || v.trim().isEmpty()) ? def : v.trim();
    }

    private int intEnv(String key, int def) {
        String v = System.getenv(key);
        if (v == null || v.trim().isEmpty()) {
            return def;
        }
        try {
            return Integer.parseInt(v.trim());
        } catch (NumberFormatException e) {
            return def;
        }
    }
}
