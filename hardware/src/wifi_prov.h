#pragma once
#include <Arduino.h>

// ===== 网页配网（方案 B） =====
// WiFi 凭据保存在 Preferences（NVS）命名空间 "poopaw-wifi" 中，键为 ssid / pass，
// 与 LittleFS（图片缓存）完全独立。

// 读取 NVS 中保存的 WiFi 凭据。返回 true 表示已保存且 SSID 非空。
bool wifiConfigLoad(String& ssid, String& password);

// 写入 NVS（Preferences.putString 会自动提交；写完回读校验）。成功返回 true。
bool wifiConfigSave(const String& ssid, const String& password);

// 进入配网模式：开开放热点 "Poopaw-Setup"（192.168.4.1），启动 WebServer，
// 提供 GET /（配网页面）、GET /scan（扫描 WiFi）、POST /save（保存凭据并重启）。
// 本函数不返回：保存成功后由内部调用 ESP.restart() 重启，重启后以新配置连接。
void wifiProvisionRun();

// 正常 STA 联网成功后调用：注册 mDNS 服务并启动局域网配置 WebServer（端口 80）。
// 提供供监测 Web（后端代理）调用的设备 API：
//   GET  /api/device/wifi/status  -> 当前 WiFi 状态（不含密码）
//   GET  /api/device/wifi/scan    -> 扫描周围 WiFi
//   POST /api/device/wifi         -> 保存新 WiFi 到 NVS 并重启
// 同时本地配网页面 / 与 /scan、/save 在联网状态下也可用。
void wifiWebStartSta();

// 主循环中调用：处理 HTTP 请求；保存配置后的延迟重启也在这里执行。
void wifiWebLoop();
