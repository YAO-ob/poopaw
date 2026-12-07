"""路由聚合：挂载所有 v1 业务路由。"""
from fastapi import APIRouter

from app.api.v1 import alert, analysis, records, trend, upload

api_router = APIRouter()

api_router.include_router(upload.router, tags=["upload"])
api_router.include_router(analysis.router, tags=["analysis"])
api_router.include_router(records.router, tags=["records"])
api_router.include_router(trend.router, tags=["trend"])
api_router.include_router(alert.router, tags=["alert"])
