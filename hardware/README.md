# 宠物猫粪便健康监测系统 —— ESP32-WROVER-DEV 硬件端

硬件端完成：**HX711 称重感知排便 → ESP32-WROVER-DEV + OV5640 拍照 → 上传后端 → 轮询分析结果 → ILI9341 彩屏显示健康状态**；后端不可达时图片缓存到 Flash（LittleFS），网络恢复后自动补传。

工程路径：`c:\Users\YAOob\Desktop\毕设\hardware\`

---

## 1. 硬件清单

| 模块 | 型号 | 说明 |
|------|------|------|
| 主控 | **ESP32-WROVER-DEV V1.6 CAM 开发板** | ESP32-D0WDQ6，4MB PSRAM，板载 CH340C，配 OV5640（SCCB 0x3C）；**不是 AI-Thinker ESP32-CAM** |
| 屏幕 | 2.4" ILI9341 SPI 彩屏 | 240×320，横屏；8 脚带电平转换模块，**VCC 必须 5V** |
| 称重 | HX711 + 电阻应变式称重传感器 | 量程按需（如 5kg） |
| 其它 | 杜邦线、10kΩ 电阻 ×1 | GPIO12 下拉（见接线注意） |

---

## 2. 引脚分配（ESP32-WROVER-DEV V1.6，摄像头座与 WROVER-KIT / Freenove 同序）

> ⚠ 本板摄像头座**不是** AI-Thinker ESP32-CAM 的引脚顺序。板子丝印为 `ESP32-WROVER-DEV V1.6`，摄像头座走线对应 arduino-esp32 `camera_pins.h` 的 `CAMERA_MODEL_WROVER_KIT`：
> **XCLK=21**，SIOD=26，SIOC=27，**D0..D7 = 4, 5, 18, 19, 36, 39, 34, 35**，VSYNC=25，HREF=23，PCLK=22，PWDN/RESET 未接 GPIO（-1）。
> 若误用 AI-Thinker 的映射（XCLK=0、PWDN=32、D0=5），XCLK 根本没送到摄像头 → SCCB 无 ACK、`esp_camera_init` 返回 0x106。

摄像头座固定占用 `GPIO 4, 5, 18, 19, 21, 22, 23, 25, 26, 27, 34, 35, 36, 39`，**绝对不能挪用**。其余分配如下：

| 功能 | GPIO | 方向 | 备注 |
|------|------|------|------|
| UART0 TX（烧录/日志） | GPIO 1 | — | 接 USB-TTL 的 RX |
| UART0 RX（烧录） | GPIO 3 | — | 接 USB-TTL 的 TX |
| **TFT 彩屏 MOSI (SDA)** | **GPIO 13** | 输出 | HSPI MOSI |
| **TFT 彩屏 SCK** | **GPIO 14** | 输出 | HSPI SCLK |
| **TFT 彩屏 CS** | **GPIO 15** | 输出 | HSPI CS |
| **TFT 彩屏 DC** | **GPIO 2** | 输出 | 与板载 IO2 指示灯共用（实测可正常显示） |
| TFT 彩屏 RST | — | — | **直接接到 ESP32 的 EN 引脚**，不占 GPIO（`TFT_RST=-1`，库发 SWRESET 软件复位） |
| TFT 彩屏 BL/LED | — | — | **直接接 3.3V**，常亮，不占 GPIO |
| TFT 彩屏 VCC | — | — | **接 5V**（该模块带电平转换芯片，VCC 必须 5V） |
| **HX711 DOUT (DT)** | **GPIO 33** | 输入 | 模块的 DOUT（WROVER-DEV 板无 GPIO16，改用 GPIO33）|
| **HX711 SCK** | **GPIO 12** | 输出 | 模块的 SCK —— **必须外接 10kΩ 下拉到 GND**（见下） |
| 补光灯 | — | — | 本板**没有** AI-Thinker 的 GPIO4 白光补光灯；GPIO4 是摄像头 D0，严禁当输出驱动（`CAM_FLASH_PIN=-1`、`CAM_USE_FLASH=0`） |

> ⚠️ **GPIO 12 下拉电阻（必须）**：GPIO12 是 ESP32 的 MTDI 启动管脚，上电瞬间若为高电平会强制 Flash 工作在 1.8V，导致模块无法启动。HX711 的 SCK 线上电时为高阻浮空，可能误判为高，因此**必须在 GPIO12 与 GND 之间接一个 10kΩ 下拉电阻**，确保上电时为低电平。

> 💡 TFT 的 RST 接 EN、BL 接 3.3V，可省出两个宝贵 GPIO 给称重模块，是本接线的核心取舍。若想单独控制背光，可把 BL 改接空闲引脚（但目前已无空闲 GPIO，需放弃补光灯或改用软件 SPI）。

### 接线一览

```
ESP32-WROVER-DEV       ILI9341 屏
   5V ───────────────── VCC      （模块带电平转换，必须 5V）
   GND ──────────────── GND
   GPIO13 ───────────── MOSI/SDA
   GPIO14 ───────────── SCK
   GPIO15 ───────────── CS
   GPIO2  ───────────── DC
   EN    ────────────── RST      （共用复位）
   3.3V  ────────────── BL/LED   （常亮）

ESP32-WROVER-DEV       HX711
   3.3V ─────────────── VCC
   GND  ─────────────── GND
   GPIO33 ───────────── DOUT (DT)
   GPIO12 ───────────── SCK
                          │
                       10kΩ
                          │
                         GND        （GPIO12 下拉，必须）

HX711 ──────────────── 称重传感器（E+/E-/A+/A- 按模块丝印接）
```

---

## 3. 配置项

全部集中在 [`include/config.h`](file:///c:/Users/YAOob/Desktop/毕设/hardware/include/config.h)，修改后重新编译烧录：

| 宏 | 说明 | 示例 |
|----|------|------|
| `WIFI_SSID` / `WIFI_PASSWORD` | WiFi | 改成你的热点 |
| `BACKEND_BASE` | 后端地址 | 填后端电脑的**局域网 IP**，如 `http://192.168.1.100:8000` |
| `DEVICE_ID` | 设备编号 | `LITTER-001` |
| `CAM_FRAMESIZE` | 拍照分辨率 | 默认 `FRAMESIZE_SVGA`（800×600） |
| `SCALE_CALIBRATION` | 称重标定系数 | **必须用砝码现场校准**，默认仅占位 |
| `SCALE_TRIGGER_GRAMS` | 排便触发阈值(g) | 默认 20 |
| `SCALE_DEBOUNCE_MS` | 事件冷却防抖(ms) | 默认 30000 |
| `HEALTH_SCORE_WARN/CRIT` | 屏显告警阈值 | 默认 60 / 40 |

> 🔴 **后端监听地址**：后端默认监听 `127.0.0.1`，ESP32 无法访问。启动后端时需监听 `0.0.0.0`，例如 `uvicorn app.main:app --host 0.0.0.0 --port 8000`，并确保电脑防火墙放行 8000 端口。

### 3.1 网页配网（免改代码换 WiFi）

WiFi 凭据按以下优先级选择：

1. **NVS（Preferences）中网页配网保存的 SSID/密码**（命名空间 `poopaw-wifi`，键 `ssid` / `pass`）；
2. NVS 为空时，回退到 `config.h` 的 `WIFI_SSID` / `WIFI_PASSWORD`（编译宏 / 工厂默认值）。

触发配网的条件：没有可用凭据（NVS 为空，且编译宏为空或仍是占位符 `YOUR_WIFI_SSID`），**或**用当前凭据连接超过 `WIFI_TIMEOUT_MS` 失败。能连上则不进入配网，启动流程与原来一致。

配网步骤：

1. 板子上电，连接失败后自动进入配网模式，屏幕显示 `WIFI SETUP MODE / Poopaw-Setup / 192.168.4.1`；
2. 手机连接开放热点 **`Poopaw-Setup`**（无密码）；
3. 浏览器打开 **`http://192.168.4.1`**；
4. 点「扫描周围 WiFi」，在列表中选自己的 SSID（显示信号强度和是否加密，中文 SSID 正常显示），输入密码后点「保存并连接」；
5. 页面提示「配置已保存，正在重启连接」，设备自动重启并以新配置连网，串口打印 `[WIFI] using saved config: ...` 与 `[WIFI] connected, IP=...`。

说明：

- **两种入口（设备在线时优先用监测 Web，离线时用热点兜底）**：
  - 设备已联网：监测前端「系统设置 → 设备 WiFi」经后端下发/更换 WiFi，无需手机连热点。后端通过 mDNS 服务 `_poopaw-device._tcp`（TXT `device=LITTER-001`）发现设备；设备在 80 端口提供 `GET /api/device/wifi/status`、`GET /api/device/wifi/scan`、`POST /api/device/wifi`，保存后同样写入 NVS 并重启。后端接口见 `backend/API.md` 第 11 节。
  - 设备离线（首次使用，或换到当前连不上的 WiFi）：监测 Web 访问不到设备，只能用上面的 `Poopaw-Setup` 热点 + `192.168.4.1` 本地页面兜底。
  - 设备联网后，本地配网页也可通过 `http://<设备当前 IP>/`（支持 mDNS 的系统上可用 `http://litter-monitor.local/`）访问；STA 模式下点「扫描」会让设备短暂离网重连，约 8–10 秒后返回结果。
- 配置保存在 NVS，断电或仅重烧 app 都不会丢失；之后开机直接连网、不进配网，mDNS / 拍照上传流程不受影响（配网只负责 WiFi，后端地址仍走 `BACKEND_BASE` 的 mDNS 域名）。
- 只有网页保存的配置会写入 NVS；编译宏只作为 NVS 为空时的默认值，不会被自动写入。
- 想重新配网：让旧 WiFi 不可用（关路由 / 改密码）后重启即可自动进入配网；也可只清空 NVS（需先按 §4 进入下载模式）：

```powershell
C:\pio\packages\tool-esptool\esptool.exe --chip esp32 --port COM3 --before no-reset --after hard-reset erase-region 0x9000 0x5000
```

  `0x9000/0x5000` 是 `partitions.csv` 的 nvs 分区；只清 NVS，不动 app 和 LittleFS 图片缓存。
- 配网热点是开放热点，WiFi 密码以明文存于 NVS，仅适用于本地配网场景；配网完成后热点不再开启。

---

## 4. 编译与烧录

### 方式 A：PlatformIO（推荐）

```bash
cd c:\Users\YAOob\Desktop\毕设\hardware
pio run                 # 编译
pio device monitor      # 串口日志，115200（会占用 COM3，烧录前先关掉）
```

> 首次编译会自动下载 espressif32 平台、工具链和依赖库（TFT_eSPI / HX711 / ArduinoJson），需联网，耗时较长。
> 本工程提供了独立的 `.pio-venv`（PlatformIO 运行环境）和 `.pio-core`（核心/缓存），均在 `.gitignore` 中，不会污染仓库。

#### 烧录（2026-12-28 实测，手动进下载模式）

板载 CH340C 的 DTR/RTS 自动下载不可用，按 handoff 里验证过的方式：

1. 接好 USB（`COM3`），确认没有串口监视器占着端口；
2. 按住 **BOOT** → 短按 **EN(RST)** → 松开 EN → 松开 BOOT；
3. 立即执行：

```powershell
$env:PLATFORMIO_CORE_DIR = 'C:\pio'
C:\pio\packages\tool-esptool\esptool.exe --chip esp32 --port COM3 --baud 115200 `
  --before no-reset --after hard-reset write-flash 0x10000 `
  C:\Users\YAOob\Desktop\毕设\hardware\.pio\build\esp32cam\firmware.bin
```

看到 `Hash of data verified.` 即写入成功。只烧 app 分区（0x10000，`partitions.csv` 的 app0 2MB）；bootloader / 分区表沿用板内已有内容。烧完若串口没有启动日志，短按一下 EN 即可。

#### ⚠ 两个已实测的坑（相关修复不要删）

1. **TFT_eSPI 必须注入项目的 `User_Setup.h` —— 白屏根因**
   - TFT_eSPI 库目录自带一份 `User_Setup.h`。编译库源码时 `-I` 搜索顺序是库目录在前、项目 `include/` 不在列表中，所以 `#include <User_Setup.h>` 实际命中的是库默认配置：**`TFT_DC=GPIO0`、`TFT_RST=GPIO2`、SPI 27MHz**，而不是项目的 `DC=GPIO2、RST=-1、HSPI 13/14/15`。
   - 实接的显示屏 DC 脚因此被库当成 RST 一直拉高，屏停在“数据模式”、不执行任何初始化命令 → 纯白。
   - 修复：`platformio.ini` 的 `build_flags` 里加了 `-DUSER_SETUP_LOADED=1` 和 `-include include/User_Setup.h`，强制 TFT_eSPI 库源码也用项目配置；`display.cpp` 另有 `static_assert` 护栏，配置丢了会直接编译报错。
   - 改完 `User_Setup.h` 里的引脚/频率后，请 `pio run -t clean` 再 `pio run`：该文件靠 `-include` 注入，PlatformIO 的增量扫描不会追踪它对 `TFT_eSPI.cpp` 的依赖。
   - **`LCD_ID_readback=0x0000` 不是故障**：本屏 8 根线里没有接 SDO/MISO，读回必然是 0。判断屏幕是否正常看开机 0.4s 红屏自检和 `[DISP] pins MOSI=13 SCLK=14 CS=15 DC=2 RST=-1` 日志。
2. **摄像头不是 AI-Thinker 引脚 —— 0x106 根因**
   - 旧 `camera.cpp` 的 XCLK=0、PWDN=32、D0=5 是 AI-Thinker ESP32-CAM 的；WROVER-DEV 上 XCLK 实际是 **GPIO21**，数据线为 4/5/18/19/36/39/34/35，PWDN/RESET 未接（-1）。
   - `camHwProbe()` 的 LEDC：core 4.0.0 的 LEDC 时钟源 80MHz，10MHz 最多 3-bit 分辨率；旧代码用 8-bit 必然失败，XCLK 没跑起来就去扫 I2C，所以“无 ACK”是假阴性。现用 `LEDC_TIMER_2_BIT`、`duty=2/4` 并检查返回值。
   - GPIO4 是摄像头 D0，不是补光灯：旧 `CAM_FLASH_PIN=4` 会把它 `pinMode(OUTPUT)` 并与传感器输出打架；现改为 `CAM_FLASH_PIN=-1`、`CAM_USE_FLASH=0`。
   - 正常开机日志的关键行：
     ```
     [CAM] XCLK(GPIO21) ON: LEDC 10MHz 2-bit duty=2/4, ledcReadFreq=10000000 Hz
     [CAM]   I2C ACK at 0x3C  (OV2640=0x30  OV5640=0x3C)
     [CAM] init OK, sensor PID=0x5640 (OV5640=0x5640), framesize_enum=11
     [CAM] self-test: frame OK 800x600, 12807 bytes, JPEG SOI=FFD8
     ```

### 方式 B：Arduino IDE

1. 安装 `esp32` 开发板包（版本 2.0.x 稳定）。
2. 库管理器安装：`TFT_eSPI`、`HX711`、`ArduinoJson`（v7）。
3. 把 `include/config.h` 的配置复制到 sketch，把 `include/User_Setup.h` 放到 `~/Arduino/libraries/TFT_eSPI/` 覆盖默认配置（或在 IDE 中选择对应引脚）。
4. 开发板选 `ESP32 Wrover Module`（不是 `AI Thinker ESP32-CAM`），**Partition Scheme 用 `partitions.csv` 的自定义分区表**，**PSRAM 选 Enabled**。
5. 把 `src/*.cpp` 内容合并为一个 `.ino`（Arduino IDE 单文件），或用 Arduino IDE 的多文件功能。

### 烧录接线（本板自带 CH340C，直接插 USB 即可）

| USB-TTL | ESP32-WROVER-DEV |
|---------|-----------|
| 5V | 5V / VCC |
| GND | GND |
| TX | U0R (GPIO3) |
| RX | U0T (GPIO1) |

若用外置 USB-TTL：**GPIO0 接 GND → 按一下 EN → 烧录 → 烧完断开 GPIO0 → 再按 EN 运行**。

---

## 5. 工作流程与串口日志

正常一次排便，串口应依次打印：

```
[MAIN] defecation event! weight=42.5g
[MAIN] captured 48231 bytes, ts=1733635200123
[UP] ok analysis_id=550e8400-e29b-41d4-a716-446655440000
[POLL] status=pending
[POLL] status=processing
[POLL] completed score=82 blood=0
```

屏幕依次显示：`待机(称重)` → `拍照中` → `上传中` → `AI 分析中` → 结果页（绿底健康分 / 橙底提醒 / 红底警告）。

### 屏显规则

| 情况 | 屏幕 |
|------|------|
| 正常 | 绿底，大号健康分 + 颜色/性状 |
| 健康分 < 60 或带粘液 | 橙底「健康状况留意」 |
| 带血 或 健康分 < 40 | 红底「疑似异常，请就医」 |
| 上传/分析中 | 黑色过渡页 + 文字提示 |

### 断网降级

- 上传时后端不可达 → 图片写入 LittleFS，屏幕显示「网络异常，图片已缓存，将自动补传」。
- 恢复网络且 NTP 同步后，每 30s 自动重试补传，成功则从 Flash 删除。
- 最多缓存 20 张，满则丢弃最旧。
- 若 NTP 始终未同步，图片仍会缓存，待同步后以补传时刻为时间戳上传。

---

## 6. 验收核对清单

1. ✅ 接线说明清晰（见第 2 节，照表接线即可）
2. ✅ 编译通过（`pio run`）
3. ✅ 串口日志：称重触发 → 拍照 → 上传拿 analysis_id → 轮询到 completed
4. ✅ 屏幕显示健康分与异常警示
5. ✅ 断网恢复后补传（或正确报错重试）
6. ✅ 后端实测收到上传并返回分析结果（用后端 `/api/records` 或 Web 端核对）

---

## 7. 契约红线（来自 backend/API.md，已严格遵守）

- `timestamp` 字段为 **int64 Unix 毫秒**（用 NTP + `gettimeofday` 取微秒级精度），绝不能传秒。
- 所有响应按统一信封 `{code, message, data}` 解析；`code == 0` 才取 `data`，非 0 走错误分支。
- `POST /api/upload` 为 `multipart/form-data`，字段严格为 `file / device_id / timestamp / weight_g`，**未自创字段**；`file` 的 `Content-Type` 设为 `image/jpeg`（后端按此判扩展名）。
- `GET /api/analysis/{id}` 以 `status` 为单一事实源，处理 `pending/processing` 中间态，直到 `completed/failed`。

---

## 8. Wokwi 在线仿真验证（硬件未到货时）

> Wokwi 没有摄像头外设，也没有 HX711 模型，所以仿真工程用 `-DSIMULATION` 宏把这两替换为软件模拟，**显示 / 上传 / 轮询 / 缓存逻辑跑的是和真机完全相同的代码**，用于在无硬件时验证主流程。

### 8.1 仿真替换了什么

| 模块 | 真机 | 仿真（`SIMULATION`） |
|------|------|----------------------|
| 摄像头 | OV5640 实拍 JPEG | 内置 16×16 有效 JPEG（`src/sim_fake_jpeg.h`） |
| HX711 称重 | 真实传感器读数 | 软件注入「0→650g→停留→回落→0」周期曲线（`scale.cpp` 仿真分支），周期 45s |
| ILI9341 显示 | 真实屏 | Wokwi ILI9341 模型，**引脚与真机一致**（13/14/15/2，RST/BL 接 3V3） |
| WiFi / HTTP 上传 / 轮询 | 真实 | 真实代码（Wokwi 桥接主机网络） |

### 8.2 运行步骤（推荐：Wokwi for VS Code 扩展）

1. VS Code 安装扩展 **Wokwi for VS Code**（或 Wokwi for Code）。
2. 用 VS Code 打开目录 `c:\Users\YAOob\Desktop\毕设\hardware\wokwi\`。
3. 确认后端在运行：`uvicorn app.main:app --host 0.0.0.0 --port 8000`（仿真走主机网络，`127.0.0.1:8000` 可达）。
4. 按 `F1` → **Wokwi: Start Simulator**（或点 diagram.json 上的 ▶ 播放按钮）。
   - 扩展会自动用 PlatformIO 编译 `esp32-wokwi` 环境并加载 `firmware.elf`。
5. 观察：
   - 串口监视器打印 `[SCALE] simulation mode` → 重量曲线 → `[MAIN] defecation event!` → `[CAM] sim captured` → `[UP] ok analysis_id=...` → `[POLL] completed`。
   - ILI9341 屏幕依次显示：待机(称重数值变化) → 拍照中 → 上传中 → 分析中 → 结果页（健康分 / 颜色 / 带血警示）。

### 8.3 仿真接线（`wokwi/diagram.json`，已写好）

| Wokwi ILI9341 | ESP32 GPIO |
|---------------|------------|
| SDI (MOSI) | IO13 |
| SCK | IO14 |
| CS | IO15 |
| DC | IO2 |
| VCC | 3V3 |
| LED (背光) | 3V3 |
| RST | 3V3 |
| GND | GND |

> 与真机引脚完全对应：真机 RST 接 EN、BL 接 3V3，仿真里 RST/BL 都接 3V3，效果一致（`TFT_RST = -1`，靠软件复位初始化屏幕）。

### 8.4 在浏览器版 wokwi.com 运行（免安装，最快上手）

仓库已备好单文件演示 [litter_monitor_web.ino](file:///c:/Users/YAOob/Desktop/毕设/hardware/wokwi/litter_monitor_web.ino)：把摄像头/称重替换为软件模拟，显示改用 Adafruit_ILI9341（引脚在构造函数里传，无需配置文件），**业务逻辑（状态机 / 排便判定 / multipart 上传 / 轮询 / 缓存）与真实固件完全一致**，可直接粘到 wokwi.com 网页版用云端编译器运行——本地无需装 PlatformIO / 工具链。

步骤：
1. 打开 <https://wokwi.com> ，新建工程选 **ESP32**，添加 **ILI9341** 屏；
2. 按 §8.3 接线：IO13→SDI、IO14→SCK、IO15→CS、IO2→DC，VCC/LED/RST 接 3V3，GND 接 GND；
3. 清空编辑器，把 `litter_monitor_web.ino` 整个粘贴进去；
4. 点 ▶ 运行（Wokwi 自动解析 `Adafruit ILI9341`、`ArduinoJson` 等依赖并云端编译）；
5. 观察串口：`[SCALE] simulation mode` → 重量曲线变化 → `[MAIN] defecation event!` → 屏幕依次显示待机 / 拍照 / 上传 / 分析。

> 注意：Wokwi 云端访问不到你本机 `127.0.0.1:8000`。要跑通「上传成功 → 轮询 → 结果页」的完整链路，需把后端用隧道（`ngrok http 8000` 等）暴露到公网，并把 `litter_monitor_web.ino` 顶部的 `BACKEND_BASE` 改成公网地址后重新运行。否则会走到「网络异常 → 缓存 → 补传」的降级分支——同样能验证断网处理逻辑。

### 8.5 验证排便触发逻辑

仿真重量曲线在 `scale.cpp` 的 `scaleReadGrams()` 仿真分支，可调整曲线验证边界：
- 把峰值改到 `< SCALE_TRIGGER_GRAMS`（默认 20g）→ 不应触发事件；
- 把停留段缩短到 `< SCALE_MIN_OCCUPY_MS`（默认 3s）→ 应判定为误触不触发；
- 正常曲线 → 应在「回落」时刻触发一次，随后 `SCALE_DEBOUNCE_MS`（默认 30s）冷却内不重复。

触发判定代码在 `scale.cpp::scaleCheckEvent`，真机/仿真共用同一实现，仿真跑通即代表逻辑正确。
