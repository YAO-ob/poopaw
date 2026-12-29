"""设备 WiFi 配置服务：通过 mDNS 发现 ESP32，并代理调用设备的局域网 HTTP API。

ESP32 正常联网后由固件注册 mDNS 服务：
    _poopaw-device._tcp.local.（端口 80，TXT: device=LITTER-001）

设备端接口（设备本地 API，不属于后端 API.md 契约）：
    GET  /api/device/wifi/status  -> 当前 WiFi 状态（不含密码）
    GET  /api/device/wifi/scan    -> 扫描周围 WiFi（阻塞约 2s）
    POST /api/device/wifi         -> {"ssid": "...", "password": "..."} 保存到设备 NVS 并重启

说明：设备离线（首次配网、换到连不上的 WiFi）时，监测 Web 无法访问设备，
只能使用设备自身的热点配网页（Poopaw-Setup / 192.168.4.1）。
"""
from __future__ import annotations

import json
import logging
import socket
import threading
import time
from typing import Any, Optional
from urllib import error as urlerror
from urllib import request as urlrequest

from zeroconf import IPVersion, ServiceBrowser, Zeroconf

log = logging.getLogger("device_wifi")

SERVICE_TYPE = "_poopaw-device._tcp.local."
DEVICE_PORT = 80
_CACHE_TTL_S = 30.0
_DISCOVERY_TIMEOUT_S = 4.0  # mDNS 首次发现偶尔会慢（后端刚启动/响应丢包），留足余量


class DeviceOfflineError(RuntimeError):
    """局域网里找不到设备，或设备 HTTP 不可达。"""


class DeviceApiError(RuntimeError):
    """设备返回了 4xx/5xx、ok=false 或无法解析的内容。"""

    def __init__(self, message: str, http_status: int = 400):
        super().__init__(message)
        self.http_status = http_status


_cache_lock = threading.Lock()
# key = device_id 或 "*" -> (ip, 实际解析到的 device_id, 过期时间戳)
_cache: dict[str, tuple[str, str, float]] = {}


def clear_cache() -> None:
    """清空设备地址缓存（测试或设备重启后使用）。"""
    with _cache_lock:
        _cache.clear()


def _cache_get(key: str) -> Optional[tuple[str, str]]:
    with _cache_lock:
        item = _cache.get(key)
        if not item:
            return None
        ip, dev, expires = item
        if time.time() > expires:
            _cache.pop(key, None)
            return None
        return ip, dev


def _cache_put(key: str, ip: str, device_id: str) -> None:
    with _cache_lock:
        _cache[key] = (ip, device_id, time.time() + _CACHE_TTL_S)


class _DeviceListener:
    """收集 mDNS 浏览到的设备服务（回调在 zeroconf 自己的线程里执行）。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: list[tuple[str, str]] = []  # [(device_id, ip)]

    def add_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        try:
            info = zc.get_service_info(type_, name, timeout=1500)
        except Exception:  # noqa: BLE001
            info = None
        if not info:
            return
        ip = next((a for a in info.parsed_addresses() if ":" not in a), None)
        if not ip:
            return
        txt = info.properties or {}
        raw_device = txt.get(b"device")
        if isinstance(raw_device, (bytes, bytearray)):
            device_id = raw_device.decode("utf-8", errors="replace")
        else:
            device_id = name.split(".")[0]  # 没有 TXT 时退回 mDNS 实例名
        with self._lock:
            if not any(d == device_id and a == ip for d, a in self._items):
                self._items.append((device_id, ip))

    def update_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        self.add_service(zc, type_, name)

    def remove_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        pass

    def snapshot(self) -> list[tuple[str, str]]:
        with self._lock:
            return list(self._items)


def _discover(device_id: Optional[str]) -> Optional[tuple[str, str]]:
    """浏览 mDNS 服务，返回 (ip, device_id)；超时未找到返回 None。"""
    zc = Zeroconf(ip_version=IPVersion.V4Only, use_asyncio=False)
    listener = _DeviceListener()
    browser = ServiceBrowser(zc, SERVICE_TYPE, listener)
    try:
        deadline = time.time() + _DISCOVERY_TIMEOUT_S
        while True:
            items = listener.snapshot()
            if device_id:
                for dev, ip in items:
                    if dev.lower() == device_id.lower():
                        return ip, dev
            elif items:
                return items[0][1], items[0][0]
            if time.time() >= deadline:
                return None
            time.sleep(0.1)
    finally:
        try:
            browser.cancel()
        except Exception:  # noqa: BLE001
            pass
        try:
            zc.close()
        except Exception:  # noqa: BLE001
            pass


def _resolve(device_id: Optional[str], force: bool = False) -> tuple[str, str]:
    """返回 (ip, device_id)。优先使用 30s 地址缓存，force=True 时强制重新 mDNS 发现。"""
    key = device_id or "*"
    if not force:
        cached = _cache_get(key)
        if cached:
            return cached
        if key != "*":
            cached = _cache_get("*")
            if cached and cached[1].lower() == device_id.lower():  # type: ignore[union-attr]
                return cached
    found = _discover(device_id)
    if not found:
        raise DeviceOfflineError("设备不在线：局域网 mDNS 未发现设备")
    ip, dev = found
    _cache_put(key, ip, dev)
    _cache_put(dev, ip, dev)
    _cache_put("*", ip, dev)
    return ip, dev


def _http_json(
    method: str,
    ip: str,
    path: str,
    payload: Optional[dict[str, Any]] = None,
    timeout: float = 5.0,
) -> dict[str, Any]:
    """请求设备本地 API；返回解析后的 JSON（要求 ok=true）。"""
    url = f"http://{ip}:{DEVICE_PORT}{path}"
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urlrequest.Request(url, data=data, headers=headers, method=method)

    status = 0
    body = b""
    try:
        with urlrequest.urlopen(req, timeout=timeout) as resp:
            status = resp.status
            body = resp.read()
    except urlerror.HTTPError as e:
        status = e.code
        body = e.read()
    except (urlerror.URLError, TimeoutError, socket.timeout, ConnectionError, OSError) as e:
        reason = getattr(e, "reason", e)
        raise DeviceOfflineError(f"设备连接失败：{reason}") from e

    try:
        doc = json.loads(body.decode("utf-8")) if body else {}
    except (ValueError, UnicodeDecodeError) as e:
        raise DeviceApiError(f"设备返回了无法解析的内容（HTTP {status}）", status) from e
    if not isinstance(doc, dict):
        raise DeviceApiError(f"设备返回格式异常（HTTP {status}）", status)
    if status >= 400 or not doc.get("ok", False):
        raise DeviceApiError(str(doc.get("message") or f"设备返回错误（HTTP {status}）"), status)
    return doc


def _call_device(
    method: str,
    path: str,
    payload: Optional[dict[str, Any]] = None,
    device_id: Optional[str] = None,
    timeout: float = 5.0,
) -> dict[str, Any]:
    """发现设备并调用它；如果缓存的 IP 已失效，清缓存后重新 mDNS 发现再试一次。"""
    key = device_id or "*"
    had_cache = _cache_get(key) is not None
    for attempt in (0, 1):
        ip, _dev = _resolve(device_id, force=(attempt > 0))
        try:
            return _http_json(method, ip, path, payload, timeout)
        except DeviceOfflineError:
            clear_cache()
            if attempt == 0 and had_cache:
                continue  # 可能 DHCP 换了 IP：强制重新发现后再试一次
            raise
    raise DeviceOfflineError("设备不在线")


def get_status(device_id: Optional[str] = None) -> dict[str, Any]:
    """查询设备 WiFi 状态。设备离线不抛异常，返回 online=False（HTTP 200，code=0）。"""
    try:
        doc = _call_device("GET", "/api/device/wifi/status", device_id=device_id, timeout=4.0)
    except (DeviceOfflineError, DeviceApiError) as e:
        log.info("[device_wifi] status offline: %s", e)
        return {"online": False, "device_id": device_id}
    return {
        "online": True,
        "device_id": doc.get("device_id") or device_id,
        "mode": doc.get("mode"),
        "connected": bool(doc.get("connected")),
        "ssid": doc.get("ssid"),
        "rssi": doc.get("rssi"),
        "ip": doc.get("ip"),
        "saved": bool(doc.get("saved")),
    }


def scan(device_id: Optional[str] = None) -> dict[str, Any]:
    """让设备扫描周围 WiFi，返回 {"networks": [{ssid, rssi, secure}, ...]}。"""
    # 设备在 STA 模式下扫描会临时离网约 8~10s（扫描后自动重连回原 AP），超时放宽到 20s
    doc = _call_device("GET", "/api/device/wifi/scan", device_id=device_id, timeout=20.0)
    networks = doc.get("networks")
    return {"networks": networks if isinstance(networks, list) else []}


def _validate(ssid: str, password: str) -> None:
    """与设备端相同的校验规则（提前拦截，避免无谓的网络请求）。"""
    if not ssid:
        raise ValueError("SSID 不能为空")
    if len(ssid.encode("utf-8")) > 32:
        raise ValueError("SSID 不能超过 32 字节")
    if password:
        ok_len = 8 <= len(password) <= 63
        if len(password) == 64:
            ok_len = all(c in "0123456789abcdefABCDEF" for c in password)
        if not ok_len:
            raise ValueError("密码长度应为 8-63 位（或 64 位十六进制）")


def save(ssid: str, password: str = "", device_id: Optional[str] = None) -> dict[str, Any]:
    """把 SSID/密码写入设备 NVS（设备随后自动重启重连）。返回 {"message": ...}。"""
    ssid = ssid or ""
    password = password or ""
    _validate(ssid, password)
    doc = _call_device(
        "POST",
        "/api/device/wifi",
        payload={"ssid": ssid, "password": password},
        device_id=device_id,
        timeout=6.0,
    )
    # 设备即将重启，旧 IP 缓存不再可靠，强制下次重新发现
    clear_cache()
    return {"message": str(doc.get("message") or "配置已保存，正在重启连接")}
