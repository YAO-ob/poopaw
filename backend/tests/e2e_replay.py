"""E2E 回放：用 requests 构造与固件【逐字节一致】的 multipart 报文，验证上传→轮询→降级链。

报文构造严格复刻 hardware/src/net.cpp:115-153（boundary、字段顺序 file→device_id→
timestamp→weight_g、JPEG 二进制、CRLF 位置）。唯一事实源：backend/API.md。

用法（在 backend 目录下）：
    .\\.venv\\Scripts\\python.exe tests\\e2e_replay.py
"""
from __future__ import annotations

import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

try:
    import requests  # type: ignore
except ImportError:  # pragma: no cover - 兜底
    print("[FATAL] requests 未安装，请先 pip install requests", file=sys.stderr)
    sys.exit(2)

# ---- 与固件一致的常量（hardware/include/config.h + hardware/src/net.cpp:115）----
BOUND = b"----Esp32CamBnd7f3a9c"
DEVICE_ID = "LITTER-001"
BASE = "http://127.0.0.1:8000"
UPLOAD_URL = f"{BASE}/api/upload"

# 测试图目录（相对本文件：backend/tests -> backend/storage/uploads）
UPLOADS_DIR = Path(__file__).resolve().parent.parent / "storage" / "uploads"

SHANGHAI = timezone(timedelta(hours=8))


def build_firmware_body(jpg: bytes, ts_ms: int, weight_g: float | None) -> bytes:
    """逐字节复刻 hardware/src/net.cpp:122-153 的 multipart 报文体。"""
    head_file = (
        b"--" + BOUND + b"\r\n"
        b'Content-Disposition: form-data; name="file"; filename="capture.jpg"\r\n'
        b"Content-Type: image/jpeg\r\n\r\n"
    )
    part_dev = (
        b"--" + BOUND + b"\r\n"
        b'Content-Disposition: form-data; name="device_id"\r\n\r\n'
        + DEVICE_ID.encode() + b"\r\n"
    )
    part_ts = (
        b"--" + BOUND + b"\r\n"
        b'Content-Disposition: form-data; name="timestamp"\r\n\r\n'
        + str(ts_ms).encode() + b"\r\n"
    )
    # weight_g 可选：固件 isfinite(weight) 为假时不传（net.cpp:130-133）
    if weight_g is not None:
        w_str = f"{weight_g:.1f}"  # 固件 snprintf "%.1f"（net.cpp:119）
        part_w = (
            b"--" + BOUND + b"\r\n"
            b'Content-Disposition: form-data; name="weight_g"\r\n\r\n'
            + w_str.encode() + b"\r\n"
        )
    else:
        part_w = b""
    tail = b"--" + BOUND + b"--\r\n"

    # 固件发送序：headFile -> jpg -> "\r\n" -> partDev -> partTs -> [partW] -> tail
    return head_file + jpg + b"\r\n" + part_dev + part_ts + part_w + tail


def find_jpeg() -> Path:
    """在 storage/uploads 里找第一张真正的 JPEG（校验魔数 FF D8 FF）。"""
    for p in sorted(UPLOADS_DIR.glob("*.jpg")):
        head = p.read_bytes()[:3]
        if head == b"\xff\xd8\xff":
            return p
    raise FileNotFoundError(f"未在 {UPLOADS_DIR} 找到合法 JPEG")


def show_body_evidence(body: bytes, has_weight: bool) -> None:
    """打印报文字节级证据，证明确与固件同构。"""
    delim = b"--" + BOUND
    crlf = b"\r\n"
    print(f"  body_len       = {len(body)}")
    # 含尾部分隔符：3 个必选段(file/dev/ts) + 1 个可选段(weight) + 1 个 closing = 4~5
    print(f"  boundary_occur = {body.count(delim)}（含 closing，预期 {4 + (1 if has_weight else 0)}）")
    print(f"  starts_with    = {body[:len(delim)] == delim}")
    print(f"  ends_with      = {body.endswith(delim + b'--' + crlf)}")
    print(f"  head_preview   = {body[:140]!r}")
    # 字段顺序校验：仅在字段实际出现时断言（weight_g 可选，缺省时 find=-1 不参与比较）
    order = [
        (b'filename="capture.jpg"', "file"),
        (b'name="device_id"', "device_id"),
        (b'name="timestamp"', "timestamp"),
    ]
    if has_weight:
        order.append((b'name="weight_g"', "weight_g"))
    idxs = [(name, body.find(mark)) for mark, name in order]
    for (n1, i1), (n2, i2) in zip(idxs, idxs[1:]):
        assert 0 <= i1 < i2, f"字段顺序错误：{n1} 应在 {n2} 前（i1={i1}, i2={i2}）"


def upload(jpg: bytes, ts_ms: int, weight_g: float | None) -> str:
    body = build_firmware_body(jpg, ts_ms, weight_g)
    print(f"\n=== POST /api/upload  weight_g={weight_g} ===")
    show_body_evidence(body, has_weight=weight_g is not None)
    headers = {
        # 与固件 net.cpp:142 完全一致的 Content-Type（boundary 不带前导 --）
        "Content-Type": f"multipart/form-data; boundary={BOUND.decode()}",
    }
    t0 = time.time()
    r = requests.post(UPLOAD_URL, data=body, headers=headers, timeout=30)
    dt = (time.time() - t0) * 1000
    print(f"  http_status    = {r.status_code}  ({dt:.0f} ms)")
    print(f"  response_json  = {r.text[:400]}")
    assert r.status_code == 200, f"期望 200，实际 {r.status_code}: {r.text[:300]}"
    payload = r.json()
    assert payload.get("code") == 0, f"code 非 0: {payload}"
    data = payload["data"]
    aid = data.get("analysis_id")
    assert aid, f"返回 data 无 analysis_id: {data}"
    assert data.get("status") == "pending", f"初始 status 应 pending: {data}"
    assert data.get("device_id") == DEVICE_ID, f"device_id 回传不一致: {data}"
    print(f"  analysis_id    = {aid}")
    return aid


def poll(aid: str, timeout_s: int = 180) -> dict:
    print(f"\n=== 轮询 GET /api/analysis/{aid} ===")
    url = f"{BASE}/api/analysis/{aid}"
    for i in range(timeout_s):
        r = requests.get(url, timeout=15)
        assert r.status_code == 200, f"轮询 HTTP {r.status_code}: {r.text[:200]}"
        data = r.json()["data"]
        status = data["status"]
        print(f"  poll {i:>3}: status={status}")
        if status in ("completed", "failed"):
            return data
        time.sleep(1)
    raise TimeoutError(f"轮询 {timeout_s}s 未到终态，最后 status={status}")


def verify(aid: str, detail: dict, ts_ms_sent: int, weight_sent: float | None) -> None:
    print("\n=== 校验完成态字段（契约 API.md §2）===")
    print(f"  analysis_id   = {detail.get('analysis_id')}")
    print(f"  device_id     = {detail.get('device_id')}")
    print(f"  status        = {detail.get('status')}")
    print(f"  captured_at   = {detail.get('captured_at')}")
    print(f"  weight_g      = {detail.get('weight_g')}")
    print(f"  health_score  = {detail.get('health_score')}")
    print(f"  has_blood     = {detail.get('has_blood')}")
    print(f"  has_mucus     = {detail.get('has_mucus')}")
    print(f"  color         = {detail.get('color')}")
    print(f"  shape         = {detail.get('shape')}")
    print(f"  advice        = {(detail.get('advice') or '')[:60]}")
    raw = detail.get("raw_features") or {}
    pipe = (raw.get("pipeline") or {}) if isinstance(raw, dict) else {}
    print(f"  pipeline.degraded = {pipe.get('degraded')}  reason/used: vlm_used={((raw.get('vlm') or {}).get('used'))}")

    assert detail["status"] == "completed", f"非 completed: {detail['status']}"
    assert detail["analysis_id"] == aid
    assert detail["device_id"] == DEVICE_ID

    # —— 降级链证据：无 VLM key 时也必须产出确定性字段 ——
    assert detail["health_score"] is not None and isinstance(detail["health_score"], int)
    assert 0 <= detail["health_score"] <= 100, "health_score 越界"
    assert detail["color"] is not None, "降级链未产出 color"
    assert detail["shape"] is not None, "降级链未产出 shape"
    assert detail["has_blood"] is not None, "降级链未产出 has_blood"
    assert detail["has_mucus"] is not None, "降级链未产出 has_mucus"
    assert detail["advice"] is not None, "降级链未产出 advice"
    assert detail["raw_features"] is not None, "降级链未产出 raw_features"
    # 后端无 .env → VLM 未启用 → degraded 应为 True（pipeline.py:108-112）
    assert pipe.get("degraded") is True, "预期降级链 degraded=True（无 VLM key）"

    # —— 字段/时区契约 ——
    cap = detail["captured_at"]
    assert cap.endswith("+08:00"), f"captured_at 应带东八区时区: {cap}"  # API.md §0.3
    cap_dt = datetime.fromisoformat(cap)
    sent_dt = datetime.fromtimestamp(ts_ms_sent / 1000, tz=SHANGHAI)
    # 同一自然日（允许秒级误差，避免时钟边界抖动）
    assert cap_dt.date() == sent_dt.date(), f"日期不一致 sent={sent_dt.date()} got={cap_dt.date()}"

    # —— weight_g 可选字段回传 ——
    if weight_sent is None:
        assert detail["weight_g"] is None, "未传 weight_g 时回传应为 null"
    else:
        assert abs(float(detail["weight_g"]) - weight_sent) < 0.05, \
            f"weight_g 回传不一致 sent={weight_sent} got={detail['weight_g']}"

    print("  [OK] 全部断言通过")


def main() -> int:
    jpg_path = find_jpeg()
    jpg = jpg_path.read_bytes()
    print(f"测试图: {jpg_path.name}  ({len(jpg)} bytes, 魔数 {jpg[:3].hex()})")

    # 用例 1：带 weight_g（验证可选字段有值路径 + 回传）
    ts1 = int(time.time() * 1000)
    aid1 = upload(jpg, ts1, weight_g=42.5)
    d1 = poll(aid1)
    verify(aid1, d1, ts1, 42.5)

    # 用例 2：不带 weight_g（验证可选字段缺省路径，固件 isfinite=false 场景）
    ts2 = int(time.time() * 1000)
    aid2 = upload(jpg, ts2, weight_g=None)
    d2 = poll(aid2)
    verify(aid2, d2, ts2, None)

    print("\n========================================")
    print("E2E 回放全部通过：上传报文与固件逐字节同构，降级链产出确定性结果。")
    print(f"  analysis_id(带称重) = {aid1}")
    print(f"  analysis_id(无称重) = {aid2}")
    print("========================================")
    return 0


if __name__ == "__main__":
    sys.exit(main())
