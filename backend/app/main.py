import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import config
from app.api.routes import router
from app.schemas.errors import ApiError

log = logging.getLogger("finlens")
app = FastAPI(title="FinLens AI")

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
                   expose_headers=["X-Mock-Data", "X-Citation-Check"])


@app.middleware("http")
async def flag_mock_data(request: Request, call_next):
    response = await call_next(request)
    if config.MOCK_MODE:
        response.headers["X-Mock-Data"] = "1"
    return response


def _err(status: int, code: str, detail: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": detail, "error_code": code})


@app.exception_handler(ApiError)
async def api_error_handler(request: Request, exc: ApiError):
    return _err(exc.status_code, exc.error_code, exc.detail)


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    code = "INVALID_QUESTION" if request.url.path.endswith("/api/ask") else "VALIDATION_ERROR"
    msg = "; ".join(f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors())
    return _err(422, code, msg or "Invalid request.")


@app.exception_handler(StarletteHTTPException)
async def http_handler(request: Request, exc: StarletteHTTPException):
    return _err(exc.status_code, "NOT_FOUND" if exc.status_code == 404 else "HTTP_ERROR", str(exc.detail))


@app.exception_handler(Exception)
async def unhandled_handler(request: Request, exc: Exception):
    http_status = getattr(exc, "http_status", None)
    error_code = getattr(exc, "error_code", None)
    if isinstance(http_status, int) and isinstance(error_code, str):
        return _err(http_status, error_code, str(exc) or error_code)
    log.exception("unhandled error on %s", request.url.path)
    return _err(500, "INTERNAL_ERROR", "Unexpected backend error.")


app.include_router(router)

_FRONTEND_DIST = config.ROOT / "frontend" / "dist"
if _FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIST), html=True), name="frontend")
else:
    @app.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        return {"service": "FinLens AI", "status": "ok", "docs": "/docs", "health": "/api/health"}
