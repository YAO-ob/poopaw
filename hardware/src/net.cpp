#include "net.h"
#include "config.h"
#include "wifi_prov.h"
#include <WiFi.h>
#include <ESPmDNS.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <time.h>
#include <sys/time.h>
#include <math.h>

static bool     g_timeSynced = false;
static uint32_t g_lastNtpRetry = 0;

bool wifiConnected() { return WiFi.status() == WL_CONNECTED; }

bool wifiConnect() {
  // 凭据优先级：Preferences(NVS) 中网页配网保存的配置 > config.h 的编译宏（工厂默认值）。
  String ssid, pass;
  if (wifiConfigLoad(ssid, pass)) {
    Serial.printf("[WIFI] using saved config: %s\n", ssid.c_str());
  } else {
    ssid = WIFI_SSID;
    pass = WIFI_PASSWORD;
    // config_local.h 不存在时的占位符/空值连不上，直接判失败，省去白等超时
    if (ssid.length() == 0 || ssid == "YOUR_WIFI_SSID") {
      Serial.println("[WIFI] no saved or factory credentials");
      return false;
    }
    Serial.printf("[WIFI] no saved config, trying factory default: %s\n", ssid.c_str());
  }

  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.begin(ssid.c_str(), pass.c_str());
  Serial.print("[WIFI] connecting");
  uint32_t t = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t < (uint32_t)WIFI_TIMEOUT_MS) {
    delay(300);
    Serial.print(".");
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("[WIFI] connected, IP=%s\n", WiFi.localIP().toString().c_str());
    MDNS.begin("litter-monitor");  // 初始化 mDNS 客户端，用于解析 poopaw.local
    return true;
  }
  Serial.println("[WIFI] connect timeout/failed");
  return false;
}

void wifiEnsure() {
  if (WiFi.status() != WL_CONNECTED) {
    static uint32_t lastReconnect = 0;
    if (millis() - lastReconnect > 5000) {
      lastReconnect = millis();
      Serial.println("[WIFI] reconnecting...");
      WiFi.reconnect();
    }
  }
}

void ntpSync() {
  configTime(0, 0, NTP_SERVER1, NTP_SERVER2);  // epoch 为 UTC，不需要时区偏移
  uint32_t t = millis();
  while (millis() - t < (uint32_t)NTP_SYNC_TIMEOUT_MS) {
    time_t now = time(nullptr);
    if (now > 1700000000) {  // 2023-11-14 之后即视为同步成功
      g_timeSynced = true;
      Serial.printf("[NTP] synced, epoch=%ld\n", (long)now);
      return;
    }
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
  // 重新发起同步（configTime 已设置，仅检查）
  time_t now = time(nullptr);
  if (now > 1700000000) {
    g_timeSynced = true;
    Serial.printf("[NTP] late-synced, epoch=%ld\n", (long)now);
  }
}

bool timeSynced() { return g_timeSynced; }

int64_t nowMillis() {
  if (!g_timeSynced) return 0;
  struct timeval tv;
  gettimeofday(&tv, nullptr);
  return (int64_t)tv.tv_sec * 1000 + tv.tv_usec / 1000;
}

// ---------------- 后端地址解析（支持 mDNS .local 域名） ----------------
// 返回 true 表示 host 已就绪（是 IP 字符串或已从 .local 解析成 IP）；false 表示解析失败。
static bool resolveBackend(String& host, uint16_t& port) {
  String s = BACKEND_BASE;
  s.replace("http://", "");
  int c = s.indexOf(':');
  if (c >= 0) {
    host = s.substring(0, c);
    port = (uint16_t)s.substring(c + 1).toInt();
  } else {
    host = s;
    port = 80;
  }
  // .local 域名走 mDNS 解析成 IP（LwIP 普通 DNS 不支持 .local）
  if (host.endsWith(".local")) {
    String name = host;
    name.replace(".local", "");
    // Arduino-ESP32 core 4.0.0：queryHost 直接返回 IPAddress，解析失败时为 0.0.0.0
    // （旧版 core 返回解析数量 int + MDNS.IP(i)，4.0.0 已移除 IP()，故按此版本 API 适配）
    IPAddress ip = MDNS.queryHost(name, 2000);  // 2s 超时
    if ((uint32_t)ip != 0) {
      host = ip.toString();
      Serial.printf("[MDNS] resolved %s.local -> %s\n", name.c_str(), host.c_str());
      return true;
    }
    Serial.printf("[MDNS] resolve %s.local failed\n", name.c_str());
    return false;
  }
  return true;
}

// ---------------- POST /api/upload（multipart/form-data，手写避免 HTTPClient 二进制坑） ----------------
UploadResult uploadPhoto(const uint8_t* jpg, size_t len, int64_t tsMs, float weight,
                         String& outAnalysisId, int& outCode, String& outMsg) {
  outCode = -1;
  outMsg = "";
  outAnalysisId = "";

  String host;
  uint16_t port;
  if (!resolveBackend(host, port)) {
    Serial.println("[UP] backend resolve failed");
    return UP_NET_ERR;
  }

  WiFiClient client;
  client.setTimeout(HTTP_TIMEOUT_MS);
  if (!client.connect(host.c_str(), port)) {
    Serial.println("[UP] connect failed (backend unreachable)");
    return UP_NET_ERR;
  }

  const char* BOUND = "----Esp32CamBnd7f3a9c";
  char tsBuf[24];
  snprintf(tsBuf, sizeof(tsBuf), "%lld", (long long)tsMs);  // 契约：int64 毫秒
  char wBuf[32];
  snprintf(wBuf, sizeof(wBuf), "%.1f", weight);

  // 各段（file 段头后紧跟 jpg 字节，再 \r\n）
  String headFile = String("--") + BOUND +
                    "\r\nContent-Disposition: form-data; name=\"file\"; filename=\"capture.jpg\"\r\n"
                    "Content-Type: image/jpeg\r\n\r\n";
  // 注意：jpg 之后由 client.print("\r\n") 单独补一个 CRLF，所以 partDev 不再前导 \r\n，
  // 否则会给 JPEG 尾部多塞 2 字节。各段间严格保持「值 + \r\n + --BOUND」。
  String partDev = String("--") + BOUND + "\r\nContent-Disposition: form-data; name=\"device_id\"\r\n\r\n" + DEVICE_ID + "\r\n";
  String partTs  = String("--") + BOUND + "\r\nContent-Disposition: form-data; name=\"timestamp\"\r\n\r\n" + tsBuf + "\r\n";
  // weight_g 是可选字段：称重不可用（NaN）时不传，避免给后端一个误导性的 0.0
  bool hasWeight = isfinite(weight);
  String partW   = hasWeight
      ? (String("--") + BOUND + "\r\nContent-Disposition: form-data; name=\"weight_g\"\r\n\r\n" + wBuf + "\r\n")
      : String("");
  String tail    = String("--") + BOUND + "--\r\n";

  size_t bodyLen = headFile.length() + len + 2  // +2 = jpg 后的 \r\n
                 + partDev.length() + partTs.length()
                 + (hasWeight ? partW.length() : 0) + tail.length();

  String req = String("POST ") + BACKEND_PATH_UPLOAD + " HTTP/1.1\r\n";
  req += "Host: " + host + ":" + port + "\r\n";
  req += "Content-Type: multipart/form-data; boundary=" + String(BOUND) + "\r\n";
  req += "Content-Length: " + String((unsigned long)bodyLen) + "\r\n";
  req += "Connection: close\r\n\r\n";
  client.print(req);

  client.print(headFile);
  client.write(jpg, len);
  client.print("\r\n");
  client.print(partDev);
  client.print(partTs);
  if (hasWeight) client.print(partW);
  client.print(tail);

  // 读状态行
  String statusLine = client.readStringUntil('\n');
  // 跳过响应头到空行
  bool headersDone = false;
  while (client.connected() || client.available()) {
    String line = client.readStringUntil('\n');
    line.trim();
    if (line.length() == 0) { headersDone = true; break; }
  }
  String body;
  if (headersDone) body = client.readString();
  client.stop();

  int httpCode = 0;
  if (statusLine.startsWith("HTTP/")) {
    int sp1 = statusLine.indexOf(' ');
    int sp2 = statusLine.indexOf(' ', sp1 + 1);
    httpCode = statusLine.substring(sp1 + 1, sp2).toInt();
  }
  if (httpCode == 0) {
    Serial.println("[UP] no http response (network error)");
    return UP_NET_ERR;
  }

  JsonDocument doc;
  DeserializationError de = deserializeJson(doc, body);
  if (de) {
    Serial.printf("[UP] json parse failed (http %d)\n", httpCode);
    return UP_BUS_ERR;
  }
  int code = doc["code"] | -1;
  String msg = doc["message"].as<String>();
  if (code == 0) {
    outAnalysisId = doc["data"]["analysis_id"].as<String>();
    outCode = 0;
    outMsg = "ok";
    Serial.printf("[UP] ok analysis_id=%s\n", outAnalysisId.c_str());
    return UP_OK;
  }
  outCode = code;
  outMsg = msg;
  Serial.printf("[UP] bus error code=%d msg=%s\n", code, msg.c_str());
  return UP_BUS_ERR;  // 后端明确拒绝，不缓存（避免重复/参数错误重试无效）
}

// ---------------- GET /api/analysis/{id} ----------------
PollResult pollAnalysis(const String& analysisId, AnalysisResult& out) {
  if (!wifiConnected()) return POLL_NET_ERR;
  String host;
  uint16_t port;
  if (!resolveBackend(host, port)) {
    Serial.println("[POLL] backend resolve failed");
    return POLL_NET_ERR;
  }
  HTTPClient http;
  String url = "http://" + host + ":" + String(port) + BACKEND_PATH_ANALYSIS + "/" + analysisId;
  http.begin(url);
  http.setTimeout(HTTP_TIMEOUT_MS);
  int httpCode = http.GET();
  if (httpCode <= 0) {
    http.end();
    Serial.println("[POLL] network error");
    return POLL_NET_ERR;
  }
  String body = http.getString();
  http.end();

  JsonDocument doc;
  if (deserializeJson(doc, body)) {
    Serial.println("[POLL] json parse failed");
    return POLL_NET_ERR;
  }
  int code = doc["code"] | -1;
  if (code != 0) {
    out.errorMessage = doc["message"].as<String>();
    Serial.printf("[POLL] bus error code=%d\n", code);
    return POLL_BUS_ERR;
  }
  auto d = doc["data"];   // JsonVariant；isNull()/as<T>() 在 v7 均可用
  out.status = d["status"].as<String>();
  if (out.status == "completed") {
    out.healthScore  = d["health_score"].isNull() ? -1   : d["health_score"].as<int>();
    out.hasBlood     = d["has_blood"].isNull()    ? false : d["has_blood"].as<bool>();
    out.hasMucus     = d["has_mucus"].isNull()    ? false : d["has_mucus"].as<bool>();
    out.color        = d["color"].isNull()        ? ""    : d["color"].as<String>();
    out.shape        = d["shape"].isNull()        ? ""    : d["shape"].as<String>();
    out.errorMessage = "";
    Serial.printf("[POLL] completed score=%d blood=%d\n", out.healthScore, out.hasBlood ? 1 : 0);
    return POLL_COMPLETED;
  }
  if (out.status == "failed") {
    out.errorMessage = d["error_message"].isNull() ? "Analysis failed" : d["error_message"].as<String>();
    Serial.printf("[POLL] failed: %s\n", out.errorMessage.c_str());
    return POLL_FAILED;
  }
  // pending / processing
  Serial.printf("[POLL] status=%s\n", out.status.c_str());
  return POLL_PENDING;
}
