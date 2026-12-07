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
//  真实硬件：AI-Thinker ESP32-CAM + OV2640
// ============================================================
#include "esp_camera.h"
#include "esp_heap_caps.h"

// AI-Thinker ESP32-CAM 摄像头引脚映射（固定，不可改）
#define PWDN_GPIO_NUM  32
#define RESET_GPIO_NUM -1
#define XCLK_GPIO_NUM   0
#define SIOD_GPIO_NUM  26
#define SIOC_GPIO_NUM  27
#define Y9_GPIO_NUM    35
#define Y8_GPIO_NUM    34
#define Y7_GPIO_NUM    39
#define Y6_GPIO_NUM    36
#define Y5_GPIO_NUM    21
#define Y4_GPIO_NUM    19
#define Y3_GPIO_NUM    18
#define Y2_GPIO_NUM     5
#define VSYNC_GPIO_NUM 25
#define HREF_GPIO_NUM  23
#define PCLK_GPIO_NUM  22

static bool g_camOk = false;

bool cameraInit() {
  camera_config_t config;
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
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;   // 直接输出 JPEG，省内存省传输

#if defined(BOARD_HAS_PSRAM) || defined(CONFIG_SPIRAM)
  config.frame_size = CAM_FRAMESIZE;
  config.jpeg_quality = CAM_JPEG_QUALITY;
  config.fb_count = 2;
#else
  config.frame_size = FRAMESIZE_QVGA;
  config.jpeg_quality = 12;
  config.fb_count = 1;
#endif

  pinMode(CAM_FLASH_PIN, OUTPUT);
  digitalWrite(CAM_FLASH_PIN, LOW);

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("[CAM] init failed 0x%x\n", err);
    g_camOk = false;
    return false;
  }
  g_camOk = true;
  return true;
}

bool cameraCapture(CapturedPhoto& out) {
  out.release();
  if (!g_camOk) return false;

#if CAM_USE_FLASH
  digitalWrite(CAM_FLASH_PIN, HIGH);
  delay(CAM_WARMUP_MS);
#endif

  camera_fb_t* fb = esp_camera_fb_get();
#if CAM_USE_FLASH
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
