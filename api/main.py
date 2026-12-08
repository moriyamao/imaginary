"""FastAPI service: POST /predict, GET /health, and the static web UI (contract v1)."""

import hmac
import json
import logging
import math
import os
import threading
import time
from collections import OrderedDict, deque
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.model import CONTRACT_LABELS, REPO_ROOT, ROUTES, JoblibModel, ModelLoadError, StubModel

MAX_BODY_BYTES = 16_384
MAX_TEXT_CHARS = 1000
MAX_BATCH_BODY_BYTES = 131_072
MAX_BATCH_ITEMS = 100
MAX_MODEL_VERSION_CHARS = 100
LABELS = frozenset(CONTRACT_LABELS)
MIN_API_KEY_CHARS = 16
DEFAULT_FEEDBACK_MAX_BYTES = 50_000_000
RATE_WINDOW_SECONDS = 60
RATE_LIMIT_MAX_CLIENTS = 10_000
WEB_DIR = REPO_ROOT / "web"
HTTP_ERROR_CODES = {404: "not_found", 405: "method_not_allowed"}
# Same-origin page with no inline code: lock everything else down.
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}

log = logging.getLogger("api")


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


async def read_capped(request, max_bytes: int) -> bytes | None:
    """Read the body while streaming; None as soon as it exceeds max_bytes.

    Chunked requests carry no Content-Length, so the cap must apply during the read rather
    than after buffering the whole body.
    """
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > max_bytes:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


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


def create_app(
    backend: str | None = None,
    model_path: str | None = None,
    meta_path: str | None = None,
    clock: Callable[[], float] | None = None,
) -> FastAPI:
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())
    model = load_model(
        backend or os.getenv("MODEL_BACKEND", "joblib"),
        REPO_ROOT / (model_path or os.getenv("MODEL_PATH", "ml/artifacts/model.joblib")),
        REPO_ROOT / (meta_path or os.getenv("MODEL_META_PATH", "ml/artifacts/model_meta.json")),
    )

    # Contract v1.5 §1b: feedback appends JSON lines; the customer text is kept only if opted in.
    feedback_setting = os.getenv("FEEDBACK_PATH", "data/feedback/feedback.jsonl").strip()
    feedback_path = REPO_ROOT / feedback_setting if feedback_setting else None
    store_text = os.getenv("FEEDBACK_STORE_TEXT", "0").strip() == "1"
    feedback_lock = threading.Lock()
    # Contract v1.6: a size cap so a public deployment cannot be filled up through /feedback.
    raw_cap = os.getenv("FEEDBACK_MAX_BYTES", "").strip()
    if not raw_cap:
        feedback_max_bytes = DEFAULT_FEEDBACK_MAX_BYTES
    elif raw_cap.isascii() and raw_cap.isdigit():
        feedback_max_bytes = int(raw_cap)
    else:
        raise RuntimeError("FEEDBACK_MAX_BYTES must be a whole number of bytes (0 = no cap)")

    # Contract v1.5 section 4a: optional key on the POST endpoints. Fail closed on a weak key.
    api_key = os.getenv("API_KEY", "")
    if api_key and len(api_key) < MIN_API_KEY_CHARS:
        raise RuntimeError(f"API_KEY must be at least {MIN_API_KEY_CHARS} characters (or empty to disable)")
    api_key_bytes = api_key.encode("utf-8")

    # Contract v1.6 section 4b: optional per-client sliding-window limit on the POST endpoints.
    raw_limit = os.getenv("RATE_LIMIT_PER_MINUTE", "").strip()
    if raw_limit and not (raw_limit.isascii() and raw_limit.isdigit()):
        raise RuntimeError("RATE_LIMIT_PER_MINUTE must be a whole number of requests (0 = off)")
    rate_limit = int(raw_limit or 0)
    clock = clock or time.monotonic
    recent: OrderedDict[str, deque] = OrderedDict()  # client address -> times of counted requests

    app = FastAPI(title="imaginary", docs_url=None, redoc_url=None, openapi_url=None)

    origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"], allow_headers=["Content-Type", "Authorization"])

    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        start = time.perf_counter()
        # The path is client input: percent-encode it (as uvicorn's access log does) so control and
        # bidi characters such as %1b or %e2%80%ae cannot rewrite the operator's terminal.
        path = quote(request.scope["path"])
        try:
            response = await call_next(request)
        except Exception as exc:
            # Contract section 4, "any other server failure". Type only, no traceback: an exception
            # message can contain the customer's text.
            log.error("unhandled %s on %s %s", type(exc).__name__, request.method, path)
            response = error(500, "internal_error", "internal error")
        response.headers.update(SECURITY_HEADERS)
        log.info("%s %s %s %.1fms", request.method, path, response.status_code, (time.perf_counter() - start) * 1000)
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        return error(exc.status_code, HTTP_ERROR_CODES.get(exc.status_code, "invalid_request"), str(exc.detail))

    @app.get("/health")
    def health():
        if model is None:
            return {"status": "degraded", "model_loaded": False, "model_version": None}
        return {"status": "ok", "model_loaded": True, "model_version": model.version}

    def rate_limited(request: Request):
        """Contract section 4b. Returns a 429 response, or None after counting the request.
        Handlers are async and this has no await, so it runs atomically on the event loop."""
        if not rate_limit:
            return None
        now = clock()
        host = request.client.host if request.client else ""
        if host in recent:
            recent.move_to_end(host)  # most recently seen goes last
        else:
            recent[host] = deque()
            while len(recent) > RATE_LIMIT_MAX_CLIENTS:
                recent.popitem(last=False)
        stamps = recent[host]
        while stamps and stamps[0] <= now - RATE_WINDOW_SECONDS:
            stamps.popleft()
        if len(stamps) >= rate_limit:
            wait = max(1, math.ceil(stamps[0] + RATE_WINDOW_SECONDS - now))
            response = error(429, "rate_limited", f"too many requests; try again in {wait} s")
            response.headers["Retry-After"] = str(wait)
            return response
        stamps.append(now)
        return None

    def unauthorized(request: Request):
        """Contract section 4a. Returns a 401 response, or None when no key is set or it matches."""
        if not api_key:
            return None
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        # ASGI headers arrive as latin-1; that round-trips the raw bytes for a constant-time compare.
        if scheme.lower() == "bearer" and hmac.compare_digest(token.encode("latin-1"), api_key_bytes):
            return None
        response = error(401, "unauthorized", "API key missing or wrong")
        response.headers["WWW-Authenticate"] = "Bearer"
        return response

    async def read_json(request: Request, max_bytes: int):
        """Contract section 4, first three rows. Returns (payload, None) or (None, error response)."""
        declared = request.headers.get("content-length", "")
        too_large = error(413, "payload_too_large", f"request body must be at most {max_bytes} bytes")
        if declared.isdigit() and int(declared) > max_bytes:
            return None, too_large
        body = await read_capped(request, max_bytes)
        if body is None:
            return None, too_large
        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            return None, error(400, "invalid_request", "Content-Type must be application/json")
        try:
            return json.loads(body.decode("utf-8"), parse_constant=_reject_non_json_constant), None
        except (UnicodeDecodeError, ValueError, RecursionError):
            # RecursionError: deeply nested input such as 16 KB of '[' is malformed, not a server fault.
            return None, error(400, "invalid_request", "body must be valid UTF-8 JSON")

    def check_text(text: str, where: str):
        """Contract section 4, per-text rows. `where` prefixes messages (for example "texts[3]: ")."""
        try:
            text.encode("utf-8")
        except UnicodeEncodeError:
            return error(400, "invalid_request", f"{where}text must be valid Unicode")
        if not text.strip():
            return error(400, "empty_text", f"{where}text must not be empty")
        if len(text) > MAX_TEXT_CHARS:
            return error(413, "text_too_long", f"{where}text must be at most {MAX_TEXT_CHARS} characters")
        return None

    def run_model(texts: list[str], batch: bool = False):
        """Predict each text; returns (responses, None) or (None, 500 error). Never logs text."""
        out = []
        for i, text in enumerate(texts):
            try:
                result = model.predict(text)
            except Exception as exc:
                # No traceback or exception message: either can contain the customer's text.
                if batch:
                    log.error("prediction failed: %s (item %d, text length %d)", type(exc).__name__, i, len(text))
                else:
                    log.error("prediction failed: %s (text length %d)", type(exc).__name__, len(text))
                return None, error(500, "internal_error", "prediction failed")
            label, score = result.top[0]
            out.append({
                "label": label,
                "score": score,
                "top": [{"label": lab, "score": s} for lab, s in result.top],
                "model_version": result.model_version,
                "needs_review": score < model.review_threshold,
                "queue": ROUTES[label],
                "evidence": result.evidence,
            })
        return out, None

    @app.post("/predict")
    async def predict(request: Request):
        if denied := rate_limited(request):
            return denied
        if denied := unauthorized(request):
            return denied
        payload, err = await read_json(request, MAX_BODY_BYTES)
        if err:
            return err
        if not isinstance(payload, dict) or set(payload) != {"text"} or not isinstance(payload["text"], str):
            return error(422, "validation_error", 'body must be an object with exactly one string field "text"')
        text = payload["text"]
        if err := check_text(text, ""):
            return err
        if model is None:
            return error(503, "model_not_loaded", "model is not loaded")
        # CPU-bound sklearn work runs in a worker thread so other requests are not blocked.
        results, err = await run_in_threadpool(run_model, [text])
        if err:
            return err
        log.info("predict len=%d label=%s", len(text), results[0]["label"])
        return results[0]

    @app.post("/predict/batch")
    async def predict_batch(request: Request):
        if denied := rate_limited(request):
            return denied
        if denied := unauthorized(request):
            return denied
        payload, err = await read_json(request, MAX_BATCH_BODY_BYTES)
        if err:
            return err
        if not isinstance(payload, dict) or set(payload) != {"texts"} or not isinstance(payload["texts"], list):
            return error(422, "validation_error", 'body must be an object with exactly one list field "texts"')
        texts = payload["texts"]
        if not 1 <= len(texts) <= MAX_BATCH_ITEMS:
            return error(422, "validation_error", f"texts must contain 1 to {MAX_BATCH_ITEMS} items")
        # Items in ascending index; each fully checked (type, Unicode, empty, length) before the next.
        for i, text in enumerate(texts):
            if not isinstance(text, str):
                return error(422, "validation_error", f"texts[{i}]: must be a string")
            if err := check_text(text, f"texts[{i}]: "):
                return err
        if model is None:
            return error(503, "model_not_loaded", "model is not loaded")
        results, err = await run_in_threadpool(run_model, texts, batch=True)
        if err:
            return err
        log.info("predict_batch count=%d total_len=%d", len(texts), sum(map(len, texts)))
        return {"results": results}

    @app.get("/config")
    def config():
        return {
            "auth_required": bool(api_key),
            "feedback": feedback_path is not None,
            "feedback_stores_text": feedback_path is not None and store_text,
        }

    def append_feedback(line: str) -> bool:
        """Append one record; False, with nothing written, once the file has reached the cap."""
        with feedback_lock:
            feedback_path.parent.mkdir(parents=True, exist_ok=True)
            if feedback_max_bytes:
                try:
                    size = feedback_path.stat().st_size
                except FileNotFoundError:
                    size = 0
                if size >= feedback_max_bytes:
                    return False
            with feedback_path.open("a", encoding="utf-8", newline="\n") as f:
                f.write(line)
            return True

    @app.post("/feedback")
    async def feedback(request: Request):
        if denied := rate_limited(request):
            return denied
        if denied := unauthorized(request):
            return denied
        if feedback_path is None:
            return error(404, "not_found", "Not Found")
        payload, err = await read_json(request, MAX_BODY_BYTES)
        if err:
            return err
        required = {"predicted", "correct", "model_version"}
        if (
            not isinstance(payload, dict)
            or not required <= set(payload) <= required | {"text"}
            or not all(isinstance(payload[k], str) for k in required)
            or payload["predicted"] not in LABELS
            or payload["correct"] not in LABELS
            or not 1 <= len(payload["model_version"]) <= MAX_MODEL_VERSION_CHARS
        ):
            return error(422, "validation_error",
                         'body must be {"predicted": label, "correct": label, "model_version": string, "text"?: string}')
        text = payload.get("text")
        if "text" in payload:
            if not isinstance(text, str):
                return error(422, "validation_error", "text must be a string")
            if err := check_text(text, ""):
                return err
        record = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "model_version": payload["model_version"],
            "predicted": payload["predicted"],
            "correct": payload["correct"],
        }
        if store_text and text is not None:
            record["text"] = text
        try:
            stored = await run_in_threadpool(append_feedback, json.dumps(record, ensure_ascii=False) + "\n")
        except OSError as exc:
            log.error("feedback write failed: %s", type(exc).__name__)
            return error(500, "internal_error", "feedback could not be stored")
        if not stored:
            log.warning("feedback full: the %d-byte limit is reached, nothing written", feedback_max_bytes)
            return error(503, "feedback_full", "feedback storage is full; this answer was not saved")
        log.info("feedback predicted=%s correct=%s text_stored=%s", record["predicted"], record["correct"], "text" in record)
        return JSONResponse(status_code=201, content={"stored": True, "text_stored": "text" in record})

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(WEB_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=WEB_DIR / "static"), name="static")
    return app


app = create_app()
