#pragma once
#include <Arduino.h>
#include "display.h"

bool wifiConnect();                 // 阻塞连接，超时返回 false
bool wifiConnected();
void wifiEnsure();                  // 断线则重连（非阻塞，loop 中调用）

void ntpSync();                     // 启动期阻塞同步；超时后后台由 ntpRetry 继续
void ntpRetry();                    // 未同步时每 30s 重试一次（非阻塞）
bool timeSynced();
int64_t nowMillis();                // Unix 毫秒；未同步返回 0

// 上传结果：NET_ERR → 缓存补传；BUS_ERR → 后端返回 code!=0（不缓存，避免重复）
enum UploadResult { UP_OK, UP_NET_ERR, UP_BUS_ERR };
UploadResult uploadPhoto(const uint8_t* jpg, size_t len, int64_t tsMs, float weight,
                         String& outAnalysisId, int& outCode, String& outMsg);

enum PollResult { POLL_PENDING, POLL_COMPLETED, POLL_FAILED, POLL_NET_ERR, POLL_BUS_ERR };
PollResult pollAnalysis(const String& analysisId, AnalysisResult& out);
