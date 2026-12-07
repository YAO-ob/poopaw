"""统一响应信封 + 业务异常。"""
from typing import Any, Generic, Optional, TypeVar

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

T = TypeVar("T")


class ApiResponse(Generic[T]):
    """统一响应结构：{code, message, data}。"""

    @staticmethod
    def ok(data: Optional[Any] = None, message: str = "ok") -> dict:
        return {"code": 0, "message": message, "data": data}

    @staticmethod
    def fail(code: int, message: str, http_status: int = 400) -> "BizError":
        return BizError(code=code, message=message, http_status=http_status)


class BizError(HTTPException):
    """业务异常：携带业务 code 与 message，由全局异常处理器转成统一信封。"""

    def __init__(self, code: int, message: str, http_status: int = 400):
        super().__init__(status_code=http_status, detail=message)
        self.code = code
        self.message = message


# ---------- 常用错误码快捷构造 ----------
class Err:
    BAD_REQUEST = 40000
    NOT_FOUND = 40400
    CONFLICT = 40900
    VALIDATION = 42200
    INTERNAL = 50000
    UNAVAILABLE = 50300

    @staticmethod
    def bad_request(msg: str = "bad request") -> BizError:
        return BizError(Err.BAD_REQUEST, msg, 400)

    @staticmethod
    def not_found(msg: str = "not found") -> BizError:
        return BizError(Err.NOT_FOUND, msg, 404)

    @staticmethod
    def conflict(msg: str = "conflict") -> BizError:
        return BizError(Err.CONFLICT, msg, 409)

    @staticmethod
    def internal(msg: str = "internal error") -> BizError:
        return BizError(Err.INTERNAL, msg, 500)

    @staticmethod
    def unavailable(msg: str = "service unavailable") -> BizError:
        return BizError(Err.UNAVAILABLE, msg, 503)


async def biz_error_handler(_: Request, exc: BizError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.code, "message": exc.message, "data": None},
    )


async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"code": Err.INTERNAL, "message": str(exc), "data": None},
    )
