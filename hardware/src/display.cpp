#include "display.h"
#include "config.h"
#include <TFT_eSPI.h>
// FreeSans9pt7b / FreeSansBold24pt7b 由 User_Setup.h 的 LOAD_GFXFF 经 gfxfont.h 自动加载，无需手动 include

static TFT_eSPI tft = TFT_eSPI();
static Screen g_lastScreen = Screen::Boot;

// 颜色
#define COL_BG_NORMAL  0x18C3   // 深绿底
#define COL_BG_WARN    0xFD20   // 橙底
#define COL_BG_CRIT    0xF800   // 红底
#define COL_BG_DARK    0x0000
#define COL_TEXT       0xFFFF

void displayInit() {
  tft.init();
  tft.setRotation(1);          // 横屏 320x240
  tft.fillScreen(TFT_BLACK);
  tft.setTextDatum(MC_DATUM);  // 居中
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
