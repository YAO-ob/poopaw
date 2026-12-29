// ===== 宠物猫粪便健康监测系统 —— 硬件端配置 =====
// 所有可调参数集中在此，修改后重新编译烧录即可。
// 严格遵守后端契约：backend/API.md（timestamp = Unix 毫秒，响应 {code,message,data}）

#pragma once

// ---------------- WiFi ----------------
// 真实凭据放在同目录 config_local.h（已被 .gitignore 忽略，不进仓库）。
// 若 config_local.h 不存在，回退到下面的占位符（编译能过，但连不上 WiFi）。
#if __has_include("config_local.h")
#include "config_local.h"
#else
#define WIFI_SSID        "YOUR_WIFI_SSID"
#define WIFI_PASSWORD    "YOUR_WIFI_PASSWORD"
#endif
#define WIFI_TIMEOUT_MS  20000          // 连接超时

// ---------------- 后端 ----------------
// 使用 mDNS 固定域名寻址：后端启动时广播 poopaw.local → 本机IP，
// 硬件用 MDNS.queryHost("poopaw") 解析，换 WiFi/热点后 IP 变了也能自动跟上，
// 演示现场无需改代码重新烧录。后端需监听 0.0.0.0:8000 并启动 mDNS 注册。
#define BACKEND_BASE     "http://poopaw.local:8000"
#define BACKEND_PATH_UPLOAD    "/api/upload"
#define BACKEND_PATH_ANALYSIS  "/api/analysis"   // 最终为 /api/analysis/{id}
#define HTTP_TIMEOUT_MS  8000

// ---------------- 设备 ----------------
#define DEVICE_ID        "LITTER-001"

// ---------------- NTP 时间（必须，timestamp 要毫秒级） ----------------
#define NTP_SERVER1      "pool.ntp.org"
#define NTP_SERVER2      "ntp.aliyun.com"
#define NTP_SYNC_TIMEOUT_MS 20000        // 启动同步超时；超时则持续后台重试

// ---------------- 摄像头 ----------------
// OV2640 默认；分辨率可配：FRAMESIZE_QVGA / SVGA / XGA / SXGA / UXGA
// SVGA(800x600) JPEG 体积与画质均衡，PSRAM 压力小，推荐
#define CAM_FRAMESIZE     FRAMESIZE_SVGA
#define CAM_JPEG_QUALITY  12            // 0~63，越小画质越好体积越大
// ⚠ ESP32-WROVER-DEV V1.6 没有 AI-Thinker 的 GPIO4 白光补光灯：
//   这块板的 GPIO4 是摄像头数据线 D0，驱动它会破坏图像。
#define CAM_FLASH_PIN     -1            // -1 = 无补光灯引脚（不驱动任何 GPIO）
#define CAM_USE_FLASH     0             // 1=拍照时点亮补光灯（仅 AI-Thinker ESP32-CAM 用）
#define CAM_WARMUP_MS     800           // 补光灯点亮后稳定时间

// ---------------- HX711 称重 ----------------
#define HX711_DOUT_PIN    33            // DT / DOUT（WROVER-DEV 板未引出 GPIO16，改用空闲 GPIO33）
#define HX711_SCK_PIN     12            // SCK —— GPIO12 为 MTDI 启动管脚，必须外接 10k 下拉电阻到 GND！
#define SCALE_GAIN        128           // 通道A增益
// 标定：放已知砝码后调整，使 get_units() 返回克数。默认 1.0（需现场标定）
#define SCALE_CALIBRATION 420.0f        // 示例值，务必用砝码实测校准

// 排便事件判定阈值（均可调）
#define SCALE_TRIGGER_GRAMS    20.0f     // 重量增量超过该值判定"有猫进入"
#define SCALE_RELEASE_GRAMS    10.0f     // 重量回落到基线+该值内判定"离开"
#define SCALE_STABLE_GRAMS     5.0f      // 稳定判定：相邻采样波动小于该值
#define SCALE_MIN_OCCUPY_MS    3000      // 最短停留时间，防止猫短暂踩踏误触发
#define SCALE_DEBOUNCE_MS      30000     // 事件后冷却防抖，期间不再触发
#define SCALE_SAMPLE_INTERVAL_MS 200     // 称重采样间隔
#define SCALE_TARE_SAMPLES     20        // 上电去皮采样次数

// ---------------- 分析轮询 ----------------
#define POLL_INTERVAL_MS   1000          // 轮询间隔
#define POLL_TIMEOUT_MS    180000        // 轮询总超时(3min)

// ---------------- 健康判定（屏显用） ----------------
#define HEALTH_SCORE_WARN  60            // 健康分低于此值 → 橙色警告
#define HEALTH_SCORE_CRIT  40            // 低于此值 → 红色警告

// ---------------- 断网缓存补传 ----------------
#define CACHE_MAX_FILES    20            // LittleFS 最多缓存张数（满则丢弃最旧）
#define RETRY_INTERVAL_MS  30000         // 缓存补传重试间隔

// ---------------- 调试 ----------------
#define SERIAL_BAUD        115200
#define DBG_LOG            1             // 1=串口打印详细日志
