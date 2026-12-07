#pragma once
#include <Arduino.h>

struct CapturedPhoto {
  uint8_t* data = nullptr;   // 堆上的 JPEG 拷贝（PSRAM 优先），使用后必须 release
  size_t   len  = 0;
  void release();
};

bool cameraInit();
bool cameraCapture(CapturedPhoto& out);
