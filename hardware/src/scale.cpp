#include "scale.h"
#include "config.h"

#ifndef SIMULATION
#include <HX711.h>
static HX711 g_scale;
static bool  g_ready = false;
#endif

// ===== 排便事件检测状态机（真实/仿真共用，仿真即用于验证此逻辑） =====
enum class ScaleState : uint8_t { Empty, Occupied, Cooling };
static ScaleState g_state = ScaleState::Empty;
static float   g_peak         = 0;      // 本次占用峰值
static uint32_t g_occupyStart = 0;      // 占用起始时刻
static uint32_t g_cooldownUntil = 0;

void scaleInit() {
#ifdef SIMULATION
  Serial.println("[SCALE] simulation mode: weight curve injected");
  g_state = ScaleState::Empty;
  g_peak = 0;
#else
  g_scale.begin(HX711_DOUT_PIN, HX711_SCK_PIN, SCALE_GAIN);
  if (!g_scale.is_ready()) {
    uint32_t t = millis();
    while (!g_scale.is_ready() && millis() - t < 3000) delay(10);
  }
  g_scale.set_scale(SCALE_CALIBRATION);
  g_scale.tare(SCALE_TARE_SAMPLES);   // 上电去皮
  g_ready = g_scale.is_ready();
  g_state = ScaleState::Empty;
#endif
}

float scaleReadGrams() {
#ifdef SIMULATION
  // 模拟一条「猫进入→停留→离开」的重量曲线，周期 45s，用来跑通事件触发
  static uint32_t simBoot = 0;
  static bool simInit = false;
  if (!simInit) { simBoot = millis(); simInit = true; }
  uint32_t t = (millis() - simBoot) / 1000;
  uint32_t p = t % 45;
  float w;
  if      (p < 12) w = 0;
  else if (p < 17) w = (p - 12) * 130.0f;       // 0 → 650g（突增，跨过 20g 触发线）
  else if (p < 27) w = 650.0f;                  // 稳定停留 > MIN_OCCUPY_MS
  else if (p < 32) w = 650.0f - (p - 27)*130.0f;// 650 → 0（回落，跨过 RELEASE 线 → 触发事件）
  else             w = 0;
  if (w > 0) w += (float)((millis() % 7) - 3);  // 微小噪声
  return w;
#else
  if (!g_ready) {
    if (g_scale.is_ready()) g_ready = true;
    else return NAN;
  }
  float v = g_scale.get_units(3);
  if (isnan(v) || v < -5000 || v > 50000) { g_ready = false; return NAN; }
  return v;
#endif
}

bool scaleIsCoolingDown() {
  return g_state == ScaleState::Cooling && (int32_t)(millis() - g_cooldownUntil) < 0;
}

void scaleReset() {
  g_state = ScaleState::Empty;
  g_peak = 0;
}

// 检测「重量突增 → 停留 → 回落」：增量 > TRIGGER，停留 >= MIN_OCCUPY_MS，回落到 RELEASE 内
bool scaleCheckEvent(float grams) {
  uint32_t now = millis();

  if (g_state == ScaleState::Cooling) {
    if ((int32_t)(now - g_cooldownUntil) >= 0) g_state = ScaleState::Empty;
    return false;
  }
  if (isnan(grams)) return false;

  switch (g_state) {
    case ScaleState::Empty:
      if (grams > SCALE_TRIGGER_GRAMS) {
        g_state = ScaleState::Occupied;
        g_peak = grams;
        g_occupyStart = now;
      }
      break;

    case ScaleState::Occupied: {
      if (grams > g_peak) g_peak = grams;
      if (grams < SCALE_RELEASE_GRAMS) {        // 回落判定
        uint32_t dwell = now - g_occupyStart;
        g_state = ScaleState::Cooling;
        g_cooldownUntil = now + SCALE_DEBOUNCE_MS;
        bool confirmed = (dwell >= SCALE_MIN_OCCUPY_MS && g_peak > SCALE_TRIGGER_GRAMS);
        g_peak = 0;
        if (confirmed) return true;             // 确认一次排便事件
      }
      break;
    }
    default:
      break;
  }
  return false;
}
