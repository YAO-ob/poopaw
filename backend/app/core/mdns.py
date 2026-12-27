"""mDNS 注册：让后端电脑在局域网内可通过 poopaw.local 被 ESP32 发现。
ESP32 硬件端用 MDNS.queryHost("poopaw") 解析到本机 IP，无需硬编码 IP，
换 WiFi/热点后 IP 变了也能自动跟上，演示现场不用改代码重新烧录。
"""
from __future__ import annotations

import logging
import socket
from typing import List, Optional

from zeroconf import IPVersion, ServiceInfo, Zeroconf

log = logging.getLogger("mdns")

_MDNS_HOST = "poopaw"               # 对应 poopaw.local
_MDNS_PORT = 8000
_SERVICE_TYPE = "_poopaw._tcp.local."
_SERVICE_NAME = f"PoopawBackend.{_SERVICE_TYPE}"

_zeroconf: Optional[Zeroconf] = None
_service_info: Optional[ServiceInfo] = None


def _primary_lan_ip() -> Optional[str]:
    """取实际联网网卡的 IP（连外网 socket 的本地地址），避开 VMware/Hyper-V 等虚拟网卡。"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(2)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    return None


def _is_virtual_nic_ip(ip: str) -> bool:
    """判断是否疑似虚拟网卡地址（仅用于无外网时的回退过滤）。"""
    # 虚拟网卡主机地址通常以 .1 结尾（VMware VMnet1/VMnet8、Hyper-V 默认网关）
    if ip.endswith(".1"):
        return True
    if ip.startswith("192.168.56."):   # VirtualBox host-only
        return True
    if ip.startswith("192.168.99."):   # Docker / Minikube
        return True
    return False


def _get_lan_ips() -> List[str]:
    """获取用于 mDNS 广播的本机 IPv4：优先只广播真实物理网卡，过滤虚拟网卡。"""
    # 优先取实际联网网卡 IP（连手机热点/路由器且有外网时最准，只广播这一个）
    primary = _primary_lan_ip()
    if primary:
        return [primary]
    # 无外网时回退：枚举所有非回环 IPv4，过滤掉疑似虚拟网卡的地址
    ips: List[str] = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None):
            ip = info[4][0]
            if ":" in ip or ip.startswith("127."):
                continue
            if _is_virtual_nic_ip(ip):
                continue
            if ip not in ips:
                ips.append(ip)
    except Exception:
        pass
    return ips


def start_mdns() -> None:
    global _zeroconf, _service_info
    if _zeroconf is not None:
        return
    ips = _get_lan_ips()
    if not ips:
        log.warning("[mDNS] no LAN IP found, skip registration")
        return
    # use_asyncio=False：强制 zeroconf 起独立线程跑自己的事件循环。
    # 默认 None 会在检测到已有运行循环（uvicorn）时 attach 到主循环，导致
    # register_service 的阻塞等待与主循环死锁 → EventLoopBlocked，整个后端
    # 启动失败。FastAPI/uvicorn 环境必须显式设为 False（参考 zeroconf 文档：
    # "Set to False when running inside an environment that already has an event loop"）。
    _zeroconf = Zeroconf(ip_version=IPVersion.V4Only, use_asyncio=False)
    _service_info = ServiceInfo(
        type_=_SERVICE_TYPE,
        name=_SERVICE_NAME,
        addresses=[socket.inet_aton(ip) for ip in ips],
        port=_MDNS_PORT,
        properties={},
        server=f"{_MDNS_HOST}.local.",
    )
    try:
        _zeroconf.register_service(_service_info)
    except Exception as e:
        # mDNS 注册失败不应拖垮整个后端启动（演示现场网络异常时降级为不可被发现）
        log.warning("[mDNS] register_service failed: %s", e)
        _zeroconf.close()
        _zeroconf = None
        _service_info = None
        return
    log.info("[mDNS] registered %s.local -> %s (port %d)", _MDNS_HOST, ips, _MDNS_PORT)


def stop_mdns() -> None:
    global _zeroconf, _service_info
    if _zeroconf is not None:
        try:
            if _service_info is not None:
                _zeroconf.unregister_service(_service_info)
            _zeroconf.close()
        except Exception:
            pass
        _zeroconf = None
        _service_info = None
        log.info("[mDNS] unregistered")
