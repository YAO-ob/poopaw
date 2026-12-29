#pragma once
#include <Arduino.h>

// 初始化 HX711 并上电去皮（空秤归零）
void scaleInit();

// 读取一次平滑后的重量（克）。无秤/异常返回 NaN
float scaleReadGrams();

// 排便事件检测状态机：应在 loop 中以固定间隔调用（约 SCALE_SAMPLE_INTERVAL_MS）
// 返回 true 表示检测到一次完整的「突增→停留→回落」排便事件
bool scaleCheckEvent(float currentGrams);

// 事件冷却是否结束（冷却期内 checkEvent 恒返回 false）
bool scaleIsCoolingDown();

// 重置状态机（手动取消当前占用）
void scaleReset();

// 返回最近一次确认事件的峰值重量（克），用于记录/上传
float scaleGetEventPeak();
