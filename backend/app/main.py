"""FastAPI 应用入口。"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.router import api_router
from app.core.config import get_settings
from app.core.database import init_db
from app.core.mdns import start_mdns, stop_mdns
from app.core.response import BizError, Err, biz_error_handler, unhandled_exception_handler

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 开发环境一键建表（生产请走 Alembic：alembic upgrade head）
    init_db()
    start_mdns()
    try:
        yield
    finally:
        stop_mdns()


app = FastAPI(
    title=settings.APP_NAME,
    description="宠物猫粪便健康监测与预警系统 —— 后端接口契约见 API.md",
    version="1.0.0",
    lifespan=lifespan,
)

# ---------- CORS ----------
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    # 允许任意局域网 IP 的前端（如 http://192.168.x.x:5173），IP 变了也不用改
    allow_origin_regex=r"https?://[^/]+:5173",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------- 静态文件：上传的图片（含日记照片）通过 /uploads/... 访问 ----------
app.mount(
    "/uploads",
    StaticFiles(directory=str(settings.upload_dir_path)),
    name="uploads",
)

# ---------- 统一异常处理 ----------
app.add_exception_handler(BizError, biz_error_handler)
app.add_exception_handler(Exception, unhandled_exception_handler)


def _json_safe(obj):
    """递归把不可 JSON 序列化的对象（如 ctx 里的异常）转成字符串，保证响应可输出。"""
    import json

    try:
        json.dumps(obj)
        return obj
    except TypeError:
        if isinstance(obj, dict):
            return {k: _json_safe(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [_json_safe(v) for v in obj]
        return str(obj)


@app.exception_handler(RequestValidationError)
async def _validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    """把 FastAPI 的 422 校验失败转成统一信封。"""
    return JSONResponse(
        status_code=422,
        content={
            "code": Err.VALIDATION,
            "message": "validation error",
            "data": _json_safe(exc.errors()),
        },
    )


# ---------- 路由 ----------
app.include_router(api_router, prefix="/api")


@app.get("/health", tags=["system"])
def health():
    return {"code": 0, "message": "ok", "data": {"status": "up", "env": settings.APP_ENV}}
