#pragma once
#include <Arduino.h>

// 断网图片缓存（LittleFS）。格式：根目录 /c{seq}.bin，头部 16B 元数据 + JPEG
void cacheInit();
bool cacheSave(const uint8_t* jpg, size_t len, int64_t tsMs, float weight);
int  cacheCount();
// 取最旧一条的信息（不读取内容）。成功返回 true
bool cachePeekOldest(String& outPath, int64_t& outTs, float& outWeight, size_t& outLen);
// 读取某条 JPEG 到新分配的缓冲（调用方 free）。成功返回 true
bool cacheLoad(const String& path, uint8_t*& outBuf, size_t& outLen);
void cacheRemove(const String& path);
