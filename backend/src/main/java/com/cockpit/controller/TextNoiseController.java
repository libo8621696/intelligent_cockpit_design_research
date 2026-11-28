package com.cockpit.controller;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.ConnectException;
import java.net.HttpURLConnection;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;

/**
 * 「基于需求文本的噪声生成」前后端分离接入层。
 *
 * <p>浏览器只访问同源 {@code /api/textNoise/*}（由 5173 的 serve-dist.mjs
 * 代理到本 Java 后端 8081），本控制器再用 JDK 自带的 HttpURLConnection
 * 转发到同机 127.0.0.1:8001 的 ONNX 推理服务。这样：</p>
 * <ul>
 *   <li>推理服务不暴露到内网，也不需要在前端配置跨域；</li>
 *   <li>Java 侧不引入任何新的第三方依赖（Spring Boot 已有）；</li>
 *   <li>部署机完全内网、不能安装任何第三方库时，只需把离线包里的
 *       vendor/ 目录随包携带即可（见 README-update.md 第 9 章）。</li>
 * </ul>
 *
 * <p>推理服务未启动时返回 503 + 明确的中文排查提示，而不是 500 堆栈。</p>
 */
@RestController
@RequestMapping("/api/textNoise")
public class TextNoiseController {

    @Value("${textnoise.base-url:http://127.0.0.1:8001}")
    private String baseUrl;

    @Value("${textnoise.timeout-ms:60000}")
    private int timeoutMs;

    @GetMapping("/health")
    public ResponseEntity<byte[]> health() {
        return proxy("/health", "GET", null, null);
    }

    @GetMapping("/model-info")
    public ResponseEntity<byte[]> modelInfo() {
        return proxy("/api/v1/text/model-info", "GET", null, null);
    }

    /** 任务场景需求文字 → 24 bit / 2 ch WAV 二进制流。 */
    @PostMapping("/synthesize")
    public ResponseEntity<byte[]> synthesize(@RequestBody(required = false) String body) {
        return proxy("/api/v1/text/synthesize", "POST", body, null);
    }

    /** 同上，但一次返回 WAV + 两张 PNG 的 base64 + 参数 / Leq / 阶段。 */
    @PostMapping("/synthesize/json")
    public ResponseEntity<byte[]> synthesizeJson(@RequestBody(required = false) String body) {
        return proxy("/api/v1/text/synthesize/json", "POST", body, null);
    }

    /** 单张频谱图 PNG：kind=spectrogram|third_octave。 */
    @PostMapping("/synthesize/images")
    public ResponseEntity<byte[]> synthesizeImages(
            @RequestBody(required = false) String body,
            @RequestParam(name = "kind", defaultValue = "spectrogram") String kind) {
        String safe = "third_octave".equals(kind) ? "third_octave" : "spectrogram";
        return proxy("/api/v1/text/synthesize/images", "POST", body, "kind=" + safe);
    }

    // ------------------------------------------------------------------ impl
    private ResponseEntity<byte[]> proxy(String path, String method, String body, String query) {
        String url = baseUrl + path + (query == null || query.isEmpty() ? "" : "?" + query);
        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(url).openConnection();
            conn.setRequestMethod(method);
            conn.setConnectTimeout(3000);
            conn.setReadTimeout(timeoutMs);
            conn.setDoInput(true);
            conn.setInstanceFollowRedirects(false);
            if (body != null) {
                conn.setDoOutput(true);
                conn.setRequestProperty("Content-Type", "application/json; charset=UTF-8");
                try (OutputStream os = conn.getOutputStream()) {
                    os.write(body.getBytes(StandardCharsets.UTF_8));
                }
            }
            int code = conn.getResponseCode();
            InputStream stream = code >= 400 ? conn.getErrorStream() : conn.getInputStream();
            byte[] data = readAll(stream);

            HttpHeaders headers = new HttpHeaders();
            String contentType = conn.getHeaderField("Content-Type");
            if (contentType != null) {
                try {
                    headers.setContentType(MediaType.parseMediaType(contentType));
                } catch (Exception ignored) {
                    headers.setContentType(MediaType.APPLICATION_OCTET_STREAM);
                }
            } else {
                headers.setContentType(MediaType.APPLICATION_OCTET_STREAM);
            }
            for (Map.Entry<String, List<String>> entry : conn.getHeaderFields().entrySet()) {
                String key = entry.getKey();
                if (key != null && key.startsWith("X-") && entry.getValue() != null
                        && !entry.getValue().isEmpty()) {
                    headers.add(key, entry.getValue().get(0));
                }
            }
            HttpStatus status;
            try {
                status = HttpStatus.valueOf(code);
            } catch (IllegalArgumentException ex) {
                status = HttpStatus.BAD_GATEWAY;
            }
            return new ResponseEntity<>(data, headers, status);
        } catch (ConnectException ex) {
            return unavailable("推理服务未启动或不可达：" + baseUrl
                    + " —— 请在部署机执行 bash /opt/cockpit-text-noise/start.sh");
        } catch (SocketTimeoutException ex) {
            return unavailable("推理服务超时（" + timeoutMs + " ms）：" + url);
        } catch (IOException ex) {
            return unavailable("转发推理服务失败：" + ex.getMessage());
        } finally {
            if (conn != null) {
                conn.disconnect();
            }
        }
    }

    private ResponseEntity<byte[]> unavailable(String message) {
        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(new MediaType("application", "json", StandardCharsets.UTF_8));
        String payload = "{\"code\":503,\"msg\":\"" + escape(message) + "\","
                + "\"hint\":\"检查 python3 与随包 vendor/ 目录，查看 logs/server.log\"}";
        return new ResponseEntity<>(payload.getBytes(StandardCharsets.UTF_8),
                headers, HttpStatus.SERVICE_UNAVAILABLE);
    }

    private static String escape(String raw) {
        return raw.replace("\\", "\\\\").replace("\"", "\\\"")
                .replace("\r", " ").replace("\n", " ");
    }

    private static byte[] readAll(InputStream stream) throws IOException {
        if (stream == null) {
            return new byte[0];
        }
        try (InputStream in = stream; ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            int n;
            while ((n = in.read(buffer)) != -1) {
                out.write(buffer, 0, n);
            }
            return out.toByteArray();
        }
    }
}
