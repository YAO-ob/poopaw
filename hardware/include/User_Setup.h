// =====================================================================
//  TFT_eSPI 用户配置 —— ILI9341 (240x320) + ESP32-CAM
//  真机与 Wokwi 仿真共用此文件（两个 env 的 include_dir 都指向这里）。
//
//  关键：摄像头已占用 VSPI（IO18/19/23），屏幕必须走 HSPI（IO13/14/15），
//        否则与摄像头引脚冲突，导致初始化失败。
// =====================================================================
#pragma once

#define ILI9341_DRIVER
#define TFT_WIDTH  240
#define TFT_HEIGHT 320

// ---- 引脚 ----
// 真机：摄像头占 VSPI(18/19/23)，屏幕必须走 HSPI(13/14/15)，故默认值如下。
// 仿真：无真实摄像头，VSPI 空闲，由 wokwi/platformio.ini 的 -D 覆盖为 VSPI 默认脚
//       （Wokhi 官方示例均用 VSPI，HSPI 在 Wokhi 中显示不正常）。
#ifndef TFT_MOSI
#define TFT_MOSI 13
#endif
#ifndef TFT_SCLK
#define TFT_SCLK 14
#endif
#ifndef TFT_CS
#define TFT_CS   15
#endif
#ifndef TFT_DC
#define TFT_DC   2
#endif
#ifndef TFT_RST
#define TFT_RST  -1      // 真机 RST 接 EN/3V3 不占 GPIO，靠软件复位
#endif
#define TFT_MISO -1      // 屏幕只读不写，MISO 不接（GPIO19 被摄像头 VSPI 占用）

#ifndef SIMULATION
#define USE_HSPI_PORT    // 真机：屏幕走 HSPI(IO13/14/15)，避开摄像头的 VSPI(IO18/19/23)
#endif

// 背光接 3V3（常亮），不占 GPIO；如要 GPIO 控光可改为对应引脚
// #define TFT_BL   -1

#ifndef SPI_FREQUENCY
#define SPI_FREQUENCY       40000000
#endif
#ifndef SPI_READ_FREQUENCY
#define SPI_READ_FREQUENCY  20000000
#endif

// ---- 字体（display.cpp 用 FreeSansBold24pt7b / FreeSans9pt7b，在 cpp 里直接 include）----
#define LOAD_GLCD
#define LOAD_FONT2
#define LOAD_FONT4
#define LOAD_GFXFF   // 启用 Adafruit GFXFF 字体支持（定义 GFXfont/GFXglyph 类型 + setFreeFont 重载）

// 不需要触摸
// #define TOUCH_CS ...
