// ============================================================================
//  宠物猫粪便健康监测 —— Wokwi 网页版单文件演示（云编译，无需本地工具链）
//  ----------------------------------------------------------------------------
//  用途：在没有真实硬件时，用 Wokwi 在线仿真验证「称重触发排便 → 拍照 →
//        HTTP 上传 → 轮询结果 → 彩屏显示」整条主流程，以及断网缓存降级。
//
//  与真实固件（hardware/src，TFT_eSPI）的关系：
//    - 业务逻辑（状态机 / 排便判定 / 上传 multipart / 轮询 / 缓存）完全一致。
//    - 仅显示底层改用 Adafruit_ILI9341（引脚在构造函数里传，无需 User_Setup，
//      方便在 wokwi.com 网页版直接编译运行）；屏显内容与真机一致。
//    - 摄像头与 HX711 用软件模拟（Wokwi 上这两个外设不可用 / 无对应模型接线）。
//
//  运行：在 wokwi.com 新建 ESP32 工程，加 ILI9341 屏，按下方注释接线，
//        把本文件整个粘进编辑器，点运行即可（Wokwi 云端编译）。
//  注意：Wokwi 云端无法访问你本机的 127.0.0.1:8000。要跑通「上传→轮询→结果」
//        的成功路径，需把后端用隧道（如 ngrok http 8000）暴露到公网，并把下面
//        BACKEND_BASE 改成公网地址。否则会走到「网络异常→缓存→补传」分支，
//        同样能验证降级逻辑。
// ============================================================================

#include <Arduino.h>
#include <SPI.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ILI9341.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <LittleFS.h>
#include <time.h>
#include <sys/time.h>
#include <math.h>

// ---------------- 配置（与 hardware/include/config.h 保持一致） ----------------
#define WIFI_SSID        "YOUR_WIFI_SSID"   // Wokwi 仿真会自动连上虚拟 WiFi
#define WIFI_PASSWORD    "YOUR_WIFI_PASSWORD"
#define WIFI_TIMEOUT_MS  20000

#define BACKEND_BASE     "http://127.0.0.1:8000"   // ← 跑成功路径改成公网隧道地址
#define BACKEND_PATH_UPLOAD    "/api/upload"
#define BACKEND_PATH_ANALYSIS  "/api/analysis"
#define HTTP_TIMEOUT_MS  8000

#define DEVICE_ID        "LITTER-001"

#define NTP_SERVER1      "pool.ntp.org"
#define NTP_SERVER2      "ntp.aliyun.com"
#define NTP_SYNC_TIMEOUT_MS 20000

#define SCALE_TRIGGER_GRAMS    20.0f
#define SCALE_RELEASE_GRAMS    10.0f
#define SCALE_MIN_OCCUPY_MS    3000
#define SCALE_DEBOUNCE_MS      30000
#define SCALE_SAMPLE_INTERVAL_MS 200

#define POLL_INTERVAL_MS   1000
#define POLL_TIMEOUT_MS    180000

#define HEALTH_SCORE_WARN  60
#define HEALTH_SCORE_CRIT  40

#define CACHE_MAX_FILES    20
#define RETRY_INTERVAL_MS  30000

#define SERIAL_BAUD        115200
#define LOG(...) Serial.printf(__VA_ARGS__)

// ---------------- ILI9341 接线（仿真用 VSPI 23/18/15/2，已在 wokwi.com 验证可渲染） ----------------
// 注：真机走 HSPI(13/14/15/2)；Wokhi 仿真对 VSPI 渲染最稳定，故仿真版用 23/18。
#define TFT_MOSI  23
#define TFT_SCK   18
#define TFT_CS    15
#define TFT_DC    2
#define TFT_RST   4
// BL -> 3V3

// ============================================================================
//  仿真用最小有效 JPEG（16x16 棕色），代替 OV2640 实拍
// ============================================================================
static const uint8_t SIM_FAKE_JPEG[] = {
  0xFF, 0xD8, 0xFF, 0xE0, 0x00, 0x10, 0x4A, 0x46, 0x49, 0x46, 0x00, 0x01, 0x01, 0x00, 0x00, 0x01,
  0x00, 0x01, 0x00, 0x00, 0xFF, 0xDB, 0x00, 0x43, 0x00, 0x0D, 0x09, 0x0A, 0x0B, 0x0A, 0x08, 0x0D,
  0x0B, 0x0A, 0x0B, 0x0E, 0x0E, 0x0D, 0x0F, 0x13, 0x20, 0x15, 0x13, 0x12, 0x12, 0x13, 0x27, 0x1C,
  0x1E, 0x17, 0x20, 0x2E, 0x29, 0x31, 0x30, 0x2E, 0x29, 0x2D, 0x2C, 0x33, 0x3A, 0x4A, 0x3E, 0x33,
  0x36, 0x46, 0x37, 0x2C, 0x2D, 0x40, 0x57, 0x41, 0x46, 0x4C, 0x4E, 0x52, 0x53, 0x52, 0x32, 0x3E,
  0x5A, 0x61, 0x5A, 0x50, 0x60, 0x4A, 0x51, 0x52, 0x4F, 0xFF, 0xDB, 0x00, 0x43, 0x01, 0x0E, 0x0E,
  0x0E, 0x13, 0x11, 0x13, 0x26, 0x15, 0x15, 0x26, 0x4F, 0x35, 0x2D, 0x35, 0x4F, 0x4F, 0x4F, 0x4F,
  0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F,
  0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F,
  0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0x4F, 0xFF, 0xC0,
  0x00, 0x11, 0x08, 0x00, 0x10, 0x00, 0x10, 0x03, 0x01, 0x22, 0x00, 0x02, 0x11, 0x01, 0x03, 0x11,
  0x01, 0xFF, 0xC4, 0x00, 0x1F, 0x00, 0x00, 0x01, 0x05, 0x01, 0x01, 0x01, 0x01, 0x01, 0x01, 0x00,
  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09,
  0x0A, 0x0B, 0xFF, 0xC4, 0x00, 0xB5, 0x10, 0x00, 0x02, 0x01, 0x03, 0x03, 0x02, 0x04, 0x03, 0x05,
  0x05, 0x04, 0x04, 0x00, 0x00, 0x01, 0x7D, 0x01, 0x02, 0x03, 0x00, 0x04, 0x11, 0x05, 0x12, 0x21,
  0x31, 0x41, 0x06, 0x13, 0x51, 0x61, 0x07, 0x22, 0x71, 0x14, 0x32, 0x81, 0x91, 0xA1, 0x08, 0x23,
  0x42, 0xB1, 0xC1, 0x15, 0x52, 0xD1, 0xF0, 0x24, 0x33, 0x62, 0x72, 0x82, 0x09, 0x0A, 0x16, 0x17,
  0x18, 0x19, 0x1A, 0x25, 0x26, 0x27, 0x28, 0x29, 0x2A, 0x34, 0x35, 0x36, 0x37, 0x38, 0x39, 0x3A,
  0x43, 0x44, 0x45, 0x46, 0x47, 0x48, 0x49, 0x4A, 0x53, 0x54, 0x55, 0x56, 0x57, 0x58, 0x59, 0x5A,
  0x63, 0x64, 0x65, 0x66, 0x67, 0x68, 0x69, 0x6A, 0x73, 0x74, 0x75, 0x76, 0x77, 0x78, 0x79, 0x7A,
  0x83, 0x84, 0x85, 0x86, 0x87, 0x88, 0x89, 0x8A, 0x92, 0x93, 0x94, 0x95, 0x96, 0x97, 0x98, 0x99,
  0x9A, 0xA2, 0xA3, 0xA4, 0xA5, 0xA6, 0xA7, 0xA8, 0xA9, 0xAA, 0xB2, 0xB3, 0xB4, 0xB5, 0xB6, 0xB7,
  0xB8, 0xB9, 0xBA, 0xC2, 0xC3, 0xC4, 0xC5, 0xC6, 0xC7, 0xC8, 0xC9, 0xCA, 0xD2, 0xD3, 0xD4, 0xD5,
  0xD6, 0xD7, 0xD8, 0xD9, 0xDA, 0xE1, 0xE2, 0xE3, 0xE4, 0xE5, 0xE6, 0xE7, 0xE8, 0xE9, 0xEA, 0xF1,
  0xF2, 0xF3, 0xF4, 0xF5, 0xF6, 0xF7, 0xF8, 0xF9, 0xFA, 0xFF, 0xC4, 0x00, 0x1F, 0x01, 0x00, 0x03,
  0x01, 0x01, 0x01, 0x01, 0x01, 0x01, 0x01, 0x01, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x01,
  0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0A, 0x0B, 0xFF, 0xC4, 0x00, 0xB5, 0x11, 0x00,
  0x02, 0x01, 0x02, 0x04, 0x04, 0x03, 0x04, 0x07, 0x05, 0x04, 0x04, 0x00, 0x01, 0x02, 0x77, 0x00,
  0x01, 0x02, 0x03, 0x11, 0x04, 0x05, 0x21, 0x31, 0x06, 0x12, 0x41, 0x51, 0x07, 0x61, 0x71, 0x13,
  0x22, 0x32, 0x81, 0x08, 0x14, 0x42, 0x91, 0xA1, 0xB1, 0xC1, 0x09, 0x23, 0x33, 0x52, 0xF0, 0x15,
  0x62, 0x72, 0xD1, 0x0A, 0x16, 0x24, 0x34, 0xE1, 0x25, 0xF1, 0x17, 0x18, 0x19, 0x1A, 0x26, 0x27,
  0x28, 0x29, 0x2A, 0x35, 0x36, 0x37, 0x38, 0x39, 0x3A, 0x43, 0x44, 0x45, 0x46, 0x47, 0x48, 0x49,
  0x4A, 0x53, 0x54, 0x55, 0x56, 0x57, 0x58, 0x59, 0x5A, 0x63, 0x64, 0x65, 0x66, 0x67, 0x68, 0x69,
  0x6A, 0x73, 0x74, 0x75, 0x76, 0x77, 0x78, 0x79, 0x7A, 0x82, 0x83, 0x84, 0x85, 0x86, 0x87, 0x88,
  0x89, 0x8A, 0x92, 0x93, 0x94, 0x95, 0x96, 0x97, 0x98, 0x99, 0x9A, 0xA2, 0xA3, 0xA4, 0xA5, 0xA6,
  0xA7, 0xA8, 0xA9, 0xAA, 0xB2, 0xB3, 0xB4, 0xB5, 0xB6, 0xB7, 0xB8, 0xB9, 0xBA, 0xC2, 0xC3, 0xC4,
  0xC5, 0xC6, 0xC7, 0xC8, 0xC9, 0xCA, 0xD2, 0xD3, 0xD4, 0xD5, 0xD6, 0xD7, 0xD8, 0xD9, 0xDA, 0xE2,
  0xE3, 0xE4, 0xE5, 0xE6, 0xE7, 0xE8, 0xE9, 0xEA, 0xF2, 0xF3, 0xF4, 0xF5, 0xF6, 0xF7, 0xF8, 0xF9,
  0xFA, 0xFF, 0xDA, 0x00, 0x0C, 0x03, 0x01, 0x00, 0x02, 0x11, 0x03, 0x11, 0x00, 0x3F, 0x00, 0xCD,
  0xA2, 0x8A, 0x2B, 0xCD, 0x3D, 0x03, 0xFF, 0xD9,
};
static const size_t SIM_FAKE_JPEG_LEN = sizeof(SIM_FAKE_JPEG);

// ============================================================================
//  类型 / 枚举（与各 .h 一致）
// ============================================================================
enum class Screen : uint8_t { Boot, Idle, Capturing, Uploading, Analyzing,
                              ResultNormal, ResultWarn, ResultCrit, ErrorText };

struct AnalysisResult {
  int    healthScore = -1;
  bool   hasBlood    = false;
  bool   hasMucus    = false;
  String color, shape, status, errorMessage;
};

enum UploadResult { UP_OK, UP_NET_ERR, UP_BUS_ERR };
enum PollResult   { POLL_PENDING, POLL_COMPLETED, POLL_FAILED, POLL_NET_ERR, POLL_BUS_ERR };

struct CapturedPhoto { uint8_t* data = nullptr; size_t len = 0;
  void release() { if (data) { free(data); data = nullptr; } len = 0; } };

// ============================================================================
//  显示层（Adafruit_ILI9341，横屏 320x240）
// ============================================================================
static Adafruit_ILI9341 tft = Adafruit_ILI9341(TFT_CS, TFT_DC, TFT_RST);
static Screen g_lastScreen = Screen::Boot;

#define COL_BG_NORMAL  0x18C3
#define COL_BG_WARN    0xFD20
#define COL_BG_CRIT    0xF800

static void drawCentered(const String& s, int y, uint16_t fg, uint16_t bg, int size) {
  tft.setTextColor(fg, bg);
  tft.setTextSize(size);
  int16_t x1, y1; uint16_t w, h;
  tft.getTextBounds(s, 0, 0, &x1, &y1, &w, &h);
  tft.setCursor(160 - w / 2 - x1, y - h / 2 - y1);
  tft.print(s);
}
static void drawHeader(const String& title) {
  tft.fillRect(0, 0, 320, 28, COL_BG_NORMAL);
  drawCentered(title, 14, ILI9341_WHITE, COL_BG_NORMAL, 2);
}

void displayInit() {
  tft.begin();
  tft.setRotation(1);
  tft.fillScreen(ILI9341_BLACK);
}

void displayShowScreen(Screen s) {
  g_lastScreen = s;
  tft.fillScreen(ILI9341_BLACK);
  switch (s) {
    case Screen::Boot:       drawHeader("LITTER MONITOR");       drawCentered("BOOTING...",   120, ILI9341_WHITE, ILI9341_BLACK, 2); break;
    case Screen::Idle:       drawHeader("LITTER MONITOR - IDLE"); drawCentered("WAITING...",   110, ILI9341_WHITE, ILI9341_BLACK, 2);
                                                                 drawCentered("Weight: -- g", 150, ILI9341_WHITE, ILI9341_BLACK, 1); break;
    case Screen::Capturing:  drawHeader("CAPTURING");               drawCentered("TAKING PHOTO...",   120, ILI9341_WHITE, ILI9341_BLACK, 2); break;
    case Screen::Uploading:  drawHeader("UPLOADING");               drawCentered("UPLOADING...",   120, ILI9341_WHITE, ILI9341_BLACK, 2); break;
    case Screen::Analyzing:  drawHeader("ANALYZING");               drawCentered("AI ANALYZING...", 110, ILI9341_WHITE, ILI9341_BLACK, 2);
                                                                 drawCentered("PLEASE WAIT",      145, ILI9341_WHITE, ILI9341_BLACK, 1); break;
    default: break;
  }
}

void displayShowProgress(const String& title, const String& sub) {
  tft.fillScreen(ILI9341_BLACK);
  drawHeader(title);
  drawCentered(sub, 120, ILI9341_WHITE, ILI9341_BLACK, 2);
}

void displayShowError(const String& msg) {
  g_lastScreen = Screen::ErrorText;
  tft.fillScreen(ILI9341_RED);
  drawCentered("ERROR", 30, ILI9341_WHITE, ILI9341_RED, 2);
  tft.setTextColor(ILI9341_WHITE, ILI9341_RED);
  tft.setTextSize(1);
  tft.setCursor(10, 70);
  tft.print(msg);
}

void displayShowWeight(float grams) {
  if (g_lastScreen != Screen::Idle) return;
  tft.fillRect(0, 140, 320, 30, ILI9341_BLACK);
  char buf[32]; snprintf(buf, sizeof(buf), "Weight: %.1f g", grams);
  drawCentered(buf, 155, ILI9341_WHITE, ILI9341_BLACK, 1);
}

static void drawScorePage(uint16_t bg, const String& title, const String& scoreStr,
                          const String& line1, const String& line2) {
  tft.fillScreen(bg);
  drawCentered(title, 25,  ILI9341_WHITE, bg, 2);
  drawCentered(scoreStr, 95, ILI9341_WHITE, bg, 5);   // 大分数
  drawCentered(line1, 155, ILI9341_WHITE, bg, 1);
  drawCentered(line2, 175, ILI9341_WHITE, bg, 1);
}

void displayShowResult(const AnalysisResult& r) {
  bool crit = r.hasBlood || (r.healthScore >= 0 && r.healthScore < HEALTH_SCORE_CRIT);
  bool warn = (!crit) && ((r.healthScore >= 0 && r.healthScore < HEALTH_SCORE_WARN) || r.hasMucus);
  String scoreStr = (r.healthScore >= 0) ? String(r.healthScore) : "--";
  String line1, line2;
  if (crit) {
    g_lastScreen = Screen::ResultCrit;
    line1 = "ABNORMAL - SEE VET";
    line2 = r.hasBlood ? "Blood detected" : String("Low score ") + scoreStr;
    drawScorePage(COL_BG_CRIT, "HEALTH WARNING", scoreStr, line1, line2);
  } else if (warn) {
    g_lastScreen = Screen::ResultWarn;
    line1 = "WATCH YOUR CAT";
    line2 = r.hasMucus ? "Mucus detected" : String("Score ") + scoreStr;
    drawScorePage(COL_BG_WARN, "HEALTH NOTICE", scoreStr, line1, line2);
  } else {
    g_lastScreen = Screen::ResultNormal;
    line1 = "Score " + scoreStr;
    line2 = r.color.length() ? ("Color:" + r.color + " Shape:" + r.shape) : "Normal";
    drawScorePage(COL_BG_NORMAL, "ANALYSIS DONE", scoreStr, line1, line2);
  }
}

// ============================================================================
//  称重（仿真：注入「进入→停留→离开」重量曲线，周期 45s）
// ============================================================================
enum class ScaleState : uint8_t { Empty, Occupied, Cooling };
static ScaleState g_scState = ScaleState::Empty;
static float    g_peak = 0;
static uint32_t g_occupyStart = 0, g_cooldownUntil = 0;

void scaleInit() { Serial.println("[SCALE] simulation mode: weight curve injected"); }

float scaleReadGrams() {
  static uint32_t simBoot = 0; static bool simInit = false;
  if (!simInit) { simBoot = millis(); simInit = true; }
  uint32_t t = (millis() - simBoot) / 1000;
  uint32_t p = t % 45;
  float w;
  if      (p < 12) w = 0;
  else if (p < 17) w = (p - 12) * 130.0f;
  else if (p < 27) w = 650.0f;
  else if (p < 32) w = 650.0f - (p - 27) * 130.0f;
  else             w = 0;
  if (w > 0) w += (float)((millis() % 7) - 3);
  return w;
}

bool scaleCheckEvent(float grams) {
  uint32_t now = millis();
  if (g_scState == ScaleState::Cooling) {
    if ((int32_t)(now - g_cooldownUntil) >= 0) g_scState = ScaleState::Empty;
    return false;
  }
  if (isnan(grams)) return false;
  switch (g_scState) {
    case ScaleState::Empty:
      if (grams > SCALE_TRIGGER_GRAMS) { g_scState = ScaleState::Occupied; g_peak = grams; g_occupyStart = now; }
      break;
    case ScaleState::Occupied: {
      if (grams > g_peak) g_peak = grams;
      if (grams < SCALE_RELEASE_GRAMS) {
        uint32_t dwell = now - g_occupyStart;
        g_scState = ScaleState::Cooling;
        g_cooldownUntil = now + SCALE_DEBOUNCE_MS;
        bool confirmed = (dwell >= SCALE_MIN_OCCUPY_MS && g_peak > SCALE_TRIGGER_GRAMS);
        g_peak = 0;
        if (confirmed) return true;
      }
      break;
    }
    default: break;
  }
  return false;
}

// ============================================================================
//  摄像头（仿真：返回假 JPEG 副本）
// ============================================================================
void cameraInit() { Serial.println("[CAM] simulation mode: fake JPEG enabled"); }
bool cameraCapture(CapturedPhoto& out) {
  out.release();
  uint8_t* buf = (uint8_t*)malloc(SIM_FAKE_JPEG_LEN);
  if (!buf) { Serial.println("[CAM] sim oom"); return false; }
  memcpy(buf, SIM_FAKE_JPEG, SIM_FAKE_JPEG_LEN);
  out.data = buf; out.len = SIM_FAKE_JPEG_LEN;
  Serial.printf("[CAM] sim captured %u bytes\n", (unsigned)out.len);
  return true;
}

// ============================================================================
//  网络：WiFi / NTP / 上传 / 轮询（与真机 net.cpp 完全一致）
// ============================================================================
static bool g_timeSynced = false;
static uint32_t g_lastNtpRetry = 0;

bool wifiConnected() { return WiFi.status() == WL_CONNECTED; }
bool wifiConnect() {
  WiFi.mode(WIFI_STA); WiFi.setSleep(false);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("[WIFI] connecting");
  uint32_t t = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t < (uint32_t)WIFI_TIMEOUT_MS) { delay(300); Serial.print("."); }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) { Serial.printf("[WIFI] connected, IP=%s\n", WiFi.localIP().toString().c_str()); return true; }
  Serial.println("[WIFI] connect timeout/failed");
  return false;
}
void wifiEnsure() {
  if (WiFi.status() != WL_CONNECTED) {
    static uint32_t lastReconnect = 0;
    if (millis() - lastReconnect > 5000) { lastReconnect = millis(); Serial.println("[WIFI] reconnecting..."); WiFi.reconnect(); }
  }
}
void ntpSync() {
  configTime(0, 0, NTP_SERVER1, NTP_SERVER2);
  uint32_t t = millis();
  while (millis() - t < (uint32_t)NTP_SYNC_TIMEOUT_MS) {
    time_t now = time(nullptr);
    if (now > 1700000000) { g_timeSynced = true; Serial.printf("[NTP] synced, epoch=%ld\n", (long)now); return; }
    delay(500);
  }
  g_timeSynced = false;
  Serial.println("[NTP] sync timeout, will retry in background");
}
void ntpRetry() {
  if (g_timeSynced) return;
  if (millis() - g_lastNtpRetry < 30000) return;
  g_lastNtpRetry = millis();
  if (!wifiConnected()) return;
  time_t now = time(nullptr);
  if (now > 1700000000) { g_timeSynced = true; Serial.printf("[NTP] late-synced, epoch=%ld\n", (long)now); }
}
bool timeSynced() { return g_timeSynced; }
int64_t nowMillis() {
  if (!g_timeSynced) return 0;
  struct timeval tv; gettimeofday(&tv, nullptr);
  return (int64_t)tv.tv_sec * 1000 + tv.tv_usec / 1000;
}

static void parseBackend(String& host, uint16_t& port) {
  String s = BACKEND_BASE; s.replace("http://", "");
  int c = s.indexOf(':');
  if (c >= 0) { host = s.substring(0, c); port = (uint16_t)s.substring(c + 1).toInt(); }
  else { host = s; port = 80; }
}

UploadResult uploadPhoto(const uint8_t* jpg, size_t len, int64_t tsMs, float weight,
                         String& outAid, int& outCode, String& outMsg) {
  outCode = -1; outMsg = ""; outAid = "";
  String host; uint16_t port; parseBackend(host, port);
  WiFiClient client; client.setTimeout(HTTP_TIMEOUT_MS);
  if (!client.connect(host.c_str(), port)) { Serial.println("[UP] connect failed (backend unreachable)"); return UP_NET_ERR; }

  const char* BOUND = "----Esp32CamBnd7f3a9c";
  char tsBuf[24]; snprintf(tsBuf, sizeof(tsBuf), "%lld", (long long)tsMs);
  char wBuf[32];  snprintf(wBuf, sizeof(wBuf), "%.1f", weight);
  String headFile = String("--") + BOUND + "\r\nContent-Disposition: form-data; name=\"file\"; filename=\"capture.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n";
  String partDev = String("--") + BOUND + "\r\nContent-Disposition: form-data; name=\"device_id\"\r\n\r\n" + DEVICE_ID + "\r\n";
  String partTs  = String("--") + BOUND + "\r\nContent-Disposition: form-data; name=\"timestamp\"\r\n\r\n" + tsBuf + "\r\n";
  bool hasWeight = isfinite(weight);
  String partW = hasWeight ? (String("--") + BOUND + "\r\nContent-Disposition: form-data; name=\"weight_g\"\r\n\r\n" + wBuf + "\r\n") : String("");
  String tail = String("--") + BOUND + "--\r\n";
  size_t bodyLen = headFile.length() + len + 2 + partDev.length() + partTs.length() + (hasWeight ? partW.length() : 0) + tail.length();

  String req = String("POST ") + BACKEND_PATH_UPLOAD + " HTTP/1.1\r\n";
  req += "Host: " + host + ":" + port + "\r\n";
  req += "Content-Type: multipart/form-data; boundary=" + String(BOUND) + "\r\n";
  req += "Content-Length: " + String((unsigned long)bodyLen) + "\r\n";
  req += "Connection: close\r\n\r\n";
  client.print(req);
  client.print(headFile); client.write(jpg, len); client.print("\r\n");
  client.print(partDev); client.print(partTs); if (hasWeight) client.print(partW); client.print(tail);

  String statusLine = client.readStringUntil('\n');
  bool headersDone = false;
  while (client.connected() || client.available()) { String line = client.readStringUntil('\n'); line.trim(); if (line.length() == 0) { headersDone = true; break; } }
  String body; if (headersDone) body = client.readString();
  client.stop();

  int httpCode = 0;
  if (statusLine.startsWith("HTTP/")) { int sp1 = statusLine.indexOf(' '); int sp2 = statusLine.indexOf(' ', sp1 + 1); httpCode = statusLine.substring(sp1 + 1, sp2).toInt(); }
  if (httpCode == 0) { Serial.println("[UP] no http response (network error)"); return UP_NET_ERR; }

  JsonDocument doc;
  if (deserializeJson(doc, body)) { Serial.printf("[UP] json parse failed (http %d)\n", httpCode); return UP_BUS_ERR; }
  int code = doc["code"] | -1;
  String msg = doc["message"].as<String>();
  if (code == 0) { outAid = doc["data"]["analysis_id"].as<String>(); outCode = 0; outMsg = "ok"; Serial.printf("[UP] ok analysis_id=%s\n", outAid.c_str()); return UP_OK; }
  outCode = code; outMsg = msg;
  Serial.printf("[UP] bus error code=%d msg=%s\n", code, msg.c_str());
  return UP_BUS_ERR;
}

PollResult pollAnalysis(const String& analysisId, AnalysisResult& out) {
  if (!wifiConnected()) return POLL_NET_ERR;
  HTTPClient http;
  String url = String(BACKEND_BASE) + BACKEND_PATH_ANALYSIS + "/" + analysisId;
  http.begin(url); http.setTimeout(HTTP_TIMEOUT_MS);
  int httpCode = http.GET();
  if (httpCode <= 0) { http.end(); Serial.println("[POLL] network error"); return POLL_NET_ERR; }
  String body = http.getString(); http.end();
  JsonDocument doc;
  if (deserializeJson(doc, body)) { Serial.println("[POLL] json parse failed"); return POLL_NET_ERR; }
  int code = doc["code"] | -1;
  if (code != 0) { out.errorMessage = doc["message"].as<String>(); Serial.printf("[POLL] bus error code=%d\n", code); return POLL_BUS_ERR; }
  auto d = doc["data"];
  out.status = d["status"].as<String>();
  if (out.status == "completed") {
    out.healthScore = d["health_score"].isNull() ? -1 : d["health_score"].as<int>();
    out.hasBlood    = d["has_blood"].isNull()    ? false : d["has_blood"].as<bool>();
    out.hasMucus    = d["has_mucus"].isNull()    ? false : d["has_mucus"].as<bool>();
    out.color       = d["color"].isNull()        ? "" : d["color"].as<String>();
    out.shape       = d["shape"].isNull()        ? "" : d["shape"].as<String>();
    out.errorMessage = "";
    Serial.printf("[POLL] completed score=%d blood=%d\n", out.healthScore, out.hasBlood ? 1 : 0);
    return POLL_COMPLETED;
  }
  if (out.status == "failed") { out.errorMessage = d["error_message"].isNull() ? "分析失败" : d["error_message"].as<String>(); Serial.printf("[POLL] failed: %s\n", out.errorMessage.c_str()); return POLL_FAILED; }
  Serial.printf("[POLL] status=%s\n", out.status.c_str());
  return POLL_PENDING;
}

// ============================================================================
//  断网缓存（LittleFS）—— 与真机 cache.cpp 一致
// ============================================================================
struct CacheHeader { int64_t ts; float weight; uint32_t len; };
static bool g_fsOk = false;
void cacheInit() { g_fsOk = LittleFS.begin(true); Serial.printf("[CACHE] LittleFS %s\n", g_fsOk ? "ok" : "FAIL"); }
static uint32_t nextSeq() {
  File f = LittleFS.open("/seq", "r"); uint32_t seq = 1;
  if (f) { seq = f.parseInt(); f.close(); if (seq == 0) seq = 1; }
  File w = LittleFS.open("/seq", "w"); if (w) { w.print(seq + 1); w.close(); }
  return seq;
}
int cacheCount() {
  if (!g_fsOk) return 0; int n = 0;
  File root = LittleFS.open("/"); if (!root) return 0; File f;
  while ((f = root.openNextFile())) { String nm = f.name(); f.close(); if (nm.startsWith("/c") && nm.endsWith(".bin")) n++; }
  root.close(); return n;
}
bool cachePeekOldest(String& outPath, int64_t& outTs, float& outWeight, size_t& outLen) {
  if (!g_fsOk) return false;
  String oldest; uint32_t oldestSeq = 0xFFFFFFFF;
  File root = LittleFS.open("/"); if (!root) return false; File f;
  while ((f = root.openNextFile())) { String nm = f.name(); f.close();
    if (nm.startsWith("/c") && nm.endsWith(".bin")) { uint32_t seq = nm.substring(2, nm.length() - 4).toInt(); if (seq < oldestSeq) { oldestSeq = seq; oldest = nm; } } }
  root.close();
  if (!oldest.length()) return false;
  outPath = oldest;
  File rf = LittleFS.open(oldest, "r"); if (!rf) return false;
  CacheHeader h; if (rf.read((uint8_t*)&h, sizeof(h)) != sizeof(h)) { rf.close(); return false; } rf.close();
  outTs = h.ts; outWeight = h.weight; outLen = h.len; return true;
}
bool cacheLoad(const String& path, uint8_t*& outBuf, size_t& outLen) {
  outBuf = nullptr; outLen = 0; if (!g_fsOk) return false;
  File rf = LittleFS.open(path, "r"); if (!rf) return false;
  CacheHeader h; if (rf.read((uint8_t*)&h, sizeof(h)) != sizeof(h)) { rf.close(); return false; }
  if (h.len == 0 || h.len > 2 * 1024 * 1024) { rf.close(); return false; }
  uint8_t* buf = (uint8_t*)malloc(h.len); if (!buf) { rf.close(); return false; }
  size_t got = rf.read(buf, h.len); rf.close();
  if (got != h.len) { free(buf); return false; }
  outBuf = buf; outLen = h.len; return true;
}
void cacheRemove(const String& path) { if (g_fsOk) LittleFS.remove(path); }
bool cacheSave(const uint8_t* jpg, size_t len, int64_t tsMs, float weight) {
  if (!g_fsOk) return false;
  while (cacheCount() >= CACHE_MAX_FILES) { String p; int64_t t; float w; size_t l; if (!cachePeekOldest(p, t, w, l)) break; cacheRemove(p); Serial.printf("[CACHE] full, dropped %s\n", p.c_str()); }
  uint32_t seq = nextSeq(); char path[32]; snprintf(path, sizeof(path), "/c%u.bin", seq);
  File wf = LittleFS.open(path, "w"); if (!wf) { Serial.println("[CACHE] open write failed"); return false; }
  CacheHeader h; h.ts = tsMs; h.weight = weight; h.len = len;
  bool ok = wf.write((const uint8_t*)&h, sizeof(h)) == sizeof(h) && wf.write(jpg, len) == len;
  wf.close();
  Serial.printf("[CACHE] saved %s (%u bytes), pending=%d\n", path, (unsigned)len, cacheCount());
  return ok;
}

// ============================================================================
//  主状态机（与真机 main.cpp 一致）
// ============================================================================
enum class State : uint8_t { Boot, Idle, Capture, Upload, Poll, Hold, ErrHold };
static State    g_state = State::Boot;
static String   g_curAnalysisId;
static uint32_t g_pollStart = 0, g_nextPoll = 0, g_holdUntil = 0, g_nextSample = 0, g_nextRetry = 0;
static float    g_lastWeight = NAN;
static AnalysisResult g_result;

static void handlePhoto(CapturedPhoto& photo, float weight, int64_t ts) {
  if (!timeSynced() || ts == 0) { cacheSave(photo.data, photo.len, 0, weight); displayShowProgress("TIME NOT SYNCED", "Cached, will retry"); return; }
  displayShowScreen(Screen::Uploading);
  String aid; int code; String msg;
  UploadResult r = uploadPhoto(photo.data, photo.len, ts, weight, aid, code, msg);
  if (r == UP_OK) {
    g_curAnalysisId = aid; g_pollStart = millis(); g_nextPoll = millis(); g_state = State::Poll;
    displayShowScreen(Screen::Analyzing); LOG("[MAIN] upload ok, polling %s\n", aid.c_str());
  } else if (r == UP_NET_ERR) {
    cacheSave(photo.data, photo.len, ts, weight); displayShowProgress("NETWORK ERROR", "Photo cached, will retry");
    g_holdUntil = millis() + 4000; g_state = State::Hold;
  } else {
    displayShowError("Upload rejected: " + msg); g_holdUntil = millis() + 5000; g_state = State::ErrHold;
  }
}

static void retryCache() {
  if (!wifiConnected() || !timeSynced()) return;
  if (millis() < g_nextRetry) return;
  g_nextRetry = millis() + RETRY_INTERVAL_MS;
  if (cacheCount() == 0) return;
  LOG("[MAIN] retrying cached uploads (%d pending)\n", cacheCount());
  String path; int64_t ts; float weight; size_t len;
  if (!cachePeekOldest(path, ts, weight, len)) return;
  uint8_t* buf = nullptr; size_t blen = 0;
  if (!cacheLoad(path, buf, blen)) { cacheRemove(path); return; }
  int64_t useTs = (ts != 0) ? ts : nowMillis();
  String aid; int code; String msg;
  UploadResult r = uploadPhoto(buf, blen, useTs, weight, aid, code, msg);
  free(buf);
  if (r == UP_OK) { cacheRemove(path); LOG("[MAIN] cached upload ok %s\n", path.c_str()); if (g_state == State::Idle) displayShowProgress("RETRY OK", "History uploaded"); }
  else if (r == UP_BUS_ERR) { cacheRemove(path); LOG("[MAIN] cached upload rejected, dropped %s\n", path.c_str()); }
}

void setup() {
  Serial.begin(SERIAL_BAUD); delay(200);
  Serial.println("\n==== Litter Monitor (Wokwi sim) boot ====");
  displayInit(); displayShowScreen(Screen::Boot);
  displayShowProgress("INITIALIZING", "Starting cache..."); cacheInit();
  displayShowProgress("INITIALIZING", "Calibrating scale..."); scaleInit();
  displayShowProgress("INITIALIZING", "Connecting WiFi..."); wifiConnect();
  displayShowProgress("INITIALIZING", "Init camera..."); cameraInit();
  displayShowProgress("INITIALIZING", "Syncing NTP..."); ntpSync();
  g_nextSample = millis(); g_nextRetry = millis() + 5000;
  g_state = State::Idle; displayShowScreen(Screen::Idle);
  Serial.println("[MAIN] ready, entering idle");
}

void loop() {
  wifiEnsure(); ntpRetry();
  switch (g_state) {
    case State::Idle: {
      retryCache();
      if (millis() >= g_nextSample) {
        g_nextSample = millis() + SCALE_SAMPLE_INTERVAL_MS;
        float w = scaleReadGrams();
        if (!isnan(w)) { g_lastWeight = w; displayShowWeight(w); }
        if (scaleCheckEvent(w)) {
          Serial.printf("[MAIN] defecation event! weight=%.1fg\n", g_lastWeight);
          g_state = State::Capture; displayShowScreen(Screen::Capturing);
        }
      }
      break;
    }
    case State::Capture: {
      CapturedPhoto photo; float w = g_lastWeight;
      if (cameraCapture(photo) && photo.len > 0) {
        int64_t ts = nowMillis();
        LOG("[MAIN] captured %u bytes, ts=%lld\n", (unsigned)photo.len, (long long)ts);
        handlePhoto(photo, w, ts); photo.release();
      } else { displayShowError("拍照失败"); g_holdUntil = millis() + 4000; g_state = State::ErrHold; }
      break;
    }
    case State::Poll: {
      if (millis() - g_pollStart > POLL_TIMEOUT_MS) { displayShowError("分析超时"); g_holdUntil = millis() + 5000; g_state = State::ErrHold; break; }
      if (millis() >= g_nextPoll) {
        g_nextPoll = millis() + POLL_INTERVAL_MS;
        PollResult pr = pollAnalysis(g_curAnalysisId, g_result);
        if (pr == POLL_COMPLETED) { displayShowResult(g_result); g_holdUntil = millis() + 15000; g_state = State::Hold; }
        else if (pr == POLL_FAILED) { displayShowError("分析失败: " + g_result.errorMessage); g_holdUntil = millis() + 8000; g_state = State::ErrHold; }
        else if (pr == POLL_BUS_ERR) { displayShowError("查询失败: " + g_result.errorMessage); g_holdUntil = millis() + 5000; g_state = State::ErrHold; }
      }
      break;
    }
    case State::Hold:
    case State::ErrHold: {
      retryCache();
      if (millis() >= g_holdUntil) { g_state = State::Idle; displayShowScreen(Screen::Idle); }
      break;
    }
    default: break;
  }
}
