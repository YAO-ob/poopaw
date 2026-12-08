// 最小化显示测试：只初始化屏幕 + 涂红 + 写文字，不碰 WiFi/摄像头/缓存
#include <Arduino.h>
#include <TFT_eSPI.h>

static TFT_eSPI tft = TFT_eSPI();

void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.println("\n=== DISPLAY TEST START ===");

  tft.init();
  Serial.println("[TEST] tft.init() done");

  tft.setRotation(1);
  Serial.println("[TEST] setRotation done");

  tft.fillScreen(TFT_RED);
  Serial.println("[TEST] fillScreen(RED) done");

  tft.setTextColor(TFT_WHITE, TFT_RED);
  tft.setTextSize(3);
  tft.drawString("TEST OK", 160, 120);
  Serial.println("[TEST] drawString done");

  Serial.println("=== DISPLAY TEST END — 屏幕应为红底白字 TEST OK ===");
}

void loop() {
  delay(1000);
}
