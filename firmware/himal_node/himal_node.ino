// Himal Siren river node: ESP32 + SX1276 LoRa + waterproof ultrasonic level sensor + siren relay.
//
// STATUS: written but NOT compiled or run on hardware (no toolchain on the build machine).
// The surge model in model_data.h was trained on SYNTHETIC data (see results/edge_metrics.json).
//
// Loop, every kSampleMinutes (15 min):
//   1. Read stage: median of 5 ultrasonic pings, stage = mount height - distance to water.
//   2. Push into a 24 h ring buffer kept in RTC memory (survives deep sleep).
//   3. Build the model input: last kWindow readings as deviation from the 24 h median, plus a
//      missing-reading flag per step (same preprocessing as edge/train_edge.py::windows).
//   4. Run the int8 model with TensorFlow Lite Micro, get surge probability p.
//   5. Send a LoRa packet {node, seq, stage_mm, p, battery, flags}; wait briefly for the
//      gateway ACK (which can carry the network-wide alert level).
//   6. Siren: in mesh mode follow the network level; if the gateway is unreachable for
//      kMaxMissedAcks packets, go LOCAL-ONLY (alert engine mode C) and sound the siren on
//      the node's own p >= kLocalEvacuate for two consecutive samples.
//   7. Deep sleep until the next sample, unless at WATCH or above (stay awake to relay).

#include <Arduino.h>
#include <SPI.h>
#include <LoRa.h>
#include <TensorFlowLite_ESP32.h>
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "tensorflow/lite/schema/schema_generated.h"
#include "model_data.h"

// ---------------- configuration ----------------
constexpr uint8_t kNodeId = 1;
constexpr long kLoraFreqHz = 865000000;  // placeholder: use the band your regulator allows (to verify)
constexpr float kMountHeightM = 6.0f;     // sensor height above the riverbed reference
constexpr float kLocalEvacuate = 0.85f;   // mode C threshold (matches alert engine edge_evacuate)
constexpr float kWatch = 0.30f;
constexpr int kMaxMissedAcks = 3;
constexpr int kTensorArenaSize = 16 * 1024;  // generous: the model needs a few KB (see edge_metrics.json)

// pins (TTGO LoRa32 v1 style)
constexpr int PIN_LORA_SCK = 5, PIN_LORA_MISO = 19, PIN_LORA_MOSI = 27, PIN_LORA_SS = 18;
constexpr int PIN_LORA_RST = 14, PIN_LORA_DIO0 = 26;
constexpr int PIN_TRIG = 13, PIN_ECHO = 12, PIN_SIREN = 25, PIN_VBAT = 35;

// ---------------- state kept across deep sleep ----------------
RTC_DATA_ATTR float rtc_stage[kBaselineSteps];
RTC_DATA_ATTR uint8_t rtc_missing[kBaselineSteps];
RTC_DATA_ATTR int rtc_head = 0;
RTC_DATA_ATTR int rtc_count = 0;
RTC_DATA_ATTR uint16_t rtc_seq = 0;
RTC_DATA_ATTR int rtc_missed_acks = 0;
RTC_DATA_ATTR int rtc_high_streak = 0;
RTC_DATA_ATTR uint8_t rtc_net_level = 0;  // 0 NORMAL, 1 WATCH, 2 WARNING, 3 EVACUATE

alignas(16) static uint8_t tensor_arena[kTensorArenaSize];
static tflite::MicroInterpreter* interpreter = nullptr;

// ---------------- sensor ----------------
float pingDistanceM() {
  digitalWrite(PIN_TRIG, LOW); delayMicroseconds(4);
  digitalWrite(PIN_TRIG, HIGH); delayMicroseconds(20);
  digitalWrite(PIN_TRIG, LOW);
  unsigned long us = pulseIn(PIN_ECHO, HIGH, 40000UL);  // ~6.8 m max
  if (us == 0) return NAN;
  return us * 0.000343f / 2.0f;
}

float readStageM() {
  float v[5]; int n = 0;
  for (int i = 0; i < 5; i++) { float d = pingDistanceM(); if (!isnan(d)) v[n++] = d; delay(60); }
  if (n < 3) return NAN;  // treat as a missing reading
  for (int i = 1; i < n; i++) { float k = v[i]; int j = i - 1; while (j >= 0 && v[j] > k) { v[j + 1] = v[j]; j--; } v[j + 1] = k; }
  return kMountHeightM - v[n / 2];
}

// ---------------- ring buffer helpers ----------------
int idxBack(int k) { return (rtc_head - 1 - k + kBaselineSteps * 2) % kBaselineSteps; }

void pushReading(float s) {
  rtc_stage[rtc_head] = s;
  rtc_missing[rtc_head] = isnan(s) ? 1 : 0;
  rtc_head = (rtc_head + 1) % kBaselineSteps;
  if (rtc_count < kBaselineSteps) rtc_count++;
}

float filledAt(int k) {  // forward-filled value k steps back (older non-missing value)
  for (int j = k; j < rtc_count; j++) if (!rtc_missing[idxBack(j)]) return rtc_stage[idxBack(j)];
  return NAN;
}

float baselineMedian() {
  static float tmp[kBaselineSteps]; int n = 0;
  for (int k = 0; k < rtc_count; k++) { float f = filledAt(k); if (!isnan(f)) tmp[n++] = f; }
  if (n == 0) return NAN;
  for (int i = 1; i < n; i++) { float x = tmp[i]; int j = i - 1; while (j >= 0 && tmp[j] > x) { tmp[j + 1] = tmp[j]; j--; } tmp[j + 1] = x; }
  return tmp[n / 2];
}

// ---------------- model ----------------
bool setupModel() {
  const tflite::Model* model = tflite::GetModel(g_surge_model);
  static tflite::MicroMutableOpResolver<8> resolver;
  resolver.AddConv2D(); resolver.AddFullyConnected(); resolver.AddLogistic(); resolver.AddReshape();
  resolver.AddReduceMax(); resolver.AddShape(); resolver.AddStridedSlice(); resolver.AddPack();
  static tflite::MicroInterpreter interp(model, resolver, tensor_arena, kTensorArenaSize);
  interpreter = &interp;
  return interpreter->AllocateTensors() == kTfLiteOk;
}

float runModel() {
  if (rtc_count < kWindow) return 0.0f;
  float base = baselineMedian();
  if (isnan(base)) return 0.0f;
  TfLiteTensor* in = interpreter->input(0);
  const float s = in->params.scale; const int zp = in->params.zero_point;
  for (int t = 0; t < kWindow; t++) {  // oldest first, as in training (edge/train_edge.py::windows)
    int k = kWindow - 1 - t;
    float f = filledAt(k);
    float fprev = filledAt(k + 1);
    float ch[3];
    int c = 0;
    ch[c++] = isnan(f) ? 0.0f : constrain(f - base, -3.0f, 3.0f);                        // dev
    if (kHasDiffChannel) ch[c++] = (isnan(f) || isnan(fprev)) ? 0.0f : constrain((f - fprev) * 10.0f, -3.0f, 3.0f);  // diff
    ch[c++] = rtc_missing[idxBack(k)] ? 1.0f : 0.0f;                                     // miss
    for (int j = 0; j < kChannels; j++)
      in->data.int8[t * kChannels + j] = (int8_t)constrain(lroundf(ch[j] / s) + zp, -128, 127);
  }
  if (interpreter->Invoke() != kTfLiteOk) return 0.0f;
  TfLiteTensor* out = interpreter->output(0);
  return (out->data.int8[0] - out->params.zero_point) * out->params.scale;
}

// ---------------- LoRa ----------------
float batteryV() { return analogReadMilliVolts(PIN_VBAT) * 2.0f / 1000.0f; }

bool sendAndWaitAck(float stage, float p) {
  uint8_t pkt[10];
  int16_t stage_mm = isnan(stage) ? -1 : (int16_t)(stage * 1000);
  pkt[0] = 0x48; pkt[1] = kNodeId;
  pkt[2] = rtc_seq >> 8; pkt[3] = rtc_seq & 0xff;
  pkt[4] = stage_mm >> 8; pkt[5] = stage_mm & 0xff;
  pkt[6] = (uint8_t)(constrain(p, 0.0f, 1.0f) * 255);
  pkt[7] = (uint8_t)(batteryV() * 50);
  pkt[8] = (rtc_missed_acks >= kMaxMissedAcks) ? 0x01 : 0x00;  // flag: node is in local-only mode
  pkt[9] = rtc_net_level;
  LoRa.beginPacket(); LoRa.write(pkt, sizeof(pkt)); LoRa.endPacket();
  rtc_seq++;
  unsigned long t0 = millis();
  while (millis() - t0 < 1500) {  // ACK: 0x41, node id, network level
    if (LoRa.parsePacket() >= 3 && LoRa.read() == 0x41 && LoRa.read() == kNodeId) {
      rtc_net_level = LoRa.read();
      return true;
    }
  }
  return false;
}

// ---------------- main ----------------
static bool g_lora_ok = false, g_model_ok = false;

void cycle();

void setup() {
  Serial.begin(115200);
  pinMode(PIN_TRIG, OUTPUT); pinMode(PIN_ECHO, INPUT); pinMode(PIN_SIREN, OUTPUT);
  digitalWrite(PIN_SIREN, LOW);
  SPI.begin(PIN_LORA_SCK, PIN_LORA_MISO, PIN_LORA_MOSI, PIN_LORA_SS);
  LoRa.setPins(PIN_LORA_SS, PIN_LORA_RST, PIN_LORA_DIO0);
  g_lora_ok = LoRa.begin(kLoraFreqHz);
  if (g_lora_ok) { LoRa.setSpreadingFactor(9); LoRa.enableCrc(); }
  g_model_ok = setupModel();
  cycle();
}

// one sample: read, infer, report, decide siren, then sleep unless alert state needs us awake
void cycle() {
  float stage = readStageM();
  pushReading(stage);
  float p = g_model_ok ? runModel() : 0.0f;

  bool acked = g_lora_ok && sendAndWaitAck(stage, p);
  rtc_missed_acks = acked ? 0 : rtc_missed_acks + 1;
  bool local_only = rtc_missed_acks >= kMaxMissedAcks;  // mesh assumed down: alert engine mode C

  rtc_high_streak = (p >= kLocalEvacuate) ? rtc_high_streak + 1 : 0;
  bool siren = local_only ? (rtc_high_streak >= 2) : (rtc_net_level >= 3);
  digitalWrite(PIN_SIREN, siren ? HIGH : LOW);
  Serial.printf("stage=%.3f p=%.2f acked=%d local_only=%d siren=%d\n", stage, p, acked, local_only, siren);

  bool stay_awake = siren || p >= kWatch || rtc_net_level >= 1;
  if (!stay_awake) {
    esp_sleep_enable_timer_wakeup((uint64_t)kSampleMinutes * 60ULL * 1000000ULL);
    esp_deep_sleep_start();
  }
}

void loop() {
  // awake at WATCH or above: keep the siren state and relay, then re-run the cycle on schedule
  static unsigned long last = millis();
  if (millis() - last >= (unsigned long)kSampleMinutes * 60UL * 1000UL) {
    last = millis();
    cycle();
  }
  delay(100);
}
