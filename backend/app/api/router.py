"""路由聚合：挂载所有 v1 业务路由。"""
from fastapi import APIRouter

from app.api.v1 import alert, analysis, cats, chat, diary, records, settings, trend, upload

api_router = APIRouter()

api_router.include_router(upload.router, tags=["upload"])
api_router.include_router(analysis.router, tags=["analysis"])
api_router.include_router(records.router, tags=["records"])
api_router.include_router(trend.router, tags=["trend"])
api_router.include_router(alert.router, tags=["alert"])
api_router.include_router(chat.router, tags=["chat"])
api_router.include_router(diary.router, tags=["diary"])
api_router.include_router(cats.router, tags=["cats"])
api_router.include_router(settings.router, tags=["settings"])
