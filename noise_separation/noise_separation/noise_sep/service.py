"""参数化噪声合成微服务（FastAPI + 内存 24 bit WAV 流）。

对应文档 §「工业级高并发算法微服务（FastAPI）」。服务只依赖 CPU：
ONNX Runtime 可用时走静态图，否则回退 PyTorch 引擎；音频在内存中直接
打包为 24 bit PCM WAV，通过 ``StreamingResponse`` 广播，无本地文件 I/O。

启动::

    python -m noise_sep.service --config configs/default.yaml
    # 或
    uvicorn noise_sep.service:app --host 127.0.0.1 --port 8000 --workers 4

接口::

    GET  /health
    POST /api/v1/synthesize            # 12 维数值参数（旧接口，保留兼容）
         {"params": [leq, N1, N2, pitch, roll, ias, tas, mach, sat, tat, hp, alt],
          "stage_idx": 2, "duration_sec": 5.0, "seed": null}
         → audio/wav 二进制流

    POST /api/v1/text/synthesize       # 任务场景需求文字 → 音频 + 频谱
         {"text": "现在在18000英尺高度，开始大推力爬升，俯仰角为5度，修正空速250节",
          "duration_sec": 5.0, "seed": null}
         → audio/wav 二进制流，响应头带 Leq / 阶段 / 参数 / 标准化系数

    POST /api/v1/text/synthesize/json  # 同上但返回 JSON：音频 base64 + 频谱数组
    GET  /api/v1/text/model-info       # 输入输出名、特征键、阶段名、tokenizer
    POST /api/v1/text/synthesize/images# 返回两张 PNG（声谱图 + 1/3 倍频程）

文本接口需要 ``text_service.*`` 配置指向已训练/导出的文本模型；缺失时
该接口返回 503 并在 ``/health`` 里标记 ``text_engine=false``，数值接口不受影响。
"""

from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
from typing import Any, List, Optional

import numpy as np

from .config import Config, resolve
from .database import FEATURE_KEYS
from .infer import OnnxSynthesisEngine, SynthesisEngine, load_text_engine
from .stages import STAGE_NAMES


def load_engine(cfg: Config, *, prefer_onnx: bool = True):
    """按可用性选择 **INT8 ONNX → FP32 ONNX → PyTorch** 引擎。"""
    onnx_path = resolve(cfg.get("service.onnx_path", "runs/synth/noise_synthesizer.onnx"))
    quantized_path = resolve(
        cfg.get("service.quantized_onnx_path", "runs/synth/noise_synthesizer.int8.onnx")
    )
    metadata = resolve(cfg.get("service.metadata", "runs/synth/synth_metadata.json"))
    meta_arg = metadata if metadata.exists() else None
    prefer_quantized = bool(cfg.get("service.prefer_quantized", True))
    candidates = ([quantized_path, onnx_path] if prefer_quantized else [onnx_path, quantized_path])
    if prefer_onnx:
        for candidate in candidates:
            if not candidate.exists():
                continue
            try:
                engine = OnnxSynthesisEngine(candidate, metadata=meta_arg)
                print(f"[service] 使用 ONNX 引擎: {candidate.name}")
                return engine
            except Exception as exc:  # onnxruntime 缺失或模型不兼容 → 尝试下一个
                print(f"[service] ONNX 引擎 {candidate.name} 不可用（{exc}）")
    checkpoint = resolve(cfg.get("synth.checkpoint", "runs/synth/best.pt"))
    if not checkpoint.exists():
        raise FileNotFoundError(
            f"找不到合成器权重 {checkpoint}；请先运行 `python -m noise_sep.train_synth`"
        )
    return SynthesisEngine(checkpoint, device="cpu")


def create_app(cfg: Config, engine=None, *, prefer_onnx: bool = True):
    """构建 FastAPI 应用。延迟导入，便于无 Web 依赖的环境做单元测试。

    ``engine`` 可显式传入（测试用）；``None`` 时按配置加载数值模型引擎。
    文本模型引擎单独加载，失败不影响数值接口。
    """
    try:
        from fastapi import FastAPI, HTTPException
        from fastapi.responses import JSONResponse, Response, StreamingResponse
        from pydantic import BaseModel, Field
    except ImportError as exc:  # pragma: no cover - 取决于部署环境
        raise RuntimeError(
            "未安装 FastAPI；请 `pip install fastapi uvicorn` 后启动微服务，"
            "或直接使用 `python -m noise_sep.infer` 离线合成"
        ) from exc

    engine = engine or load_engine(cfg, prefer_onnx=prefer_onnx)
    leq_range = tuple(cfg.get("infer.leq_range", [40.0, 120.0]))
    default_seed = cfg.get("infer.random_seed")

    # 文本模型：缺失时静默降级（数值接口照常工作）
    text_engine = None
    text_error: Optional[str] = None
    try:
        text_engine = load_text_engine(cfg, prefer_onnx=prefer_onnx)
    except Exception as exc:  # pragma: no cover - 取决于是否已训练文本模型
        text_error = str(exc)
        print(f"[service] 文本模型不可用，/api/v1/text/* 将返回 503：{exc}")

    text_default_seed = cfg.get("text_service.default_seed")
    text_max_batch = int(cfg.get("text_service.max_batch", 8))

    app = FastAPI(title="Avionics Noise Synthesizer Service", version="1.1.0")

    class NoiseRequest(BaseModel):
        params: List[float] = Field(..., description="12 维飞行参数")
        stage_idx: int = Field(0, ge=0, le=len(STAGE_NAMES) - 1)
        duration_sec: float = Field(5.0, gt=0.0, le=60.0)
        seed: Optional[int] = None

    class TextRequest(BaseModel):
        text: str = Field(..., min_length=1, max_length=2000,
                          description="任务场景需求文字（中文）")
        duration_sec: float = Field(5.0, gt=0.0, le=60.0)
        seed: Optional[int] = None

    class TextBatchRequest(BaseModel):
        texts: List[str] = Field(..., min_length=1)
        seeds: Optional[List[int]] = None

    def _require_text_engine():
        if text_engine is None:
            raise HTTPException(
                status_code=503,
                detail=(
                    "文本模型未就绪：请先运行 `python -m noise_sep.train_text`，"
                    "再 `python scripts/export_onnx.py --model text --quantize`。"
                    + (f"（{text_error}）" if text_error else "")
                ),
            )
        return text_engine

    def _text_headers(result) -> dict:
        params = result.as_features()
        headers = {
            "X-Elapsed-Ms": f"{result.elapsed_ms:.1f}",
            "X-Engine": type(text_engine).__name__,
            "X-Sample-Rate": str(int(text_engine.metadata.get("sample_rate", 65536))),
            "X-Bits-Per-Sample": "24",
            "X-Channels": "2",
            "X-Stage": STAGE_NAMES[result.stage_idx],
            "X-Leq-Aero": f"{float(result.leq[0]):.2f}",
            "X-Leq-Engine": f"{float(result.leq[1]):.2f}",
            "X-Leq-Hvac": f"{float(result.leq[2]):.2f}",
            "X-Leq-Total": f"{result.total_leq:.2f}",
        }
        # 头部只能是 latin-1：中文/JSON 一律 base64 编码，避免非 ASCII 头崩溃
        payload = json.dumps(params, ensure_ascii=False).encode("utf-8")
        headers["X-Params-B64"] = base64.b64encode(payload).decode("ascii")
        stated = result.stated_features()
        if stated:
            stated_payload = json.dumps(stated, ensure_ascii=False).encode("utf-8")
            headers["X-Stated-B64"] = base64.b64encode(stated_payload).decode("ascii")
        return headers

    @app.get("/health")
    def health() -> dict:
        return {
            "status": "ok",
            "engine": type(engine).__name__,
            "feature_keys": list(FEATURE_KEYS),
            "stage_names": list(STAGE_NAMES),
            "text_engine": type(text_engine).__name__ if text_engine else None,
            "text_available": text_engine is not None,
            "text": None
            if text_engine is None
            else {
                "inputs": list(getattr(text_engine, "input_names", ("text_bytes", "audio_seed"))),
                "outputs": list(getattr(text_engine, "output_names", ())),
                "sample_rate": int(text_engine.metadata.get("sample_rate", 65536)),
                "text_max_len": int(text_engine.metadata.get("text_max_len", 192)),
            },
        }

    @app.post("/api/v1/synthesize")
    def synthesize(req: NoiseRequest):
        if len(req.params) != len(FEATURE_KEYS):
            raise HTTPException(
                status_code=400,
                detail=f"飞行参数维度必须为 {len(FEATURE_KEYS)}，收到 {len(req.params)}",
            )
        if not np.isfinite(np.asarray(req.params)).all():
            raise HTTPException(status_code=400, detail="飞行参数包含 NaN/Inf")
        try:
            result = engine.render(
                req.params,
                req.stage_idx,
                duration_sec=req.duration_sec,
                random_seed=req.seed if req.seed is not None else default_seed,
                leq_range=leq_range,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        sr = int(engine.metadata.get("sample_rate", 65536))
        headers = {
            "X-Elapsed-Ms": f"{result.elapsed_ms:.1f}",
            "X-Sample-Rate": str(sr),
            "X-Bits-Per-Sample": "24",
            "X-Channels": "2",
            "X-Leq-Aero": f"{result.leq[0]:.2f}",
            "X-Leq-Engine": f"{result.leq[1]:.2f}",
            "X-Leq-Hvac": f"{result.leq[2]:.2f}",
            "X-Leq-Total": f"{result.total_leq:.2f}",
        }
        return StreamingResponse(
            iter([result.to_wav_bytes(sr)]),
            media_type="audio/wav",
            headers=headers,
        )

    # ------------------------------------------------------------ 文本接口
    @app.get("/api/v1/text/model-info")
    def text_model_info() -> dict:
        active = _require_text_engine()
        max_len = int(active.metadata.get("text_max_len", 192))
        return {
            "engine": type(active).__name__,
            "inputs": list(getattr(active, "input_names", ("text_bytes", "audio_seed"))),
            "outputs": list(getattr(active, "output_names", ())),
            "feature_keys": list(FEATURE_KEYS),
            "stage_names": list(STAGE_NAMES),
            "sample_rate": int(active.metadata.get("sample_rate", 65536)),
            "bits_per_sample": 24,
            "channels": 2,
            "duration_sec": 5.0,
            "text_max_len": max_len,
            "max_chinese_chars": max_len // 3,  # UTF-8 汉字 3 字节
            "tokenizer": active.metadata.get("tokenizer"),
            "quantized": bool(active.metadata.get("schema", "").endswith("int8"))
            or "int8" in str(getattr(active, "session", "")).lower(),
            "max_batch": text_max_batch,
        }

    @app.post("/api/v1/text/synthesize")
    def text_synthesize(req: TextRequest):
        active = _require_text_engine()
        try:
            result = active.synthesize(
                req.text,
                seed=req.seed if req.seed is not None else text_default_seed,
                duration_sec=req.duration_sec,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        sr = int(active.metadata.get("sample_rate", 65536))
        return StreamingResponse(
            iter([result.to_wav_bytes(sr)]),
            media_type="audio/wav",
            headers=_text_headers(result),
        )

    @app.post("/api/v1/text/synthesize/json")
    def text_synthesize_json(req: TextRequest):
        active = _require_text_engine()
        try:
            result = active.synthesize(
                req.text,
                seed=req.seed if req.seed is not None else text_default_seed,
                duration_sec=req.duration_sec,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        sr = int(active.metadata.get("sample_rate", 65536))
        spectra = result.measured_spectra(sr)
        wav_b64 = base64.b64encode(result.to_wav_bytes(sr)).decode("ascii")
        return JSONResponse(
            {
                "text": req.text,
                "elapsed_ms": float(result.elapsed_ms),
                "sample_rate": sr,
                "duration_sec": float(result.audio.shape[-1]) / sr,
                "stage": STAGE_NAMES[result.stage_idx],
                "stage_probs": [float(v) for v in np.asarray(result.stage_probs).reshape(-1)],
                "leq": [float(v) for v in np.asarray(result.leq).reshape(-1)],
                "total_leq": float(result.total_leq),
                "params": result.as_features(),
                "stated_by_text": result.stated_features(),
                "third_octave_centers": [float(v) for v in spectra.third_octave_centers],
                "third_octave_db": [float(v) for v in spectra.third_octave_db],
                "audio_wav_base64": wav_b64,
            }
        )

    @app.post("/api/v1/text/synthesize/images")
    def text_synthesize_images(req: TextRequest, kind: str = "spectrogram"):
        active = _require_text_engine()
        try:
            result = active.synthesize(
                req.text,
                seed=req.seed if req.seed is not None else text_default_seed,
                duration_sec=req.duration_sec,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        sr = int(active.metadata.get("sample_rate", 65536))
        spec_png, third_png = result.spectrum_pngs(sr)
        if kind == "third_octave":
            return Response(content=third_png, media_type="image/png")
        if kind != "spectrogram":
            raise HTTPException(status_code=400, detail="kind 只能是 spectrogram / third_octave")
        return Response(content=spec_png, media_type="image/png")

    @app.post("/api/v1/text/synthesize/batch")
    def text_synthesize_batch(req: TextBatchRequest):
        """批量推理：每行返回存档路径 + 元数据（不适合直接流式返回多份音频）。"""
        active = _require_text_engine()
        if len(req.texts) > text_max_batch:
            raise HTTPException(
                status_code=400,
                detail=f"单次最多 {text_max_batch} 条（text_service.max_batch）",
            )
        if req.seeds is not None and len(req.seeds) != len(req.texts):
            raise HTTPException(status_code=400, detail="seeds 数量必须与 texts 一致")
        if not hasattr(active, "synthesize_batch"):
            raise HTTPException(status_code=501, detail="当前引擎不支持批量推理")
        results = active.synthesize_batch(
            req.texts,
            seeds=req.seeds if req.seeds is not None else None,
        )
        sr = int(active.metadata.get("sample_rate", 65536))
        from .audio import write_wav

        out_dir = Path(cfg.get("text_service.output_dir", "runs/text_synth/api_out"))
        out_dir.mkdir(parents=True, exist_ok=True)
        items = []
        for index, result in enumerate(results):
            path = out_dir / f"batch_{len(list(out_dir.glob('batch_*.wav'))):05d}.wav"
            write_wav(path, result.audio, sr)
            items.append(
                {
                    "index": index,
                    "text": req.texts[index],
                    "path": str(path),
                    "stage": STAGE_NAMES[result.stage_idx],
                    "leq": [float(v) for v in np.asarray(result.leq).reshape(-1)],
                    "total_leq": float(result.total_leq),
                    "params": result.as_features(),
                    "stated_by_text": result.stated_features(),
                }
            )
        return {"count": len(items), "items": items}

    return app


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="参数化噪声合成 FastAPI 微服务")
    p.add_argument("--config", default="configs/default.yaml")
    p.add_argument("--host", default=None)
    p.add_argument("--port", type=int, default=None)
    p.add_argument("--no-onnx", action="store_true", help="强制使用 PyTorch 引擎")
    p.add_argument("--text-only", action="store_true",
                   help="以文本服务端口（text_service.port，默认 8001）启动，"
                        "数值引擎缺失时不报错")
    return p


def main(argv=None) -> None:
    args = build_parser().parse_args(argv)
    cfg = Config.from_file(args.config)
    if args.text_only:
        # 纯文本部署（没有数值合成器权重）时也要能起服务：给数值接口一个
        # 占位引擎，调用返回 503 而不是启动即崩。
        engine = _NullEngine()
        app = create_app(cfg, engine, prefer_onnx=not args.no_onnx)
        host = args.host or str(cfg.get("text_service.host", "127.0.0.1"))
        port = args.port or int(cfg.get("text_service.port", 8001))
    else:
        app = create_app(cfg, prefer_onnx=not args.no_onnx)
        host = args.host or str(cfg.get("service.host", "127.0.0.1"))
        port = args.port or int(cfg.get("service.port", 8000))
    try:
        import uvicorn
    except ImportError as exc:
        raise SystemExit("未安装 uvicorn；请 `pip install fastapi uvicorn`") from exc
    uvicorn.run(app, host=host, port=port)


class _NullEngine:
    """占位引擎：``--text-only`` 模式下数值接口返回 503。"""

    metadata: dict = {"sample_rate": 65536}

    def render(self, *args, **kwargs):  # pragma: no cover - 仅占位
        from fastapi import HTTPException

        raise HTTPException(
            status_code=503,
            detail="本进程以 --text-only 启动，未加载数值合成器；"
                   "请改用 /api/v1/text/synthesize",
        )


if __name__ == "__main__":
    main()
