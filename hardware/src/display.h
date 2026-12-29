#pragma once
#include <Arduino.h>

// 屏幕显示状态机的各个画面
enum class Screen : uint8_t {
  Boot,
  Idle,
  Capturing,
  Uploading,
  Analyzing,
  ResultNormal,
  ResultWarn,
  ResultCrit,
  ErrorText,
};

// 后端返回的分析结果中，屏显关心的字段
struct AnalysisResult {
  int    healthScore = -1;   // -1 表示空
  bool   hasBlood    = false;
  bool   hasMucus    = false;
  String color;
  String shape;
  String status;            // pending/processing/completed/failed
  String errorMessage;
};

void displayInit();
void displayShowScreen(Screen s);
void displayShowResult(const AnalysisResult& r);   // 根据结果自动选 Normal/Warn/Crit
void displayShowWeight(float grams);                // 待机页底部刷新重量（不重绘整个屏幕）
void displayShowError(const String& msg);           // 红色错误页
void displayShowProgress(const String& title, const String& sub); // 上传/分析过渡页
void displayShowWifiSetup();                        // 配网模式提示页（热点 + 配网地址）
