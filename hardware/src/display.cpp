#include "display.h"
#include "config.h"
#include <TFT_eSPI.h>
// FreeSans9pt7b / FreeSansBold24pt7b 由 User_Setup.h 的 LOAD_GFXFF 经 gfxfont.h 自动加载，无需手动 include

// 编译期护栏：确认 TFT_eSPI 库源码确实拿到了项目 include/User_Setup.h。
// 之前库源码命中了库目录自带的默认 setup（DC=0, RST=2），导致真机白屏。
static_assert(TFT_MOSI == 13 && TFT_SCLK == 14 && TFT_CS == 15 && TFT_DC == 2 && TFT_RST == -1,
              "TFT_eSPI is not using the project User_Setup.h (check platformio.ini -include)");

static TFT_eSPI tft = TFT_eSPI();
static Screen g_lastScreen = Screen::Boot;

// 颜色
#define COL_BG_NORMAL  0x18C3   // 深绿底
#define COL_BG_WARN    0xFD20   // 橙底
#define COL_BG_CRIT    0xF800   // 红底
#define COL_BG_DARK    0x0000
#define COL_TEXT       0xFFFF

void displayInit() {
  Serial.println(F("[DISP] init begin"));
  Serial.printf("[DISP] pins MOSI=%d SCLK=%d CS=%d DC=%d RST=%d MISO=%d\n",
                TFT_MOSI, TFT_SCLK, TFT_CS, TFT_DC, TFT_RST, TFT_MISO);
  tft.init();
  // 读 LCD ID（RDDID=0x04）：TFT_eSPI 2.5.x 无 readID()，改用 readcommand32。
  // 注意：本模块只接了 8 根线，SDO/MISO 悬空 -> 读回 0/0xFFFF 是正常现象，
  // 不能据此判断 SPI 写失败（显示是否正常以接着的红屏自检为准）。
  uint32_t lcdId32 = tft.readcommand32(0x04);
  uint16_t lcdId = (uint16_t)(lcdId32 >> 8);
  Serial.printf("[DISP] init done w=%d h=%d rot=%d LCD_ID_readback=0x%04X (raw=0x%08X; MISO unconnected -> 0 is expected)\n",
                tft.width(), tft.height(), tft.getRotation(), lcdId, (unsigned)lcdId32);
  tft.setRotation(1);          // 横屏 320x240
  // 自检：先填红停留 400ms，肉眼能看到红色即证明 SPI 通信正常；再清屏
  Serial.println(F("[DISP] self-test: fill RED (look at screen)"));
  tft.fillScreen(TFT_RED);
  delay(400);
  Serial.println(F("[DISP] self-test: fill BLACK"));
  tft.fillScreen(TFT_BLACK);
  tft.setTextDatum(MC_DATUM);  // 居中
  Serial.println(F("[DISP] ready"));
}

static void drawHeader(const String& title) {
  tft.fillRect(0, 0, 320, 30, 0x18C3);
  tft.setTextColor(TFT_WHITE, 0x18C3);
  tft.setFreeFont(&FreeSans9pt7b);
  tft.drawString(title, 160, 15);
  tft.setFreeFont(nullptr);
}

void displayShowScreen(Screen s) {
  g_lastScreen = s;
  tft.fillScreen(TFT_BLACK);
  tft.setTextColor(TFT_WHITE, TFT_BLACK);
  tft.setFreeFont(nullptr);

  switch (s) {
    case Screen::Boot:
      drawHeader("LITTER MONITOR");
      tft.setTextSize(2);
      tft.drawString("BOOTING...", 160, 120);
      break;
    case Screen::Idle:
      drawHeader("LITTER MONITOR - IDLE");
      tft.setTextSize(2);
      tft.drawString("WAITING...", 160, 110);
      tft.setTextSize(1);
      tft.drawString("Weight: -- g", 160, 150);
      break;
    case Screen::Capturing:
      drawHeader("CAPTURING");
      tft.setTextSize(2);
      tft.drawString("TAKING PHOTO...", 160, 120);
      break;
    case Screen::Uploading:
      drawHeader("UPLOADING");
      tft.setTextSize(2);
      tft.drawString("UPLOADING...", 160, 120);
      break;
    case Screen::Analyzing:
      drawHeader("ANALYZING");
      tft.setTextSize(2);
      tft.drawString("AI ANALYZING...", 160, 110);
      tft.setTextSize(1);
      tft.drawString("PLEASE WAIT", 160, 145);
      break;
    default:
      break;
  }
}

void displayShowProgress(const String& title, const String& sub) {
  tft.fillScreen(TFT_BLACK);
  drawHeader(title);
  tft.setTextColor(TFT_WHITE, TFT_BLACK);
  tft.setTextSize(2);
  tft.drawString(sub, 160, 120);
}

// 配网模式提示页：屏幕字体仅含 ASCII 字形，故沿用现有英文提示（中文见串口/手机页面）
void displayShowWifiSetup() {
  tft.fillScreen(TFT_BLACK);
  drawHeader("WIFI SETUP MODE");
  tft.setTextColor(TFT_WHITE, TFT_BLACK);
  tft.setTextSize(2);
  tft.drawString("Poopaw-Setup", 160, 78);
  tft.setTextSize(1);
  tft.drawString("Connect to this open WiFi hotspot", 160, 112);
  tft.drawString("then open in your phone browser:", 160, 130);
  tft.setTextSize(2);
  tft.drawString("192.168.4.1", 160, 168);
  tft.setTextSize(1);
  tft.drawString("Scan / choose WiFi / enter password / save", 160, 205);
}

void displayShowError(const String& msg) {
  g_lastScreen = Screen::ErrorText;
  tft.fillScreen(TFT_RED);
  tft.setTextColor(TFT_WHITE, TFT_RED);
  tft.setFreeFont(&FreeSans9pt7b);
  tft.drawString("ERROR", 160, 30);
  tft.setFreeFont(nullptr);
  tft.setTextSize(1);
  // 自动换行简易处理
  tft.setTextDatum(TL_DATUM);
  tft.drawString(msg, 10, 70);
  tft.setTextDatum(MC_DATUM);
}

void displayShowWeight(float grams) {
  if (g_lastScreen != Screen::Idle) return;
  // 仅刷新底部重量行
  tft.fillRect(0, 140, 320, 30, TFT_BLACK);
  tft.setTextColor(TFT_WHITE, TFT_BLACK);
  tft.setTextSize(1);
  char buf[32];
  snprintf(buf, sizeof(buf), "Weight: %.1f g", grams);
  tft.drawString(buf, 160, 155);
}

static void drawScorePage(uint16_t bg, const String& title, const String& scoreStr,
                          const String& line1, const String& line2) {
  tft.fillScreen(bg);
  tft.setTextColor(TFT_WHITE, bg);
  tft.setFreeFont(&FreeSans9pt7b);
  tft.drawString(title, 160, 25);
  // 大分数
  tft.setFreeFont(&FreeSansBold24pt7b);
  tft.drawString(scoreStr, 160, 95);
  tft.setFreeFont(&FreeSans9pt7b);
  tft.drawString(line1, 160, 150);
  tft.drawString(line2, 160, 175);
  tft.setFreeFont(nullptr);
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
    if (r.hasMucus) line2 = "Mucus detected";
    else line2 = String("Score ") + scoreStr;
    drawScorePage(COL_BG_WARN, "HEALTH NOTICE", scoreStr, line1, line2);
  } else {
    g_lastScreen = Screen::ResultNormal;
    line1 = "Score " + scoreStr;
    line2 = r.color.length() ? ("Color:" + r.color + " Shape:" + r.shape) : "Normal";
    drawScorePage(COL_BG_NORMAL, "ANALYSIS DONE", scoreStr, line1, line2);
  }
}
