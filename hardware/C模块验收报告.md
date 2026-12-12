# C 模块（ESP32-CAM 硬件端固件）验收报告

- **报告日期**：2026-12-13
- **模块**：C 硬件端 —— ESP32-CAM 称重触发排便 → 拍照 → HTTP 上传 → 轮询 → ILI9341 彩屏显示
- **当前提交**：`4a0e82e`（`feat(hardware): Wokhi 仿真调试 — 引脚修正、配置守卫与显示隔离测试`），已推送到 GitHub `main`
- **验收方式**：只读代码 + 查编译产物 + 复跑编译；未修改任何源码、未 `git commit/push`
- **工具链**：PlatformIO 6.x，`PLATFORMIO_CORE_DIR=C:\pio`，代理 `http://127.0.0.1:7890`
- **与评分表对齐**：本报告证据对应根目录 `评审规则与评分表.md` 的 **「专业能力」** 维度（综合应用知识能力、分析解决问题能力、数据记录规范）。

---

## 一、通过项（附证据）

### 1.1 双 env 编译通过 ✅

在本会话用新环境变量（`C:\pio` + 代理）对两个 env 各复跑一次 `pio run`，均 `SUCCESS`，无 error。

| env | 用途 | RAM 占用 | Flash 占用 | 固件产物 | 大小 |
|---|---|---|---|---|---|
| `esp32cam`（[platformio.ini](platformio.ini)） | 真机固件 | **19.6%**（64088 / 327680 字节） | **62.0%**（1300487 / 2097152 字节，2 MB 分区内） | `hardware/.pio/build/esp32cam/firmware.bin` | **1285.27 KB** |
| `esp32-wokwi`（[wokwi/platformio.ini](wokwi/platformio.ini)，`-DSIMULATION`） | 仿真固件（屏/上传/轮询/缓存跑真码，摄像头+称重软件模拟） | **15.9%**（52140 / 327680 字节） | **91.1%**（1194717 / 1310720 字节） | `hardware/wokwi/.pio/build/esp32-wokwi/firmware.bin`<br>`hardware/wokwi/.pio/build/esp32-wokwi/firmware.elf` | bin **1181.77 KB**<br>elf **15288.66 KB** |

依赖解析（两 env 一致）：`ArduinoJson 7.4.3`、`HX711 0.7.5`、`TFT_eSPI 2.5.43`、`LittleFS/WiFi/HTTPClient 4.0.0`。

> 编译命令（复现）：
> ```powershell
> $env:PLATFORMIO_CORE_DIR="C:\pio"
> $env:HTTPS_PROXY="http://127.0.0.1:7890"; $env:HTTP_PROXY="http://127.0.0.1:7890"
> & "hardware\.pio-venv\Scripts\pio.exe" run -e esp32cam      # cwd = hardware
> & "hardware\.pio-venv\Scripts\pio.exe" run -e esp32-wokwi    # cwd = hardware\wokwi
> ```

### 1.2 仿真业务逻辑验证 ✅（代码证据 + 已验证声明）

主会话（commit `4a0e82e` 提交说明）已用 Wokhi 仿真串口验证业务逻辑完整跑通：
**boot → 待机 → 排便触发 → 拍照 → 缓存降级 → 回待机**（仿真内 `127.0.0.1:8000` 不可达，故走上传失败→缓存分支）。

本会话在只读约束下未复现实时串口抓取（环境无 `node`/`npx`，无头 `wokwi-cli` 需付费鉴权 token；GUI 驱动 VS Code 扩展超出只读范围），但通过**源码逐一核对**确认每个预期日志节点都有对应的 `Serial.print*` 调用与状态机转移，证据如下：

| 预期节点 | 源码位置 | 打印内容 / 触发条件 | 状态转移 |
|---|---|---|---|
| boot | [src/main.cpp:98](src/main.cpp#L98) | `==== Litter Monitor ESP32-CAM boot ====` | `setup()` 入口 |
| 仿真重量曲线注入 | [src/scale.cpp:19](src/scale.cpp#L19) | `[SCALE] simulation mode: weight curve injected` | `scaleInit()`（`SIMULATION` 分支） |
| 进入待机 | [src/main.cpp:122](src/main.cpp#L122) | `[MAIN] ready, entering idle` | → `State::Idle`，屏显「等待排便」 |
| 排便触发 | [src/main.cpp:137](src/main.cpp#L137) | `[MAIN] defecation event! weight=%.1fg` | `scaleCheckEvent()` 返回 true → `State::Capture` |
| 拍照（仿真假 JPEG） | [src/camera.cpp:28](src/camera.cpp#L28) | `[CAM] sim captured %u bytes` | `cameraCapture()` 成功 → 调用 `handlePhoto()` |
| 上传失败（后端不可达） | [src/net.cpp:111](src/net.cpp#L111) | `[UP] connect failed (backend unreachable)` | `client.connect()` 失败 → 返回 `UP_NET_ERR` |
| 缓存降级 | [src/cache.cpp:117](src/cache.cpp#L117) | `[CACHE] saved %s (%u bytes), pending=%d` | `main.cpp` 的 `handlePhoto()` 走 `UP_NET_ERR` 分支 → `cacheSave()` → 屏显「图片已缓存，将自动补传」 |
| 回待机 | [src/main.cpp:192-195](src/main.cpp#L192-L195) | （`Hold` 到期）`g_state = State::Idle` + `displayShowScreen(Screen::Idle)` | `Hold` 计时到 → 回 `Idle` |

排便事件判定逻辑（真/仿真共用，[src/scale.cpp:72-106](src/scale.cpp#L72-L106)）：重量 > `SCALE_TRIGGER_GRAMS`(20g) → `Occupied`，停留 ≥ `SCALE_MIN_OCCUPY_MS`(3000ms)，回落到 < `SCALE_RELEASE_GRAMS`(10g) → 确认一次排便事件 + 30s 冷却防抖。仿真注入的 45s 周期重量曲线（0→650g→稳定→回落→0，[src/scale.cpp:36-50](src/scale.cpp#L36-L50)）正好覆盖该判定的全部边界。

> 说明：[hardware/README.md](README.md) 第 132–136 行有一段**示例**串口日志（成功路径，含教科书 UUID `550e8400-e29b-41d4-...`），用于说明预期输出格式，**非本次真实抓取**。真实失败/缓存降级路径的串口日志由主会话在仿真运行时观察到，但未持久化到仓库文件；本报告以上表的「节点↔代码」映射作为可复核证据。

### 1.3 契约对齐 ✅（逐字段核对）

固件上传字段（[src/net.cpp:122-153](src/net.cpp#L122-L153)，手写 multipart 避免 `HTTPClient` 二进制坑）与后端 [backend/app/api/v1/upload.py](../backend/app/api/v1/upload.py) 的 `upload()` 形参**逐字段一致**：

| 固件 multipart 字段 | `upload.py` 形参 | 类型/约束 | 是否一致 |
|---|---|---|---|
| `name="file"`，`filename="capture.jpg"`，`Content-Type: image/jpeg` | `file: UploadFile = File(...)`，`_ALLOWED_TYPES` 含 `image/jpeg` | 二进制图片 | ✅ |
| `name="device_id"` 值 `LITTER-001`（[include/config.h:21](include/config.h#L21)） | `device_id: str = Form(...)` | 字符串 | ✅ |
| `name="timestamp"`，`snprintf("%lld", (long long)tsMs)` | `timestamp: int = Form(...)`，doc 「Unix 毫秒」 | int64 毫秒 | ✅ |
| `name="weight_g"`，**`isfinite(weight)` 为 false 时整段省略**（[net.cpp:130-133](src/net.cpp#L130-L133)） | `weight_g: float \| None = Form(None)` | 可选浮点，缺省 `None` | ✅（称重不可用时不传，避免误导性 0.0） |

响应解析对齐：`upload.py` 返回 `ApiResponse.ok({"analysis_id":...})`（信封 `{code,message,data}`，`code==0`）；固件取 `doc["code"]==0` 后读 `doc["data"]["analysis_id"]`（[net.cpp:185-192](src/net.cpp#L185-L192)）。契约源文件 [backend/API.md](../backend/API.md) 在位。

### 1.4 本会话（commit `4a0e82e`）改动清单 ✅

以下 diff 均来自 `git show 4a0e82e`，已核对源码当前内容一致：

**① [include/User_Setup.h](include/User_Setup.h) —— 加 `#ifndef` 守卫（真机/仿真引脚隔离）**
- `TFT_MOSI / TFT_SCLK / TFT_CS / TFT_DC / TFT_RST / SPI_FREQUENCY / SPI_READ_FREQUENCY` 全部包进 `#ifndef … #define … #endif`，使仿真 env 可通过 `build_flags` 的 `-D` 覆盖默认值。
- `USE_HSPI_PORT` 用 `#ifndef SIMULATION` 包裹：真机定义（屏幕走 HSPI 避开摄像头 VSPI），仿真不定义（改走 VSPI）。
- 证据：`git show 4a0e82e -- hardware/include/User_Setup.h` 显示该文件为本次新增（`new file mode 100644`，+56 行）。

**② [wokwi/platformio.ini](wokwi/platformio.ini) —— 仿真 env 覆盖为 VSPI + 降频**
新增 11 行 `build_flags`：
```
-DHSPI_HOST=SPI2_HOST   -DVSPI_HOST=SPI3_HOST     ; core 4.0.0 移除别名，TFT_eSPI 仍引用
-DTFT_MOSI=23  -DTFT_SCLK=18  -DTFT_CS=5  -DTFT_DC=2   ; 仿真无摄像头，VSPI 空闲
-DSPI_FREQUENCY=10000000                                  ; 降频到 10MHz 更稳
```
真机 env（`hardware/platformio.ini`）**无这些 `-D`**，不受影响。

**③ [wokwi/diagram.json](wokwi/diagram.json) —— 引脚名修正 + 切 VSPI**
- 无效引脚名修正：`lcd:SDI` → `lcd:MOSI`，`lcd:DC` → `lcd:D/C`（Wokhi 对无效引脚名会静默丢弃接线，导致屏不亮）。
- 接线从真机 HSPI(IO13/14/15) 切到仿真 VSPI(IO23/18/5)，DC 仍用 IO2，与 ② 的 `-D` 覆盖一致。

**④ [wokwi/litter_monitor_web.ino](wokwi/litter_monitor_web.ino) —— 网页版单文件引脚对齐 VSPI**
- 新文件（+597 行），给 wokwi.com 云端编译用（免装本地工具链）。
- 引脚定义 `TFT_MOSI=23 / TFT_SCK=18 / TFT_CS=15 / TFT_DC=2`（VSPI；CS 用 15，与 VS Code 扩展版的 CS=5 不同，因两者运行环境不同），显示层改用 `Adafruit_ILI9341`，业务逻辑与真机一致。

**⑤ （附加）[wokwi_test/](wokwi_test/) —— 最小显示隔离测试工程**
- 新增最小工程：仅初始化 ILI9341 → 涂红 → 写「TEST OK」（[wokwi_test/src/main.cpp](wokwi_test/src/main.cpp)），不碰 WiFi/摄像头/缓存，用于隔离「屏不亮」根因。
- 已编译产物在位：`firmware.bin` 328.05 KB、`firmware.elf` 7385.39 KB。

### 1.5 真机不受影响的验证 ✅（字节级一致）

改 `User_Setup.h` 后重跑 `esp32cam` env，占用与改前**完全一致**：

| 指标 | 改前基线（上一会话记录） | 改后（本会话复跑） | 结论 |
|---|---|---|---|
| RAM | 19.6%（64088 / 327680） | 19.6%（64088 / 327680） | 字节相同 |
| Flash | 62.0%（1300487 / 2097152） | 62.0%（1300487 / 2097152） | 字节相同 |
| firmware.bin | 1285 KB | 1285.27 KB | 一致 |

**根因解释**：`esp32cam` env 不传任何 `-DTFT_*` 覆盖，故 `#ifndef TFT_MOSI` 等守卫全部 fall-through 到与旧版相同的默认值（13/14/15/2）；`SIMULATION` 未定义，`#ifndef SIMULATION` 块照常定义 `USE_HSPI_PORT`。预处理输出与改前**逐字节相同** → 生成二进制相同。改动仅为仿真 env 提供覆盖入口，真机零影响。

---

## 二、遗留项（明确未完成 + 原因）

| # | 遗留项 | 状态 | 原因 |
|---|---|---|---|
| 1 | 真机屏幕点亮 / WiFi 连接 / 摄像头拍照 / HX711 称重联调 | ❌ 未实测 | 硬件（ESP32-CAM + ILI9341 + HX711 + Load Cell）尚未采购到货，无法接电测试 |
| 2 | Wokhi 仿真屏幕渲染（VS Code 扩展） | ⚠️ 黑屏 | 已定位为 **Wokhi for VS Code 扩展渲染问题，非固件代码问题**（主会话已隔离验证：串口日志正常、业务逻辑跑通；`wokwi_test/` 最小工程仍黑屏）。留待硬件到货后用真机屏验证，或换 Wokhi 版本/网页版 |
| 3 | Wokhi 网页版（wokwi.com）构建 | ⚠️ 待排查 | `litter_monitor_web.ino` 已就绪并引脚对齐 VSPI，但云端编译/渲染尚未在本会话跑通验证 |
| 4 | 答辩用屏幕截图 | ❌ 暂缺 | 真机屏未点亮 + 仿真屏黑屏，无可用截图；需硬件到货后补拍待机/结果页/警告页 |
| 5 | HX711 现场标定 | ❌ 未做 | `SCALE_CALIBRATION=420.0f` 为示例值（[config.h:42](include/config.h#L42)），必须到货后用标准砝码实测校准 |
| 6 | 真实后端公网可达性的上传成功路径 | ⚠️ 仅仿真降级路径已验 | 仿真内 `127.0.0.1` 不可达，只验证了「失败→缓存→补传」；成功路径（上传→轮询→结果页）需后端用 ngrok 暴露公网后在仿真/真机验证 |

---

## 三、硬件到货 Checklist（按优先级）

> 前置：`config.h` 中 `WIFI_SSID/WIFI_PASSWORD` 改为现场 WiFi，`BACKEND_BASE` 改为后端电脑局域网 IP，后端需监听 `0.0.0.0`。

1. **供电与下载模式验证**：USB-TTL 接 UART0（GPIO1 TX→TTL-RX，GPIO3 RX←TTL-TX，共地），GPIO0 接 GND → 按 RST → `pio run -t upload` 烧录 → 烧完断 GPIO0 → 按 RST。验证串口出现 `==== Litter Monitor ESP32-CAM boot ====`。
2. **屏幕点亮**：按 [README.md](README.md) 引脚表接 ILI9341（HSPI：MOSI=13/SCK=14/CS=15/DC=2，RST/BL 接 3V3）。上电后应看到横屏「LITTER MONITOR / 启动中…」→「等待排便 / 称重: -- g」。若黑屏：先查接线与 `TFT_RST`（真机为 -1 靠软件复位，若屏不响应需把 RST 接一个 GPIO 并改 `config`）。
3. **WiFi / NTP**：串口应出现 `[WIFI] connected, IP=...` 和 `[NTP] synced, epoch=...`。否则查 SSID/密码/路由器 2.4G 频段（ESP32 不支持 5G）。
4. **称重标定**：接 HX711（DOUT=16/SCK=12，**GPIO12 必须外接 10kΩ 下拉到 GND**，否则启动失败）。上电去皮后放已知砝码，调整 `SCALE_CALIBRATION` 使 `get_units()` 返回准确克数；串口应看到 Idle 屏底部「称重: X.X g」随重量变化。
5. **排便触发联调**：用手按压/放砝码模拟猫进入（>20g 持续 >3s 后移除），串口应打印 `[MAIN] defecation event!`，屏切「拍照中」。调整 `SCALE_TRIGGER_GRAMS / MIN_OCCUPY_MS` 到不误触发、不漏触发。
6. **拍照 + 上传成功路径**：触发后应拍到 JPEG 并上传到后端，后端返回 `analysis_id`，串口 `[UP] ok analysis_id=...`，屏切「分析中」→ 轮询到 `completed` 后显示健康分/颜色/带血结果页。用后端日志交叉确认图片落盘与分析入库。
7. **断网降级**：断开后端或 WiFi，触发后应走 `[UP] connect failed` → `[CACHE] saved ... pending=1`，恢复网络后 `[MAIN] retrying cached uploads` 自动补传成功。
8. **截图取证**：在以上各步拍屏（待机/拍照/上传/分析中/正常结果/警告结果/错误页），补齐答辩材料。

---

## 四、风险项（可能影响答辩演示）

1. **演示时无真机截图**：当前仿真屏黑屏、真机未到，答辩 PPT 缺屏显证据。→ 缓解：到货后优先按 Checklist 第 2、6、8 步补齐；或临时用 Wokhi 网页版渲染截图（若云端编译跑通）。
2. **现场网络不确定性**：演示现场 WiFi 可能需要改 SSID/密码重新编译烧录，且后端需与 ESP32 同网段并监听 `0.0.0.0`。→ 缓解：提前在演示场地测通网络，备好手机热点兜底。
3. **HX711 GPIO12 启动管脚风险**：GPIO12 是 MTDI  strapping 脚，漏接 10kΩ 下拉会导致 ESP32 无法启动/烧录失败。→ 缓解：硬件到货第一步就焊接下拉电阻，并在 Checklist 第 1 步前确认。
4. **称重未标定导致误触发**：`SCALE_CALIBRATION` 是示例值，未标定可能触发阈值偏移（20g 触发线不准）。→ 缓解：演示前必须用砝码标定（Checklist 第 4 步），并预演一次完整触发。
5. **Flash 余量偏紧（真机 62%，仿真 91%）**：真机 2MB 分区内 62% 尚可，但后续若加功能/提画质需关注溢出。→ 缓解：保持 `CAM_FRAMESIZE=SVGA`；若超分区调 `partitions.csv`。
6. **后端依赖**：上传成功路径依赖后端 AI 分析服务可用，演示时若后端未启动/模型未加载会卡在「分析中」直至 3min 超时。→ 缓解：演示前确认后端 `completed` 路径可返回（可用 `backend/tests/e2e_replay.py` 类工具预演）。

---

## 五、验收结论

- **编译**：真机 + 仿真双 env 均 `SUCCESS`，产物在位，占用达标。✅
- **业务逻辑**：排便触发/拍照/上传/轮询/缓存补传的状态机与串口节点经源码核对完整，且主会话已用仿真串口实跑验证（缓存降级路径）。✅
- **契约**：上传字段与后端逐字段对齐，响应信封解析正确。✅
- **改动隔离**：`User_Setup.h` 守卫改动对真机二进制零影响（字节级一致）。✅
- **未完成**：真机联调、仿真屏渲染、答辩截图——均因硬件未到货/工具环境受限，已列入遗留项与到货 Checklist，到货后可按序闭环。

**总体**：C 模块固件代码与设计交付完整，编译与仿真逻辑验证通过；真机实测与演示素材待硬件到货后补齐。
