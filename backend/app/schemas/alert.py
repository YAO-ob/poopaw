"""告警相关 schema。"""
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import IsoDateTime, ORMModel, PaginatedResponse


class AlertItem(ORMModel):
    alert_id: str
    analysis_id: Optional[str] = None
    device_id: str
    type: str
    level: str
    message: str
    is_confirmed: bool
    confirmed_at: Optional[IsoDateTime] = None
    created_at: IsoDateTime


class AlertListResponse(PaginatedResponse[AlertItem]):
    pass


class AlertConfirmResponse(ORMModel):
    alert_id: str
    is_confirmed: bool
    confirmed_at: IsoDateTime


class AlertRequest(BaseModel):
    """POST /api/alert 统一请求体，action 区分查询/确认。"""
    action: Literal["list", "confirm"]

    # --- list 用 ---
    device_id: Optional[str] = None
    level: Optional[str] = None
    is_confirmed: Optional[bool] = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)

    # --- confirm 用 ---
    alert_id: Optional[str] = None

    @model_validator(mode="after")
    def _validate_action(self) -> "AlertRequest":
        if self.action == "confirm" and not self.alert_id:
            raise ValueError("alert_id is required when action='confirm'")
        return self
