import json
import logging
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteError

from app.core.config import settings
from app.routers import discover, express, perform, personality
from app.routers.director import router as director_router
from app.routers.exports import router as export_router
from app.routers.platform import router
from app.routers.privacy import router as privacy_router
from app.routers.revisions import router as revisions_router
from app.schemas.platform import Error, Failure

log = logging.getLogger("uvicorn.error")
app = FastAPI(
    title="Unmute Studio",
    version="1.0",
    responses={code: {"model": Failure} for code in (401, 403, 404, 409, 422, 503)},
)
app.include_router(perform.router, prefix="/api/v1")
app.include_router(express.router, prefix="/api/v1")
app.include_router(personality.router, prefix="/api/v1")
app.include_router(discover.router, prefix="/api/v1")
app.include_router(router, prefix="/api/v1")
app.include_router(director_router, prefix="/api/v1")
app.include_router(export_router, prefix="/api/v1")
app.include_router(privacy_router, prefix="/api/v1")
app.include_router(revisions_router, prefix="/api/v1")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[str(settings.web_origin).rstrip("/")],
    allow_methods=["GET", "POST", "PATCH", "DELETE", "PUT"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)


def failure(request: Request, status: int, code: str):
    error = Error(
        code=code,
        message=code.replace("_", " ").capitalize(),
        retryable=status >= 500,
        request_id=request.state.request_id,
    )
    return JSONResponse(Failure(error=error).model_dump(mode="json"), status_code=status)


@app.exception_handler(StarletteError)
async def http_error(request: Request, exc: StarletteError):
    return failure(
        request, exc.status_code, exc.detail if isinstance(exc, HTTPException) else "http_error"
    )


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, exc: RequestValidationError):
    return failure(request, 422, "invalid_request")


@app.middleware("http")
async def trace(request: Request, call_next):
    request.state.request_id = uuid4()
    try:
        response = await call_next(request)
    except Exception as exc:
        log.error(
            json.dumps(dict(request_id=str(request.state.request_id), exception=type(exc).__name__))
        )
        response = failure(request, 503, "unavailable")
    response.headers["X-Request-ID"] = str(request.state.request_id)
    response.headers["Cache-Control"] = "no-store"
    log.info(
        json.dumps(
            dict(
                request_id=str(request.state.request_id),
                method=request.method,
                route=getattr(request.scope.get("route"), "path", None),
                status=response.status_code,
            )
        )
    )
    return response
