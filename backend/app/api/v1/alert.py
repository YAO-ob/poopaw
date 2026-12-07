"""POST /api/alert —— 告警查询 / 确认（统一入口，action 区分）。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.response import ApiResponse
from app.schemas.alert import AlertConfirmResponse, AlertItem, AlertRequest
from app.services import alert_service

router = APIRouter()


@router.post("/alert")
def alert_endpoint(body: AlertRequest, db: Session = Depends(get_db)):
    if body.action == "list":
        items, total = alert_service.list_alerts(
            db,
            device_id=body.device_id,
            level=body.level,
            is_confirmed=body.is_confirmed,
            page=body.page,
            page_size=body.page_size,
        )
        return ApiResponse.ok(
            {
                "items": [
                    AlertItem.model_validate(i).model_dump(mode="json") for i in items
                ],
                "total": total,
                "page": body.page,
                "page_size": body.page_size,
            }
        )

    # action == confirm
    alert = alert_service.confirm_alert(db, body.alert_id)  # type: ignore[arg-type]
    return ApiResponse.ok(
        AlertConfirmResponse.model_validate(alert).model_dump(mode="json")
    )
