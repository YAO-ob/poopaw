// 网页配网（方案 B）：Preferences(NVS) 保存 WiFi 凭据 + SoftAP 热点 + WebServer 配网页面
#include "wifi_prov.h"
#include "config.h"
#include "display.h"
#include <WiFi.h>
#include <ESPmDNS.h>
#include <WebServer.h>
#include <Preferences.h>
#include <ArduinoJson.h>
#include <ctype.h>
#include <vector>
#include <algorithm>

// ---------------- NVS 存储（Preferences，独立于 LittleFS 图片缓存） ----------------
static const char* kPrefNamespace = "poopaw-wifi";   // NVS 命名空间（≤15 字符）
static const char* kPrefKeySsid   = "ssid";
static const char* kPrefKeyPass   = "pass";

// ---------------- 配网热点 ----------------
static const char* kSetupApSsid      = "Poopaw-Setup";  // 固定开放热点名
static const uint8_t kSetupApChannel = 1;
static const uint32_t kRestartDelayMs = 1500;           // 留时间把保存结果返回给手机页面

static WebServer g_server(80);
static bool      g_restartPending = false;
static uint32_t  g_restartAt = 0;
static bool      g_provMode = false;        // true=SoftAP 配网模式；false=STA 正常模式（监测 Web 配置）
static bool      g_serverStarted = false;

struct ScanEntry {
  String  ssid;
  int32_t rssi;
  bool    secure;
};

bool wifiConfigLoad(String& ssid, String& password) {
  Preferences prefs;
  ssid = "";
  password = "";
  if (!prefs.begin(kPrefNamespace, true)) {
    // 首次使用、命名空间尚未创建时 nvs_open 返回 NOT_FOUND，按“没有保存过配置”处理
    Serial.println("[PROV] no saved WiFi config in NVS");
    return false;
  }
  bool hasSsid = prefs.isKey(kPrefKeySsid);
  if (hasSsid) {
    ssid = prefs.getString(kPrefKeySsid, "");
    password = prefs.getString(kPrefKeyPass, "");
  }
  prefs.end();
  return hasSsid && ssid.length() > 0;
}

bool wifiConfigSave(const String& ssid, const String& password) {
  Preferences prefs;
  if (!prefs.begin(kPrefNamespace, false)) {
    Serial.println("[PROV] preferences open(write) failed");
    return false;
  }
  // 先写密码再写 SSID 没用原子性保障，所以统一写完后再回读校验。
  // 注意 putString 对空串返回 0（与失败返回值相同），故不能仅凭返回值判断密码是否写入。
  prefs.putString(kPrefKeyPass, password);
  prefs.putString(kPrefKeySsid, ssid);
  bool ok = prefs.isKey(kPrefKeySsid) && prefs.isKey(kPrefKeyPass) &&
            prefs.getString(kPrefKeySsid, "") == ssid &&
            prefs.getString(kPrefKeyPass, "") == password;
  prefs.end();
  return ok;
}

// 配网页面（自包含，不依赖外网 CDN；放在 Flash，不占 RAM）
static const char kSetupPage[] PROGMEM = R"HTML(<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#2f8f5b">
<title>Poopaw 配网</title>
<style>
*{box-sizing:border-box}
[hidden]{display:none!important}
body{margin:0;padding:24px 14px;min-height:100vh;background:#eef4f0;color:#1e2b24;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",Roboto,sans-serif;-webkit-tap-highlight-color:transparent}
.card{max-width:480px;margin:0 auto 14px;padding:22px 18px;background:#fff;border-radius:16px;box-shadow:0 8px 24px rgba(31,63,45,.10)}
h1{display:flex;align-items:center;gap:8px;margin:0 0 8px;font-size:21px}
.sub{margin:0 0 14px;font-size:14px;line-height:1.6;color:#607067}
.hint{margin:10px 0 14px;font-size:12px;line-height:1.5;color:#8a9990}
.btn{display:block;width:100%;padding:13px 16px;border:0;border-radius:10px;font-size:16px;font-weight:600;cursor:pointer;transition:opacity .15s,transform .05s}
.btn:active{transform:scale(.98)}
.btn:disabled{opacity:.45;cursor:not-allowed}
.btn.primary{background:#2f8f5b;color:#fff}
.btn.ghost{background:#f1f6f3;color:#2f8f5b;border:1px solid #d5e4db}
.btn.small{width:auto;padding:0 14px;flex:none;font-size:14px}
.btn+.btn{margin-top:10px}
.status{min-height:22px;margin:12px 0 0;font-size:14px;line-height:1.5;word-break:break-word}
.status.info{color:#3d6b53}
.status.ok{color:#1d7a46;font-weight:600}
.status.error{color:#c0392b}
.net-list{list-style:none;margin:10px 0 0;padding:0;max-height:260px;overflow-y:auto;border:1px solid #e2ebe6;border-radius:12px}
.net-list:empty{display:none}
.net{display:flex;flex-direction:column;gap:6px;padding:12px 14px;cursor:pointer;border-bottom:1px solid #eef3f0}
.net:last-child{border-bottom:0}
.net:hover,.net:focus{background:#f5faf7;outline:none}
.net.active{background:#e7f4ec;box-shadow:inset 3px 0 0 #2f8f5b}
.net-name{font-size:15px;font-weight:600;word-break:break-all}
.net-meta{display:flex;align-items:center;gap:8px;font-size:12px;color:#7a8a81}
.bars{display:inline-flex;align-items:flex-end;gap:2px;height:12px}
.bars i{display:block;width:3px;background:#d3ded8;border-radius:1px}
.bars i:nth-child(1){height:4px}
.bars i:nth-child(2){height:6px}
.bars i:nth-child(3){height:9px}
.bars i:nth-child(4){height:12px}
.bars i.on{background:#2f8f5b}
.dbm{flex:1}
.badge{padding:1px 8px;border-radius:99px;font-size:11px}
.badge.locked{background:#fff3dc;color:#9a6400}
.badge.open{background:#e4f5ea;color:#1d7a46}
.form{margin-top:16px;padding-top:16px;border-top:1px dashed #dbe7e0}
label{display:block;margin:0 0 6px;font-size:13px;font-weight:600;color:#3c4f45}
input[type=text],input[type=password]{width:100%;padding:12px 13px;border:1px solid #cfdcd5;border-radius:10px;font-size:16px;background:#fbfdfc;color:#1e2b24;outline:none}
input[type=text]:focus,input[type=password]:focus{border-color:#2f8f5b;box-shadow:0 0 0 3px rgba(47,143,91,.12)}
.pw-row{display:flex;gap:6px;align-items:stretch}
.pw-row input{flex:1;min-width:0}
#ssid{margin-bottom:14px}
#saveBtn{margin-top:4px}
.foot{margin:0;text-align:center;font-size:12px;color:#8a9990;line-height:1.7}
</style>
</head>
<body>
<main>
<section class="card">
<h1>Poopaw 配网</h1>
<p class="sub">让设备连接家里的 WiFi。点击「扫描周围 WiFi」选择网络（或手动输入名称），填写密码后点「保存并连接」。保存成功后设备会自动重启并连接。</p>
<button id="scanBtn" type="button" class="btn primary">扫描周围 WiFi</button>
<button id="manualBtn" type="button" class="btn ghost">手动输入 WiFi 名称</button>
<div id="scanStatus" class="status" role="status" aria-live="polite"></div>
<ul id="netList" class="net-list"></ul>
<div id="form" class="form" hidden>
<label for="ssid">WiFi 名称（SSID）</label>
<input id="ssid" type="text" maxlength="32" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="选择上方 WiFi，或手动输入名称">
<label for="password">WiFi 密码</label>
<div class="pw-row">
<input id="password" type="password" maxlength="64" autocomplete="new-password" placeholder="开放网络可留空">
<button id="togglePwBtn" type="button" class="btn ghost small">显示</button>
</div>
<p class="hint">密码只保存在本设备 Flash 中，不会上传到服务器。开放网络可留空密码。</p>
<button id="saveBtn" type="button" class="btn primary">保存并连接</button>
</div>
<div id="status" class="status" role="status" aria-live="polite"></div>
</section>
<p class="foot">配网热点：Poopaw-Setup（开放热点）<br>配网地址：192.168.4.1</p>
</main>
<script>
(function () {
  var scanBtn = document.getElementById('scanBtn');
  var manualBtn = document.getElementById('manualBtn');
  var listEl = document.getElementById('netList');
  var formEl = document.getElementById('form');
  var ssidEl = document.getElementById('ssid');
  var pwEl = document.getElementById('password');
  var saveBtn = document.getElementById('saveBtn');
  var statusEl = document.getElementById('status');
  var scanStatusEl = document.getElementById('scanStatus');
  var togglePwBtn = document.getElementById('togglePwBtn');
  var saving = false;

  function setStatus(el, text, cls) {
    el.textContent = text;
    el.className = 'status' + (cls ? ' ' + cls : '');
  }
  function setBusy(busy) {
    scanBtn.disabled = busy || saving;
    saveBtn.disabled = busy || saving;
  }
  function barsFor(rssi) {
    if (rssi >= -55) return 4;
    if (rssi >= -67) return 3;
    if (rssi >= -78) return 2;
    return 1;
  }
  function highlightActive() {
    for (var i = 0; i < listEl.children.length; i++) {
      listEl.children[i].classList.toggle('active', listEl.children[i].dataset.ssid === ssidEl.value);
    }
  }
  function selectNetwork(net) {
    if (saving) return;
    var changed = ssidEl.value !== net.ssid;
    ssidEl.value = net.ssid;
    if (changed) pwEl.value = '';
    formEl.hidden = false;
    highlightActive();
    setStatus(statusEl, '已选择「' + net.ssid + '」，请输入密码后保存', 'info');
    if (net.secure) {
      pwEl.placeholder = '请输入 WiFi 密码';
      pwEl.focus();
    } else {
      pwEl.value = '';
      pwEl.placeholder = '开放网络，无需密码';
    }
  }
  function renderNetworks(items) {
    listEl.textContent = '';
    if (!items.length) {
      setStatus(scanStatusEl, '未找到 WiFi，请靠近路由器后重试', 'error');
      return;
    }
    items.forEach(function (net) {
      var li = document.createElement('li');
      li.className = 'net';
      li.dataset.ssid = net.ssid;
      li.setAttribute('role', 'button');
      li.tabIndex = 0;

      var name = document.createElement('span');
      name.className = 'net-name';
      name.textContent = net.ssid;   // 用 textContent 原样显示中文/emoji SSID，不转义不转码

      var meta = document.createElement('span');
      meta.className = 'net-meta';

      var bars = document.createElement('span');
      bars.className = 'bars';
      var level = barsFor(net.rssi);
      for (var i = 0; i < 4; i++) {
        var b = document.createElement('i');
        if (i < level) b.className = 'on';
        bars.appendChild(b);
      }

      var dbm = document.createElement('span');
      dbm.className = 'dbm';
      dbm.textContent = net.rssi + ' dBm';

      var secure = document.createElement('span');
      secure.className = 'badge ' + (net.secure ? 'locked' : 'open');
      secure.textContent = net.secure ? '已加密' : '开放';

      meta.appendChild(bars);
      meta.appendChild(dbm);
      meta.appendChild(secure);
      li.appendChild(name);
      li.appendChild(meta);
      li.addEventListener('click', function () { selectNetwork(net); });
      li.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); selectNetwork(net); }
      });
      listEl.appendChild(li);
    });
    setStatus(scanStatusEl, '找到 ' + items.length + ' 个 WiFi，点击列表中的网络进行选择', 'ok');
  }
  function doScan() {
    if (saving) return;
    listEl.textContent = '';
    setStatus(statusEl, '', '');
    setStatus(scanStatusEl, '正在扫描周围 WiFi，请稍候…', 'info');
    setBusy(true);
    var ctrl = new AbortController();
    var timer = setTimeout(function () { ctrl.abort(); }, 20000);
    fetch('/scan', { cache: 'no-store', signal: ctrl.signal })
      .then(function (res) {
        if (!res.ok) throw new Error('HTTP ' + res.status);
        return res.json();
      })
      .then(function (data) {
        renderNetworks(Array.isArray(data) ? data : []);
      })
      .catch(function (err) {
        setStatus(scanStatusEl, '扫描失败，请重试（' + err.message + '）', 'error');
      })
      .then(function () {
        clearTimeout(timer);
        setBusy(false);
      });
  }
  function doSave() {
    if (saving) return;
    var ssid = ssidEl.value;
    var password = pwEl.value;
    if (!ssid) {
      setStatus(statusEl, '请先选择或输入 WiFi 名称', 'error');
      return;
    }
    if (password.length > 0 && password.length < 8) {
      setStatus(statusEl, '密码至少 8 位；开放网络请留空密码', 'error');
      return;
    }
    if (password.length > 64) {
      setStatus(statusEl, '密码过长', 'error');
      return;
    }
    saving = true;
    setBusy(true);
    setStatus(statusEl, '正在保存配置…', 'info');
    var body = new URLSearchParams();
    body.append('ssid', ssid);
    body.append('password', password);
    fetch('/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: body.toString(),
      cache: 'no-store'
    })
      .then(function (res) {
        return res.json().catch(function () { return {}; }).then(function (data) {
          return { ok: res.ok, data: data };
        });
      })
      .then(function (r) {
        if (r.ok && r.data.ok) {
          var msg = r.data.message || '配置已保存，正在重启连接';
          setStatus(statusEl, msg, 'ok');
          setStatus(scanStatusEl, '设备正在重启，配网热点 Poopaw-Setup 将会关闭', 'info');
          var fields = formEl.querySelectorAll('input, button');
          for (var i = 0; i < fields.length; i++) fields[i].disabled = true;
          scanBtn.disabled = true;
          saveBtn.disabled = true;
        } else {
          saving = false;
          setBusy(false);
          setStatus(statusEl, (r.data && r.data.message) || '保存失败，请重试', 'error');
        }
      })
      .catch(function (err) {
        saving = false;
        setBusy(false);
        setStatus(statusEl, '保存失败：' + err.message, 'error');
      });
  }

  scanBtn.addEventListener('click', doScan);
  saveBtn.addEventListener('click', doSave);
  manualBtn.addEventListener('click', function () {
    if (saving) return;
    formEl.hidden = false;
    setStatus(statusEl, '请输入 WiFi 名称和密码', 'info');
    ssidEl.focus();
  });
  togglePwBtn.addEventListener('click', function () {
    var show = pwEl.type === 'password';
    pwEl.type = show ? 'text' : 'password';
    togglePwBtn.textContent = show ? '隐藏' : '显示';
  });
  ssidEl.addEventListener('input', highlightActive);
})();
</script>
</body>
</html>
)HTML";

static void sendJsonDoc(int code, JsonDocument& doc) {
  String out;
  serializeJson(doc, out);
  g_server.send(code, "application/json; charset=utf-8", out);
}

// 统一的 JSON 响应：{ "ok": bool, "message": "..." }
static void sendJson(int code, bool ok, const String& message) {
  JsonDocument doc;
  doc["ok"] = ok;
  doc["message"] = message;
  sendJsonDoc(code, doc);
}

static void sendSetupPage() {
  g_server.send_P(200, "text/html; charset=utf-8", kSetupPage);
}

static void handleRoot() {
  Serial.printf("[PROV] GET %s -> setup page\n", g_server.uri().c_str());
  sendSetupPage();
}

// ---------------- WiFi 扫描（配网页 /scan 与设备 API /api/device/wifi/scan 共用） ----------------
static int scanWifi(std::vector<ScanEntry>& nets) {
  nets.clear();
  // 阻塞扫描（每信道 150ms，约 2s）。AP+STA 下 AP 仍保持工作；STA 模式下也可边连边扫。
  int n = WiFi.scanNetworks(false, false, false, 150);
  Serial.printf("[WEB] scan returned %d\n", n);
  if (n > 0) {
    nets.reserve(n);
    for (int i = 0; i < n; ++i) {
      String ssid = WiFi.SSID(i);          // 直接取库返回的 UTF-8 String，不做任何转码
      if (ssid.length() == 0) continue;    // 隐藏网络（无 SSID）不展示
      int32_t rssi = WiFi.RSSI(i);
      bool secure = WiFi.encryptionType(i) != WIFI_AUTH_OPEN;
      // 同名多 AP 合并，保留信号最强的记录
      bool merged = false;
      for (auto& e : nets) {
        if (e.ssid == ssid) {
          if (rssi > e.rssi) { e.rssi = rssi; e.secure = secure; }
          merged = true;
          break;
        }
      }
      if (!merged) nets.push_back(ScanEntry{ssid, rssi, secure});
    }
  }
  WiFi.scanDelete();
  // 信号由强到弱排序，方便找到自己家的 WiFi
  std::sort(nets.begin(), nets.end(),
            [](const ScanEntry& a, const ScanEntry& b) { return a.rssi > b.rssi; });
  return n;
}

static void fillNetworkArray(JsonArray arr, const std::vector<ScanEntry>& nets) {
  for (const auto& e : nets) {
    JsonObject o = arr.add<JsonObject>();
    o["ssid"] = e.ssid;
    o["rssi"] = e.rssi;
    o["secure"] = e.secure;
  }
}

// GET /scan -> [{"ssid":"...","rssi":-45,"secure":true}, ...]
static void handleScan() {
  Serial.printf("[WEB] GET %s\n", g_server.uri().c_str());
  std::vector<ScanEntry> nets;
  scanWifi(nets);
  JsonDocument doc;
  JsonArray arr = doc.to<JsonArray>();
  fillNetworkArray(arr, nets);
  sendJsonDoc(200, doc);
}

// ---------------- 保存 WiFi 配置（配网页 /save 与设备 API /api/device/wifi 共用） ----------------
static bool validateWifiInput(const String& ssid, const String& password, String& err) {
  // 校验：SSID 为 UTF-8 字节串，最长 32 字节；密码为空（开放网络）或 8~63 位 / 64 位十六进制
  if (ssid.length() == 0) { err = "SSID 不能为空"; return false; }
  if (ssid.length() > 32) { err = "SSID 不能超过 32 字节"; return false; }
  if (password.length() != 0) {
    bool okLen = (password.length() >= 8 && password.length() <= 63);
    if (password.length() == 64) {
      okLen = true;
      for (size_t i = 0; i < password.length(); ++i) {
        if (!isxdigit((unsigned char)password.charAt(i))) { okLen = false; break; }
      }
    }
    if (!okLen) { err = "密码长度应为 8-63 位（或 64 位十六进制）"; return false; }
  }
  return true;
}

static void saveWifiAndRestart(const String& ssid, const String& password) {
  if (g_restartPending) {   // 已保存过，重启前的重复请求直接返回成功
    sendJson(200, true, "配置已保存，正在重启连接");
    return;
  }
  String err;
  if (!validateWifiInput(ssid, password, err)) {
    sendJson(400, false, err);
    return;
  }
  if (!wifiConfigSave(ssid, password)) {
    Serial.println("[WEB] save to NVS failed");
    sendJson(500, false, "保存失败，请重试");
    return;
  }
  Serial.printf("[WEB] config saved, ssid=%s, restarting soon\n", ssid.c_str());

  sendJson(200, true, "配置已保存，正在重启连接");
  g_server.client().flush();     // 先把响应发出去，再在后续循环中重启
  g_restartPending = true;
  g_restartAt = millis() + kRestartDelayMs;
}

// POST /save（application/x-www-form-urlencoded: ssid=...&password=...）
static void handleSave() {
  Serial.printf("[WEB] POST %s\n", g_server.uri().c_str());
  saveWifiAndRestart(g_server.arg("ssid"), g_server.arg("password"));
}

// ---------------- 设备 API：供监测 Web（后端代理）在设备联网时调用 ----------------
// GET /api/device/wifi/status
static void handleApiStatus() {
  JsonDocument doc;
  doc["ok"] = true;
  doc["device_id"] = DEVICE_ID;
  doc["mode"] = g_provMode ? "ap" : "sta";
  bool connected = (WiFi.status() == WL_CONNECTED);
  doc["connected"] = connected;
  if (connected) {
    doc["ssid"] = WiFi.SSID();
    doc["rssi"] = WiFi.RSSI();
    doc["ip"] = WiFi.localIP().toString();
  } else {
    doc["ssid"] = "";
    doc["rssi"] = 0;
    doc["ip"] = "";
  }
  String savedSsid, savedPass;
  doc["saved"] = wifiConfigLoad(savedSsid, savedPass);   // 只报告是否已存 NVS，绝不返回密码
  sendJsonDoc(200, doc);
}

// GET /api/device/wifi/scan -> {"ok":true,"networks":[...]}
static void handleApiScan() {
  Serial.println("[WEB] GET /api/device/wifi/scan");
  std::vector<ScanEntry> nets;
  scanWifi(nets);
  JsonDocument doc;
  doc["ok"] = true;
  JsonArray arr = doc["networks"].to<JsonArray>();
  fillNetworkArray(arr, nets);
  sendJsonDoc(200, doc);
}

// POST /api/device/wifi  body: {"ssid":"...","password":"..."}
static void handleApiSave() {
  Serial.println("[WEB] POST /api/device/wifi");
  if (!g_server.hasArg("plain")) {
    sendJson(400, false, "请求体为空");
    return;
  }
  JsonDocument doc;
  if (deserializeJson(doc, g_server.arg("plain"))) {
    sendJson(400, false, "请求体不是合法 JSON");
    return;
  }
  String ssid = doc["ssid"] | "";
  String password = doc["password"] | "";
  saveWifiAndRestart(ssid, password);
}

static void handleNotFound() {
  Serial.printf("[WEB] unhandled method=%d uri=%s\n", (int)g_server.method(), g_server.uri().c_str());
  if (g_provMode && g_server.method() == HTTP_GET) {
    // 配网模式下手机浏览器/系统探测可能请求 "/" 以外的路径（/index.html、/generate_204 等），
    // 或经代理发送绝对 URI；只要请求到了设备，GET 一律返回配网页面，避免出现 “Not Found”。
    sendSetupPage();
    return;
  }
  g_server.send(404, "text/plain; charset=utf-8", "Not Found");
}

static void registerRoutes() {
  g_server.on("/", HTTP_GET, handleRoot);
  g_server.on("/scan", HTTP_GET, handleScan);
  g_server.on("/save", HTTP_POST, handleSave);
  g_server.on("/api/device/wifi/status", HTTP_GET, handleApiStatus);
  g_server.on("/api/device/wifi/scan", HTTP_GET, handleApiScan);
  g_server.on("/api/device/wifi", HTTP_POST, handleApiSave);
  g_server.onNotFound(handleNotFound);
}

static void startWeb(bool provisioning) {
  if (g_serverStarted) return;
  g_provMode = provisioning;
  g_serverStarted = true;
  registerRoutes();
  g_server.begin();
  if (provisioning) {
    Serial.println("[PROV] web server ready, open http://192.168.4.1");
  } else {
    Serial.printf("[WEB] config server ready on http://%s/ (local page + device API)\n",
                  WiFi.localIP().toString().c_str());
  }
}

void wifiWebLoop() {
  if (g_serverStarted) g_server.handleClient();
  if (g_restartPending && (int32_t)(millis() - g_restartAt) >= 0) {
    Serial.println("[WEB] restarting now to apply WiFi config...");
    delay(50);
    ESP.restart();
  }
}

void wifiProvisionRun() {
  Serial.println("[PROV] entering WiFi provisioning mode");

  // AP+STA：AP 提供 "Poopaw-Setup" 热点，STA 接口负责扫描周围 WiFi。
  // 关闭自动重连并断开 STA，停掉对旧凭据的后台重试，避免干扰热点。
  WiFi.setAutoReconnect(false);
  WiFi.mode(WIFI_AP_STA);
  WiFi.disconnect();

  IPAddress apIp(192, 168, 4, 1);
  bool cfgOk = WiFi.softAPConfig(apIp, apIp, IPAddress(255, 255, 255, 0));
  // 密码传 NULL：core 4.0.0 的 APClass::create() 在不给密码时 authmode 保持 OPEN（开放热点）
  bool apOk = WiFi.softAP(kSetupApSsid, (const char*)nullptr, kSetupApChannel, 0, 4);
  Serial.printf("[PROV] SoftAP \"%s\" %s (config=%d), IP=%s\n",
                kSetupApSsid, apOk ? "started" : "FAILED", cfgOk ? 1 : 0,
                WiFi.softAPIP().toString().c_str());

  displayShowWifiSetup();

  startWeb(true);
  for (;;) {
    wifiWebLoop();
    delay(2);
  }
}

void wifiWebStartSta() {
  if (g_serverStarted) return;
  // 设备在线时注册 mDNS 服务，后端据此发现设备的配置端口（TXT device=<DEVICE_ID>）
  MDNS.addService("poopaw-device", "tcp", 80);
  MDNS.addServiceTxt("poopaw-device", "tcp", "device", DEVICE_ID);
  Serial.println("[WEB] mDNS service _poopaw-device._tcp registered");
  startWeb(false);
}
