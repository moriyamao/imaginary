"""FastAPI service: POST /predict, GET /health, and the static web UI (contract v1)."""

import json
import logging
import os
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.model import REPO_ROOT, ROUTES, JoblibModel, ModelLoadError, StubModel

MAX_BODY_BYTES = 16_384
MAX_TEXT_CHARS = 1000
WEB_DIR = REPO_ROOT / "web"
HTTP_ERROR_CODES = {404: "not_found", 405: "method_not_allowed"}

log = logging.getLogger("api")


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def _reject_non_json_constant(name: str):
    raise ValueError(f"{name} is not valid JSON")


def load_model(backend: str, model_path: Path, meta_path: Path):
    if backend == "stub":
        return StubModel()
    if backend != "joblib":
        log.error("unknown MODEL_BACKEND %r; no model loaded", backend)
        return None
    try:
        model = JoblibModel(model_path, meta_path)
    except ModelLoadError as exc:
        log.error("model not loaded: %s", exc)
        return None
    log.info("model loaded: %s", model.version)
    return model


def create_app(backend: str | None = None, model_path: str | None = None, meta_path: str | None = None) -> FastAPI:
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())
    model = load_model(
        backend or os.getenv("MODEL_BACKEND", "joblib"),
        REPO_ROOT / (model_path or os.getenv("MODEL_PATH", "ml/artifacts/model.joblib")),
        REPO_ROOT / (meta_path or os.getenv("MODEL_META_PATH", "ml/artifacts/model_meta.json")),
    )

    app = FastAPI(title="imaginary", docs_url=None, redoc_url=None, openapi_url=None)

    origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"], allow_headers=["Content-Type"])

    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        log.info("%s %s %s %.1fms", request.method, request.url.path, response.status_code, (time.perf_counter() - start) * 1000)
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        return error(exc.status_code, HTTP_ERROR_CODES.get(exc.status_code, "invalid_request"), str(exc.detail))

    @app.get("/health")
    def health():
        if model is None:
            return {"status": "degraded", "model_loaded": False, "model_version": None}
        return {"status": "ok", "model_loaded": True, "model_version": model.version}

    @app.post("/predict")
    async def predict(request: Request):
        declared = request.headers.get("content-length", "")
        if declared.isdigit() and int(declared) > MAX_BODY_BYTES:
            return error(413, "payload_too_large", f"request body must be at most {MAX_BODY_BYTES} bytes")
        body = await request.body()
        if len(body) > MAX_BODY_BYTES:
            return error(413, "payload_too_large", f"request body must be at most {MAX_BODY_BYTES} bytes")

        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            return error(400, "invalid_request", "Content-Type must be application/json")
        try:
            payload = json.loads(body.decode("utf-8"), parse_constant=_reject_non_json_constant)
        except (UnicodeDecodeError, ValueError):
            return error(400, "invalid_request", "body must be valid UTF-8 JSON")

        if not isinstance(payload, dict) or set(payload) != {"text"} or not isinstance(payload["text"], str):
            return error(422, "validation_error", 'body must be an object with exactly one string field "text"')
        text = payload["text"]

        try:
            text.encode("utf-8")
        except UnicodeEncodeError:
            return error(400, "invalid_request", "text must be valid Unicode")
        if not text.strip():
            return error(400, "empty_text", "text must not be empty")
        if len(text) > MAX_TEXT_CHARS:
            return error(413, "text_too_long", f"text must be at most {MAX_TEXT_CHARS} characters")
        if model is None:
            return error(503, "model_not_loaded", "model is not loaded")

        try:
            result = model.predict(text)
        except Exception as exc:
            # No traceback or exception message: either can contain the customer's text.
            log.error("prediction failed: %s (text length %d)", type(exc).__name__, len(text))
            return error(500, "internal_error", "prediction failed")

        label, score = result.top[0]
        log.info("predict len=%d label=%s", len(text), label)
        return {
            "label": label,
            "score": score,
            "top": [{"label": lab, "score": s} for lab, s in result.top],
            "model_version": result.model_version,
            "needs_review": score < model.review_threshold,
            "queue": ROUTES[label],
            "evidence": result.evidence,
        }

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(WEB_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=WEB_DIR / "static"), name="static")
    return app


app = create_app()
