#!/usr/bin/env python3
"""「任务场景需求文字 → 噪声音频 + 频谱图」纯内网推理服务（零 Web 框架）。

部署机 <DEPLOY_HOST> 完全内网、不能安装任何第三方库，因此本文件：

* **只用 Python 标准库** 做 HTTP 服务、WAV 打包、PNG 出图、文字编码；
* 唯一的两个外部依赖 ``numpy`` / ``onnxruntime`` 由离线包以 ``vendor/``
  目录**随包携带**，启动时仅设置 ``PYTHONPATH``，不执行 ``pip install``、
  不改系统 site-packages；
* 不 import ``torch`` / ``fastapi`` / ``uvicorn`` / ``PIL`` / ``scipy``。

接口（只监听 127.0.0.1，由同机 Java 后端反向代理对外提供）::

    GET  /health
    GET  /api/v1/text/model-info
    POST /api/v1/text/synthesize            → audio/wav（24 bit / 2 ch）
    POST /api/v1/text/synthesize/json       → JSON（wav + 两张 PNG 的 base64）
    POST /api/v1/text/synthesize/images?kind=spectrogram|third_octave → image/png

请求体::

    {"text": "现在在18000英尺高度，开始大推力爬升，俯仰角为5度，修正空速250节",
     "duration_sec": 5.0, "seed": 0}

启动::

    PYTHONPATH=./vendor python3 runtime/text_noise_server.py \
        --model-dir ./model --host 127.0.0.1 --port 8001
"""
from __future__ import annotations

import argparse
import base64
import json
import math
import struct
import sys
import threading
import time
import unicodedata
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
import onnxruntime as ort

MAX_TEXT_BYTES = 192
MAX_DURATION = 60.0
PNG_W, PNG_H = 900, 360


# --------------------------------------------------------------------------- #
#                             WAV / PNG（纯标准库）                              #
# --------------------------------------------------------------------------- #
def wav_bytes(audio: np.ndarray, sample_rate: int) -> bytes:
    """``[2,N]`` float32 → 24 bit PCM 立体声 WAV 字节流（RIFF 手写）。"""
    audio = np.clip(np.asarray(audio, dtype=np.float32), -1.0, 0.9999999)
    channels, frames = audio.shape
    values = np.rint(audio * 8388607.0).astype(np.int64)
    inter = np.stack([values[c] for c in range(channels)], axis=1).reshape(-1)
    words = (inter & 0xFFFFFF).astype(np.uint32)
    pcm = np.empty(words.size * 3, dtype=np.uint8)
    pcm[0::3] = (words & 0xFF).astype(np.uint8)
    pcm[1::3] = ((words >> 8) & 0xFF).astype(np.uint8)
    pcm[2::3] = ((words >> 16) & 0xFF).astype(np.uint8)
    payload = pcm.tobytes()
    block = channels * 3
    header = b"RIFF" + struct.pack("<I", 36 + len(payload)) + b"WAVE"
    header += b"fmt " + struct.pack(
        "<IHHIIHH", 16, 1, channels, sample_rate,
        sample_rate * block, block, 24,
    )
    header += b"data" + struct.pack("<I", len(payload))
    return header + payload


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data)) + tag + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def png_bytes(rgb: np.ndarray) -> bytes:
    """``[H,W,3]`` uint8 → PNG（每行 filter=0 + zlib，无第三方库）。"""
    rgb = np.ascontiguousarray(rgb, dtype=np.uint8)
    height, width, _ = rgb.shape
    # PNG 每一行是「1 字节 filter + 该行 RGB 字节流」，所以先摊平成 [H, W*3]
    scanlines = rgb.reshape(height, width * 3)
    raw = np.concatenate(
        [np.zeros((height, 1), dtype=np.uint8), scanlines], axis=1
    ).tobytes()
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(raw, 6))
        + _png_chunk(b"IEND", b"")
    )


def _colormap(t: np.ndarray) -> np.ndarray:
    """dB 归一化值 → RGB（深蓝→青→黄→红，近似 viridis/inferno 观感）。"""
    t = np.clip(t, 0.0, 1.0)
    stops = np.array(
        [[8, 12, 38], [28, 62, 120], [24, 140, 150], [120, 196, 96],
         [246, 202, 62], [232, 92, 40], [252, 246, 220]],
        dtype=np.float32,
    ) / 255.0
    pos = t * (len(stops) - 1)
    lo = np.clip(np.floor(pos).astype(int), 0, len(stops) - 1)
    hi = np.clip(lo + 1, 0, len(stops) - 1)
    frac = (pos - lo)[..., None]
    return np.clip((stops[lo] * (1 - frac) + stops[hi] * frac) * 255, 0, 255).astype(np.uint8)


def _resample_2d(spec: np.ndarray, width: int, height: int) -> np.ndarray:
    """最近邻重采样到固定画布（纯 numpy 索引）。"""
    f, t = spec.shape
    rows = np.linspace(0, max(0, f - 1), height).astype(int)
    cols = np.linspace(0, max(0, t - 1), width).astype(int)
    return spec[np.ix_(rows, cols)]


def spectrogram_png(spec_db: np.ndarray) -> bytes:
    """``[F,T]`` 相对谱 → 声谱图 PNG（低频在下）。"""
    grid = _resample_2d(np.asarray(spec_db, dtype=np.float32), PNG_W, PNG_H)
    grid = np.flipud(grid)                       # 低频画在下方
    norm = np.clip((grid + 80.0) / 80.0, 0.0, 1.0)
    return png_bytes(_colormap(norm))


def third_octave_png(centers, levels_db: np.ndarray) -> bytes:
    """1/3 倍频程柱状图 PNG（纯 numpy 画矩形，不依赖 matplotlib/PIL）。"""
    canvas = np.full((PNG_H, PNG_W, 3), 247, dtype=np.uint8)
    levels = np.asarray(levels_db, dtype=np.float32).reshape(-1)
    lo = float(np.nanmin(levels)) - 5.0
    hi = float(np.nanmax(levels)) + 5.0
    rng = max(hi - lo, 1.0)
    left, right, top, bottom = 60, PNG_W - 20, 24, PNG_H - 44
    # 网格线
    for i in range(5):
        y = int(top + (bottom - top) * i / 4)
        canvas[y - 1:y + 1, left:right] = (222, 226, 232)
    n = len(levels)
    slot = (right - left) / max(n, 1)
    bar_w = max(2, int(slot * 0.68))
    for i, value in enumerate(levels):
        x0 = int(left + i * slot + (slot - bar_w) / 2)
        h = int((bottom - top) * (float(value) - lo) / rng)
        y0 = max(top, bottom - h)
        color = _colormap(np.array([(float(value) - lo) / rng]))[0]
        canvas[y0:bottom, x0:x0 + bar_w] = color
    canvas[bottom - 1:bottom + 1, left:right] = (90, 98, 110)
    labels = [f"{c:g}" for c in centers]
    # 低频段标注（无字体库，用简单刻度线标注每 4 个带的中心频率数值不可行，
    # 改由前端用 JSON 里的 centers/db 画坐标轴；这里只保留柱形与网格）
    _ = labels
    return png_bytes(canvas)


# --------------------------------------------------------------------------- #
#                                  推理引擎                                      #
# --------------------------------------------------------------------------- #
class TextNoiseEngine:
    def __init__(self, model_dir: Path, prefer_quantized: bool = False):
        model_dir = Path(model_dir)
        meta_path = model_dir / "text_model_metadata.json"
        self.meta = json.loads(meta_path.read_text("utf-8")) if meta_path.is_file() else {}
        fp32 = model_dir / "text_noise_synthesizer.onnx"
        int8 = model_dir / "text_noise_synthesizer.int8.onnx"
        candidates = [int8, fp32] if prefer_quantized else [fp32, int8]
        existing = [p for p in candidates if p.is_file()]
        if not existing:
            raise FileNotFoundError(f"{model_dir} 下找不到 text_noise_synthesizer*.onnx")
        options = ort.SessionOptions()
        options.intra_op_num_threads = max(1, int(os_env_threads()))
        options.inter_op_num_threads = 1
        # 【2026-11-25 加固】旧离线包里 fp32 与 int8 可能都是「外联权重」图，
        # 而 .onnx.data 没随包带走。此时不能只按文件是否存在挑模型，必须逐个
        # 真正用 ORT 加载，跳过加载失败的那一个，选第一个能用的。
        # 这样即使某个模型坏了，只要有任意一个自包含模型就能自动恢复服务。
        failures: list[str] = []
        miss: list[str] = []
        session = None
        for cand in existing:
            try:
                session = ort.InferenceSession(
                    str(cand), sess_options=options, providers=["CPUExecutionProvider"]
                )
                model = cand
                break
            except Exception as exc:  # noqa: BLE001 - 需要逐个尝试并汇总
                message = str(exc)
                failures.append(f"  - {cand.name}: {message.splitlines()[0][:160]}")
                if any(k in message.lower() for k in (
                        "external", ".onnx.data", "filesystem error", "cannot get file size")):
                    miss.append(cand.name)
        if session is None:
            hint = (
                "❌ model/ 下所有 ONNX 模型都无法加载，推理服务无法启动。\n"
                "最常见原因：这些 .onnx 使用了外部权重（external data），但同目录\n"
                "缺少对应的 <模型名>.onnx.data，或 .data 与 .onnx 不是同一批导出、无法配对。\n"
                "\n【零安装修复，二选一】\n"
                "  A. 换用已内联的自包含离线包 text_noise_bundle.tar.gz（推荐，见 README §9.15）\n"
                "  B. 把与 .onnx 同批次导出的 .onnx.data 拷到 model/ 目录（文件名必须完全一致）\n"
                "\n【切勿】只改模型文件名、或把不同批次的 .data 与 .onnx 混用——\n"
                "      图结构对不上，会继续报 external data 校验失败。\n"
                f"\n尝试过的模型：\n" + "\n".join(failures)
            )
            if miss:
                hint += f"\n疑似外联权重缺失的模型：{', '.join(miss)}"
            raise RuntimeError(hint)
        self.session = session
        self.model_path = model
        self.input_names = [i.name for i in self.session.get_inputs()]
        self.output_names = [o.name for o in self.session.get_outputs()]
        self.sample_rate = int(self.meta.get("sample_rate", 65536))
        self.max_len = int(self.meta.get("text_max_len", MAX_TEXT_BYTES))
        self.feature_keys = list(self.meta.get(
            "feature_keys",
            ["leq", "N1", "N2", "pitch", "roll", "ias", "tas", "mach", "sat", "tat", "hp", "alt"],
        ))
        self.stage_names = list(self.meta.get(
            "stage_names", ["ground", "takeoff_climb", "cruise", "descent_approach"]
        ))
        self.centers = list(self.meta.get("third_octave_centers", []))

    def info(self) -> dict:
        return {
            "engine": "onnxruntime-standalone",
            "model": self.model_path.name,
            "inputs": self.input_names,
            "outputs": self.output_names,
            "sample_rate": self.sample_rate,
            "bits_per_sample": 24,
            "channels": 2,
            "duration_sec": float(self.meta.get("duration_sec", 5.0)),
            "text_max_len": self.max_len,
            "max_chinese_chars": self.max_len // 3,
            "feature_keys": self.feature_keys,
            "stage_names": self.stage_names,
            "quantized": self.model_path.name.endswith(".int8.onnx"),
        }

    def synthesize(self, text: str, seed: int = 0, duration_sec: float | None = None) -> dict:
        payload = unicodedata.normalize("NFKC", str(text)).strip().encode("utf-8")[:self.max_len]
        text_bytes = np.zeros((1, self.max_len), dtype=np.int64)
        text_bytes[0, :len(payload)] = np.frombuffer(payload, dtype=np.uint8).astype(np.int64)
        feeds = {
            "text_bytes": text_bytes,
            "audio_seed": np.asarray([int(seed)], dtype=np.int64),
        }
        start = time.perf_counter()
        values = self.session.run(self.output_names, feeds)
        out = {name: value[0] for name, value in zip(self.output_names, values)}
        audio = np.asarray(out["audio"], dtype=np.float32)   # [2,N]
        audio, spec = self._fit_duration(audio, np.asarray(out["spectrogram_db"]), duration_sec)
        params = np.asarray(out.get("params_abs", np.zeros(12)), dtype=np.float64).reshape(-1)
        slot_v = np.asarray(out.get("slot_values", np.zeros(12)), dtype=np.float64).reshape(-1)
        slot_m = np.asarray(out.get("slot_mask", np.zeros(12)), dtype=np.float64).reshape(-1)
        stage = np.asarray(out.get("stage_fused", out.get("stage_probs", np.zeros(4))),
                           dtype=np.float64).reshape(-1)
        leq = np.asarray(out["leq"], dtype=np.float64).reshape(-1)
        third = np.asarray(out["third_octave_db"], dtype=np.float64).reshape(-1)
        elapsed = (time.perf_counter() - start) * 1000.0
        return {
            "text": text,
            "engine": "onnxruntime-standalone",
            "model": self.model_path.name,
            "sample_rate": self.sample_rate,
            "duration_sec": float(audio.shape[-1]) / self.sample_rate,
            "elapsed_ms": elapsed,
            "audio": audio,
            "spectrogram_db": spec,
            # 必须转成 Python list：HTTP /json 分支要把整个 result 交给
            # json.dumps，ndarray 会抛 "Object of type ndarray is not JSON
            # serializable" 并直接断掉连接。
            "third_octave_db": [float(v) for v in third],
            "third_octave_centers": [float(v) for v in self.centers],
            "stage": self.stage_names[int(np.argmax(stage))] if stage.size else "unknown",
            "stage_probs": [float(v) for v in stage],
            "leq": {
                "aero": float(leq[0]), "engine": float(leq[1]),
                "hvac": float(leq[2]),
                "total": float(np.asarray(out["total_leq"]).reshape(-1)[0]),
            },
            "params": {
                key: float(params[i]) for i, key in enumerate(self.feature_keys) if i < params.size
            },
            "stated_by_text": {
                key: float(slot_v[i])
                for i, key in enumerate(self.feature_keys)
                if i < slot_v.size and i < slot_m.size and float(slot_m[i]) > 0.5
            },
        }

    @staticmethod
    def _fit_duration(audio, spec, duration_sec):
        if duration_sec is None:
            return audio, spec
        target = int(round(float(duration_sec) * 65536))
        current = audio.shape[-1]
        if target <= 0 or target == current:
            return audio, spec
        if target < current:
            audio = audio[:, :target]
        else:
            reps = int(math.ceil(target / current))
            audio = np.concatenate([audio] * reps, axis=-1)[:, :target]
        frames = spec.shape[-1]
        new_frames = max(1, min(frames, int(round(frames * target / current))))
        return np.ascontiguousarray(audio, dtype=np.float32), spec[..., :new_frames]


def os_env_threads() -> int:
    import os

    try:
        return int(os.environ.get("TEXT_NOISE_THREADS", "2"))
    except ValueError:
        return 2


# --------------------------------------------------------------------------- #
#                               标准库 HTTP 服务                                 #
# --------------------------------------------------------------------------- #
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    engine: TextNoiseEngine
    max_batch: int = 1
    # 单次推理会构造 6 轨 × 5 s 的中间谱，串行执行更省内存且避免 ORT
    # 会话在多线程下的偶发争用；单请求耗时仍是百毫秒级。
    _infer_lock = threading.Lock()

    def log_message(self, fmt, *args):
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), fmt % args))

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _send(self, code: int, body: bytes, content_type: str, headers: dict | None = None):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (headers or {}).items():
            self.send_header(key, str(value))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj: dict, headers: dict | None = None):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8", headers)

    def do_OPTIONS(self):
        self._send(204, b"", "text/plain")

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/health":
            self._json(200, {"status": "ok", **self.engine.info()})
        elif path in ("/api/v1/text/model-info", "/api/textNoise/model-info"):
            self._json(200, self.engine.info())
        else:
            self._json(404, {"error": "not found", "path": path})

    def do_POST(self):
        path = urlparse(self.path).path
        if path not in (
            "/api/v1/text/synthesize", "/api/v1/text/synthesize/json",
            "/api/v1/text/synthesize/images",
            "/api/textNoise/synthesize", "/api/textNoise/synthesize/json",
            "/api/textNoise/synthesize/images",
        ):
            self._json(404, {"error": "not found", "path": path})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
            text = str(body.get("text", "")).strip()
            if not text:
                raise ValueError("text 不能为空")
            if len(text.encode("utf-8")) > self.engine.max_len:
                raise ValueError(
                    f"需求文字超过 {self.engine.max_len} 字节（约 {self.engine.max_len // 3} 个汉字）"
                )
            duration = body.get("duration_sec")
            if duration is not None:
                duration = float(duration)
                if not 0 < duration <= MAX_DURATION:
                    raise ValueError(f"duration_sec 需在 (0, {MAX_DURATION}] 之间")
            seed = int(body.get("seed") or 0)
            result = self.engine.synthesize(text, seed=seed, duration_sec=duration)
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            self._json(400, {"error": str(exc)})
            return
        except Exception as exc:  # pragma: no cover - 运行期故障
            import traceback

            traceback.print_exc()
            self._json(500, {"error": f"推理失败: {exc}"})
            return

        audio = result.pop("audio")
        spec = result.pop("spectrogram_db")
        headers = {
            "X-Elapsed-Ms": f"{result['elapsed_ms']:.1f}",
            "X-Sample-Rate": str(result["sample_rate"]),
            "X-Bits-Per-Sample": "24",
            "X-Channels": "2",
            "X-Stage": result["stage"],
            "X-Leq-Total": f"{result['leq']['total']:.2f}",
            "X-Engine": result["model"],
        }
        if path.endswith("/images"):
            kind = parse_qs(urlparse(self.path).query).get("kind", ["spectrogram"])[0]
            if kind == "third_octave":
                png = third_octave_png(result["third_octave_centers"], result["third_octave_db"])
            else:
                png = spectrogram_png(spec)
            self._send(200, png, "image/png", headers)
        elif path.endswith("/json"):
            wav = wav_bytes(audio, result["sample_rate"])
            result["audio_wav_base64"] = base64.b64encode(wav).decode("ascii")
            result["spectrogram_png_base64"] = base64.b64encode(spectrogram_png(spec)).decode("ascii")
            result["third_octave_png_base64"] = base64.b64encode(
                third_octave_png(result["third_octave_centers"], result["third_octave_db"])
            ).decode("ascii")
            self._json(200, result, headers)
        else:
            self._send(200, wav_bytes(audio, result["sample_rate"]), "audio/wav", headers)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="文本→噪声音频+频谱图 纯标准库推理服务")
    p.add_argument("--model-dir", default="model")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8001)
    p.add_argument("--prefer-quantized", action="store_true",
                   help="优先加载 .int8.onnx（默认用体积更小的 FP32）")
    p.add_argument("--threads", type=int, default=2)
    p.add_argument("--check-only", action="store_true",
                   help="只加载一次模型、打印契约后退出（start.sh 启动前自检用）")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    import os

    os.environ.setdefault("TEXT_NOISE_THREADS", str(args.threads))
    Handler.engine = TextNoiseEngine(Path(args.model_dir), args.prefer_quantized)
    if args.check_only:
        info = Handler.engine.info()
        print("[text-noise] 模型加载自检 OK:", json.dumps(info, ensure_ascii=False))
        return 0
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server.daemon_threads = True
    print(f"[text-noise] {args.host}:{args.port}  model={Handler.engine.model_path}", flush=True)
    print(f"[text-noise] inputs={Handler.engine.input_names}", flush=True)
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
