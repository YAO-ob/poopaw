#include "cache.h"
#include "config.h"
#include <LittleFS.h>

struct CacheHeader {
  int64_t  ts;       // Unix 毫秒
  float    weight;
  uint32_t len;      // JPEG 字节数
};
static_assert(sizeof(CacheHeader) == 16, "CacheHeader must be 16 bytes");

static bool g_fsOk = false;

void cacheInit() {
  g_fsOk = LittleFS.begin(true);  // true=失败时格式化
  Serial.printf("[CACHE] LittleFS %s, %u bytes free\n",
                g_fsOk ? "ok" : "FAIL", (unsigned)LittleFS.totalBytes());
}

static uint32_t nextSeq() {
  File f = LittleFS.open("/seq", "r");
  uint32_t seq = 1;
  if (f) {
    seq = f.parseInt();
    f.close();
    if (seq == 0) seq = 1;
  }
  File w = LittleFS.open("/seq", "w");
  if (w) { w.print(seq + 1); w.close(); }
  return seq;
}

int cacheCount() {
  if (!g_fsOk) return 0;
  int n = 0;
  File root = LittleFS.open("/");
  if (!root) return 0;
  File f;
  while ((f = root.openNextFile())) {
    String name = f.name();
    f.close();
    if (name.startsWith("/c") && name.endsWith(".bin")) n++;
  }
  root.close();
  return n;
}

bool cachePeekOldest(String& outPath, int64_t& outTs, float& outWeight, size_t& outLen) {
  if (!g_fsOk) return false;
  String oldest;
  uint32_t oldestSeq = 0xFFFFFFFF;
  File root = LittleFS.open("/");
  if (!root) return false;
  File f;
  while ((f = root.openNextFile())) {
    String name = f.name();
    f.close();
    if (name.startsWith("/c") && name.endsWith(".bin")) {
      uint32_t seq = name.substring(2, name.length() - 4).toInt();
      if (seq < oldestSeq) { oldestSeq = seq; oldest = name; }
    }
  }
  root.close();
  if (oldest.length() == 0) return false;
  outPath = oldest;

  File rf = LittleFS.open(oldest, "r");
  if (!rf) return false;
  CacheHeader h;
  if (rf.read((uint8_t*)&h, sizeof(h)) != sizeof(h)) { rf.close(); return false; }
  rf.close();
  outTs = h.ts;
  outWeight = h.weight;
  outLen = h.len;
  return true;
}

bool cacheLoad(const String& path, uint8_t*& outBuf, size_t& outLen) {
  outBuf = nullptr; outLen = 0;
  if (!g_fsOk) return false;
  File rf = LittleFS.open(path, "r");
  if (!rf) return false;
  CacheHeader h;
  if (rf.read((uint8_t*)&h, sizeof(h)) != sizeof(h)) { rf.close(); return false; }
  if (h.len == 0 || h.len > 2 * 1024 * 1024) { rf.close(); return false; }
  uint8_t* buf = (uint8_t*)malloc(h.len);
  if (!buf) { rf.close(); return false; }
  size_t got = rf.read(buf, h.len);
  rf.close();
  if (got != h.len) { free(buf); return false; }
  outBuf = buf; outLen = h.len;
  return true;
}

void cacheRemove(const String& path) {
  if (g_fsOk) LittleFS.remove(path);
}

bool cacheSave(const uint8_t* jpg, size_t len, int64_t tsMs, float weight) {
  if (!g_fsOk) return false;
  // 满则丢弃最旧
  while (cacheCount() >= CACHE_MAX_FILES) {
    String p; int64_t t; float w; size_t l;
    if (!cachePeekOldest(p, t, w, l)) break;
    cacheRemove(p);
    Serial.printf("[CACHE] full, dropped oldest %s\n", p.c_str());
  }
  uint32_t seq = nextSeq();
  char path[32];
  snprintf(path, sizeof(path), "/c%u.bin", seq);
  File wf = LittleFS.open(path, "w");
  if (!wf) { Serial.println("[CACHE] open write failed"); return false; }
  CacheHeader h; h.ts = tsMs; h.weight = weight; h.len = len;
  bool ok = wf.write((const uint8_t*)&h, sizeof(h)) == sizeof(h)
         && wf.write(jpg, len) == len;
  wf.close();
  Serial.printf("[CACHE] saved %s (%u bytes), pending=%d\n", path, (unsigned)len, cacheCount());
  return ok;
}
