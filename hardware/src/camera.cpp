#include "camera.h"
#include "config.h"

// ===== 共用：释放拍到的堆缓冲（真实/仿真一致） =====
void CapturedPhoto::release() {
  if (data) { free(data); data = nullptr; }
  len = 0;
}

#ifdef SIMULATION
// ============================================================
//  仿真模式（Wokwi）：无摄像头外设，用内置假 JPEG 代替实拍
// ============================================================
#include "sim_fake_jpeg.h"

bool cameraInit() {
  Serial.println("[CAM] simulation mode: fake JPEG enabled");
  return true;
}

bool cameraCapture(CapturedPhoto& out) {
  out.release();
  uint8_t* buf = (uint8_t*)malloc(SIM_FAKE_JPEG_LEN);
  if (!buf) { Serial.println("[CAM] sim oom"); return false; }
  memcpy(buf, SIM_FAKE_JPEG, SIM_FAKE_JPEG_LEN);
  out.data = buf;
  out.len  = SIM_FAKE_JPEG_LEN;
  Serial.printf("[CAM] sim captured %u bytes\n", (unsigned)out.len);
  return true;
}

#else
// ============================================================
//  真实硬件：ESP32-WROVER-DEV V1.6 CAM 板（4MB PSRAM）+ OV5640
//  ⚠ 这块板的摄像头座不是 AI-Thinker ESP32-CAM 的引脚顺序！
//  板载座子与 WROVER-KIT / Freenove ESP32-WROVER CAM 同序，对应
//  arduino-esp32 camera_pins.h 的 CAMERA_MODEL_WROVER_KIT：
//    XCLK=21, D0..D7 = 4,5,18,19,36,39,34,35, PWDN/RESET 未接 GPIO。
//  旧配置（XCLK=0、PWDN=32、D0=5）是 AI-Thinker 的：在这块板上 XCLK
//  根本没送到摄像头 -> SCCB 无 ACK、esp_camera_init 返回 0x106。
// ============================================================
#include "esp_camera.h"
#include "esp_heap_caps.h"
#include <Wire.h>

// ESP32-WROVER-DEV V1.6 CAM（WROVER-KIT / Freenove 同序）摄像头引脚
#define PWDN_GPIO_NUM  -1   // 本板摄像头座未接 PWDN
#define RESET_GPIO_NUM -1   // 本板摄像头座未接 RESET（上电即工作）
#define XCLK_GPIO_NUM  21
#define SIOD_GPIO_NUM  26
#define SIOC_GPIO_NUM  27
#define Y9_GPIO_NUM    35
#define Y8_GPIO_NUM    34
#define Y7_GPIO_NUM    39
#define Y6_GPIO_NUM    36
#define Y5_GPIO_NUM    19
#define Y4_GPIO_NUM    18
#define Y3_GPIO_NUM     5
#define Y2_GPIO_NUM     4
#define VSYNC_GPIO_NUM 25
#define HREF_GPIO_NUM  23
#define PCLK_GPIO_NUM  22

#define CAM_XCLK_HZ 10000000
// init 成功后抓一帧做开机自检：只打印尺寸/字节数/JPEG SOI，并立即归还缓冲。
// 设为 0 可关闭（不影响正常流程）。
#ifndef CAM_BOOT_SELF_TEST
#define CAM_BOOT_SELF_TEST 1
#endif

// ---------------- 诊断辅助（不影响功能，仅打印信息） ----------------
static void camDumpPins() {
  Serial.println(F("[CAM] === pin config ==="));
  Serial.printf("  XCLK=%d  PCLK=%d  VSYNC=%d  HREF=%d\n",
                XCLK_GPIO_NUM, PCLK_GPIO_NUM, VSYNC_GPIO_NUM, HREF_GPIO_NUM);
  Serial.printf("  SIOD=%d  SIOC=%d  PWDN=%d  RESET=%d\n",
                SIOD_GPIO_NUM, SIOC_GPIO_NUM, PWDN_GPIO_NUM, RESET_GPIO_NUM);
  Serial.printf("  Y2..Y9 = %d %d %d %d %d %d %d %d\n",
                Y2_GPIO_NUM, Y3_GPIO_NUM, Y4_GPIO_NUM, Y5_GPIO_NUM,
                Y6_GPIO_NUM, Y7_GPIO_NUM, Y8_GPIO_NUM, Y9_GPIO_NUM);
  Serial.printf("  xclk_freq_hz = %d  pixel_format = JPEG\n", CAM_XCLK_HZ);
}

// 诊断：在 esp_camera_init 之前手动唤醒摄像头硬件并扫 I2C。
// 用独立的 ledc channel（避免和驱动的 channel0 冲突），扫描结束后 detach
// 并释放 Wire，让驱动后续自行配置 XCLK。
static void camHwProbe() {
  Serial.println(F("[CAM] === HW probe (before driver init) ==="));

  // 本板 PWDN/RESET 未接 GPIO（-1），没有可驱动的引脚。

  // 1) 手动启动 XCLK 10MHz（诊断用 channel1，与驱动的 channel0 隔离）
  //    Arduino-ESP32 core 4.0.0 的 LEDC 时钟源 80MHz：10MHz 最多 3bit 分辨率。
  //    之前用 LEDC_TIMER_8_BIT，需要 80M/(10M*256)=0.031 的分频 -> 必然失败，
  //    XCLK 没跑起来，后面的 I2C 扫描结果无效。
  //    这里 2bit（分频=2），duty=2/4 = 50%。必须检查返回值，失败就不能扫。
  bool xclkOk = ledcAttachChannel(XCLK_GPIO_NUM, CAM_XCLK_HZ, LEDC_TIMER_2_BIT, LEDC_CHANNEL_1);
  if (!xclkOk) {
    Serial.println(F("[CAM] XCLK LEDC attach FAILED -> probe skipped (I2C scan would be invalid)"));
    return;
  }
  ledcWriteChannel(LEDC_CHANNEL_1, 2);  // 2/4 = 50% 占空比
  delay(50);  // 等摄像头时钟稳定
  Serial.printf("[CAM] XCLK(GPIO%d) ON: LEDC 10MHz 2-bit duty=2/4, ledcReadFreq=%u Hz\n",
                XCLK_GPIO_NUM, (unsigned)ledcReadFreq(XCLK_GPIO_NUM));

  // 2) I2C 扫描（此时 XCLK 在跑）。OV2640 地址 0x30，OV5640 地址 0x3C。
  bool wireOk = Wire.begin(SIOD_GPIO_NUM, SIOC_GPIO_NUM);
  Serial.printf("[CAM] I2C scan (XCLK running, Wire.begin=%d) ...\n", wireOk ? 1 : 0);
  int found = 0;
  for (uint8_t addr = 1; addr < 127; addr++) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) {
      Serial.printf("[CAM]   I2C ACK at 0x%02X  (OV2640=0x30  OV5640=0x3C)\n", addr);
      found++;
    }
  }
  if (found == 0) Serial.println(F("[CAM]   no I2C device ACK (XCLK running) -> likely ribbon/power/sensor"));
  Serial.println(F("[CAM] I2C scan (probe) done"));

  // 3) 释放 I2C 和诊断 XCLK，让 esp_camera_init 自己重新配置
  Wire.end();
  ledcWriteChannel(LEDC_CHANNEL_1, 0);
  ledcDetach(XCLK_GPIO_NUM);
  delay(5);
  Serial.println(F("[CAM] probe Wire/XCLK released, handing off to driver"));
}

static bool g_camOk = false;

bool cameraInit() {
  // 必须零初始化：结构体里还有 fb_location / grab_mode / sccb_i2c_port /
  // jpeg_buffer_size 等字段，旧代码留成栈上随机值。
  camera_config_t config = {};
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer   = LEDC_TIMER_0;
  config.pin_d0 = Y2_GPIO_NUM;
  config.pin_d1 = Y3_GPIO_NUM;
  config.pin_d2 = Y4_GPIO_NUM;
  config.pin_d3 = Y5_GPIO_NUM;
  config.pin_d4 = Y6_GPIO_NUM;
  config.pin_d5 = Y7_GPIO_NUM;
  config.pin_d6 = Y8_GPIO_NUM;
  config.pin_d7 = Y9_GPIO_NUM;
  config.pin_xclk  = XCLK_GPIO_NUM;
  config.pin_pclk  = PCLK_GPIO_NUM;
  config.pin_vsync = VSYNC_GPIO_NUM;
  config.pin_href  = HREF_GPIO_NUM;
  config.pin_sccb_sda = SIOD_GPIO_NUM;
  config.pin_sccb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn  = PWDN_GPIO_NUM;
  config.pin_reset = RESET_GPIO_NUM;
  config.xclk_freq_hz = CAM_XCLK_HZ;
  config.pixel_format = PIXFORMAT_JPEG;   // 直接输出 JPEG，省内存省传输
  config.fb_location  = CAMERA_FB_IN_PSRAM;
  config.grab_mode    = CAMERA_GRAB_WHEN_EMPTY;
  config.sccb_i2c_port = 0;               // 仅 pin_sccb_sda==-1 时使用
  config.jpeg_buffer_size = 0;            // 0 = 驱动默认

#if defined(BOARD_HAS_PSRAM) || defined(CONFIG_SPIRAM)
  config.frame_size = CAM_FRAMESIZE;
  config.jpeg_quality = CAM_JPEG_QUALITY;
  config.fb_count = 2;
#else
  config.frame_size = FRAMESIZE_QVGA;
  config.jpeg_quality = 12;
  config.fb_count = 1;
#endif

  // WROVER-DEV 没有 AI-Thinker 的 GPIO4 白光补光灯：这块板的 GPIO4 是
  // 摄像头数据线 D0，绝不能 pinMode 成输出去驱动（会与传感器输出打架）。
#if CAM_USE_FLASH && (CAM_FLASH_PIN >= 0)
  pinMode(CAM_FLASH_PIN, OUTPUT);
  digitalWrite(CAM_FLASH_PIN, LOW);
#endif

  camDumpPins();
  camHwProbe();
  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    // 不再在失败后扫描：驱动退出时已停掉 XCLK，此时扫描只会得到假阴性。
    // 上面 camHwProbe 的扫描是在 XCLK 真正运行时做的。
    Serial.printf("[CAM] init failed 0x%x (%s)\n", err, esp_err_to_name(err));
    g_camOk = false;
    return false;
  }
  g_camOk = true;
  sensor_t* s = esp_camera_sensor_get();
  Serial.printf("[CAM] init OK, sensor PID=0x%04X (OV5640=0x5640), framesize_enum=%d\n",
                s ? (unsigned)s->id.PID : 0, s ? (int)s->status.framesize : -1);
#if CAM_BOOT_SELF_TEST
  Serial.println(F("[CAM] self-test: grabbing one frame ..."));
  camera_fb_t* fb = esp_camera_fb_get();
  if (!fb) {
    Serial.println(F("[CAM] self-test: frame grab FAILED (timeout)"));
  } else {
    Serial.printf("[CAM] self-test: frame OK %ux%u, %u bytes, JPEG SOI=%02X%02X\n",
                  fb->width, fb->height, (unsigned)fb->len,
                  fb->len > 1 ? fb->buf[0] : 0, fb->len > 1 ? fb->buf[1] : 0);
    esp_camera_fb_return(fb);
  }
#endif
  return true;
}

bool cameraCapture(CapturedPhoto& out) {
  out.release();
  if (!g_camOk) return false;

#if CAM_USE_FLASH && (CAM_FLASH_PIN >= 0)
  digitalWrite(CAM_FLASH_PIN, HIGH);
  delay(CAM_WARMUP_MS);
#endif

  camera_fb_t* fb = esp_camera_fb_get();
#if CAM_USE_FLASH && (CAM_FLASH_PIN >= 0)
  digitalWrite(CAM_FLASH_PIN, LOW);
#endif
  if (!fb) {
    Serial.println("[CAM] fb_get failed");
    return false;
  }
  if (fb->len == 0) {
    esp_camera_fb_return(fb);
    Serial.println("[CAM] empty frame");
    return false;
  }
  // 拷贝到堆（优先 PSRAM），归还 fb 给相机驱动，避免长时间占用
  uint8_t* buf = (uint8_t*)heap_caps_malloc(fb->len, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
  if (!buf) buf = (uint8_t*)malloc(fb->len);
  if (!buf) {
    esp_camera_fb_return(fb);
    Serial.println("[CAM] oom copy");
    return false;
  }
  memcpy(buf, fb->buf, fb->len);
  esp_camera_fb_return(fb);

  out.data = buf;
  out.len  = fb->len;
  return true;
}

#endif // SIMULATION
