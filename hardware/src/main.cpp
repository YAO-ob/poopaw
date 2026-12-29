// 宠物猫粪便健康监测系统 —— ESP32-CAM 主程序
// 状态机：BOOT → IDLE →(称重事件)→ CAPTURE → UPLOAD → POLL → RESULT → IDLE
// 契约见 backend/API.md：timestamp 为 Unix 毫秒，响应 {code,message,data}

#include <Arduino.h>
#include <math.h>
#include "config.h"
#include "display.h"
#include "scale.h"
#include "camera.h"
#include "net.h"
#include "cache.h"
#include "wifi_prov.h"

#if DBG_LOG
#define LOG(...) Serial.printf(__VA_ARGS__)
#else
#define LOG(...)
#endif

enum class State : uint8_t { Boot, Idle, Capture, Upload, Poll, Hold, ErrHold };

static State    g_state = State::Boot;
static String   g_curAnalysisId;
static uint32_t g_pollStart   = 0;
static uint32_t g_nextPoll    = 0;
static uint32_t g_holdUntil   = 0;
static uint32_t g_nextSample  = 0;
static uint32_t g_nextRetry   = 0;
static float    g_lastWeight  = NAN;
static AnalysisResult g_result;

// 处理一张已拍好的照片：上传成功→开始轮询；网络失败→缓存；业务错误→报错不缓存
static void handlePhoto(CapturedPhoto& photo, float weight, int64_t ts) {
  if (!timeSynced() || ts == 0) {
    // 时间未同步：先缓存，待 NTP 同步后由重试任务补传（补传时用当前时间）
    cacheSave(photo.data, photo.len, 0, weight);
    displayShowProgress("TIME NOT SYNCED", "Cached, will retry");
    return;
  }

  displayShowScreen(Screen::Uploading);
  String aid; int code; String msg;
  UploadResult r = uploadPhoto(photo.data, photo.len, ts, weight, aid, code, msg);
  if (r == UP_OK) {
    g_curAnalysisId = aid;
    g_pollStart = millis();
    g_nextPoll = millis();
    g_state = State::Poll;
    displayShowScreen(Screen::Analyzing);
    LOG("[MAIN] upload ok, polling %s\n", aid.c_str());
  } else if (r == UP_NET_ERR) {
    cacheSave(photo.data, photo.len, ts, weight);
    displayShowProgress("NETWORK ERROR", "Photo cached, will retry");
    g_holdUntil = millis() + 4000;
    g_state = State::Hold;
  } else {
    // 业务错误（code!=0）：不缓存，参数错误重试也无效
    displayShowError("Upload rejected: " + msg);
    g_holdUntil = millis() + 5000;
    g_state = State::ErrHold;
  }
}

// 后台：补传缓存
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

  int64_t useTs = (ts != 0) ? ts : nowMillis();  // 捕获时未同步则用当前时间
  String aid; int code; String msg;
  UploadResult r = uploadPhoto(buf, blen, useTs, weight, aid, code, msg);
  free(buf);

  if (r == UP_OK) {
    cacheRemove(path);
    LOG("[MAIN] cached upload ok %s\n", path.c_str());
    // 补传成功不抢当前界面，仅记日志；若处于 Idle 可刷新提示
    if (g_state == State::Idle) displayShowProgress("RETRY OK", "History uploaded");
  } else if (r == UP_BUS_ERR) {
    cacheRemove(path);  // 业务错误，丢弃避免死循环
    LOG("[MAIN] cached upload rejected, dropped %s\n", path.c_str());
  }
  // NET_ERR：保留，下次再试
}

void setup() {
  Serial.begin(SERIAL_BAUD);
  delay(200);
  Serial.println("\n==== Litter Monitor ESP32-CAM boot ====");

  displayInit();
  displayShowScreen(Screen::Boot);

  displayShowProgress("INITIALIZING", "Starting cache...");
  cacheInit();

  displayShowProgress("INITIALIZING", "Calibrating scale...");
  scaleInit();

  displayShowProgress("INITIALIZING", "Connecting WiFi...");
  if (!wifiConnect()) {
    // 没有可用凭据或连接超时：进入网页配网（保存后自动重启，不返回）
    wifiProvisionRun();
  }

  displayShowProgress("INITIALIZING", "Init camera...");
  cameraInit();

  displayShowProgress("INITIALIZING", "Syncing NTP...");
  ntpSync();

  // WiFi 正常模式：启动局域网配置服务（监测网页的“设备 WiFi”面板经后端调用它）
  wifiWebStartSta();

  g_nextSample = millis();
  g_nextRetry  = millis() + 5000;
  g_state = State::Idle;
  displayShowScreen(Screen::Idle);
  Serial.println("[MAIN] ready, entering idle");
}

void loop() {
  wifiEnsure();
  ntpRetry();
  wifiWebLoop();

  switch (g_state) {
    case State::Idle: {
      retryCache();
      if (millis() >= g_nextSample) {
        g_nextSample = millis() + SCALE_SAMPLE_INTERVAL_MS;
        float w = scaleReadGrams();
        if (!isnan(w)) { g_lastWeight = w; displayShowWeight(w); }
        if (scaleCheckEvent(w)) {
          Serial.printf("[MAIN] defecation event! peak=%.1fg (now=%.1fg)\n", scaleGetEventPeak(), g_lastWeight);
          g_state = State::Capture;
          displayShowScreen(Screen::Capturing);
        }
      }
      break;
    }

    case State::Capture: {
      CapturedPhoto photo;
      float w = scaleGetEventPeak();   // 用事件峰值，避免被回落低值覆盖
      if (cameraCapture(photo) && photo.len > 0) {
        int64_t ts = nowMillis();
        LOG("[MAIN] captured %u bytes, ts=%lld\n", (unsigned)photo.len, (long long)ts);
        handlePhoto(photo, w, ts);
        photo.release();
      } else {
        displayShowError("Photo failed");
        g_holdUntil = millis() + 4000;
        g_state = State::ErrHold;
      }
      break;
    }

    case State::Poll: {
      if (millis() - g_pollStart > POLL_TIMEOUT_MS) {
        displayShowError("Analysis timeout");
        g_holdUntil = millis() + 5000;
        g_state = State::ErrHold;
        break;
      }
      if (millis() >= g_nextPoll) {
        g_nextPoll = millis() + POLL_INTERVAL_MS;
        PollResult pr = pollAnalysis(g_curAnalysisId, g_result);
        if (pr == POLL_COMPLETED) {
          displayShowResult(g_result);
          g_holdUntil = millis() + 15000;
          g_state = State::Hold;
        } else if (pr == POLL_FAILED) {
          displayShowError("Analysis failed: " + g_result.errorMessage);
          g_holdUntil = millis() + 8000;
          g_state = State::ErrHold;
        } else if (pr == POLL_BUS_ERR) {
          displayShowError("Query failed: " + g_result.errorMessage);
          g_holdUntil = millis() + 5000;
          g_state = State::ErrHold;
        }
        // PENDING / NET_ERR：继续等
      }
      break;
    }

    case State::Hold:
    case State::ErrHold: {
      retryCache();
      if (millis() >= g_holdUntil) {
        g_state = State::Idle;
        displayShowScreen(Screen::Idle);
      }
      break;
    }

    default:
      break;
  }
}
