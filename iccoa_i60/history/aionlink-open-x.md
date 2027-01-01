# AionLink Open X: история до 2027-01-02

## 1. Upstream `codepdbh/aionlink-open`: истинное начало research client

В upstream до cutoff 51 коммит. Последовательность важна для понимания происхождения protocol client:

1. **2026-10-21, `eba96f0`** — initial AionLink Open research client and documentation. Первая самостоятельная Android research base, статический разбор Samsung/CarWith и первые APK.
2. **2026-10-22** — `ee8f6e4` — экспериментальная проверка USB AOA/BLE; `1a68a57` — discovery и candidate visibility в v0.5.
3. **2026-10-26–27** — BLE bootstrap, connection-code flow, согласованные platform metadata и negotiated AP networking.
4. **2026-10-28** — подтверждение P2P formation, offline AUTH primitives, исправление HMAC и bounded AUTH diagnostics. В этот период ещё не было полной рабочей сессии AION.
5. **2026-10-30** — `0a1db90` — завершение AUTH, CONTROL и Wi-Fi Display projection; `eef7b95` — UIBC touch и projected audio.
6. **2026-11-02** — RTP over TCP, app cast/capture и обработка disconnect.
7. **2026-11-05–06** — screen-off/Android Auto feasibility, virtual display probes, Open Headunit display source и GL relay.
8. **2026-11-08–11** — audio surface bridge, предпочтение OpenHeadunit Lite, упрощение home screen, performance measurements и Lite-only bridge permission.
9. **2026-11-23** — steering-wheel keys, закрытие session при исчезновении автомобиля и pause playback; документация 0.43 (`0c999df`).

Ранние `docs/PROGRESS.md` фиксируют debug APK примерно 24–25 MB: 0.1 — 24 316 558 bytes, 0.34 — 25 040 909 bytes. Это debug-артефакты upstream, не release и не гарантия минимального размера. В upstream README для 0.34 также указан owner evidence: 1920×960, примерно 11 Mbps, 31 fps, 6175 AAC frames и 351/351 touch; это отчёт проекта, а не независимый замер.

## 2. Fork `bunthoeurndim/aionlink-open-x`: начало

- `1841ac8`, 2026-11-15 — Initial commit.
- `15850cf`, 2026-11-15 — Import upstream `codepdbh/aionlink-open` source as-is.
- Далее добавлены binary assets, GitHub Actions, исправления CI и тестов.
- `23b4cb8` — full video bitrate для Android Auto через Lite.
- `fed2fc9` — передача declared touch frame от автомобиля в Lite bridge.

Важно: fork не начинался с нуля. Он унаследовал upstream client и сразу продолжил итеративную разработку.

## 3. Первые рабочие режимы и Quick reconnect

- `36cb3aa`, 2026-11-16 — QUICK reconnect с stored key и PIN fallback.
- `ea2274d`, `8832540` — QUICK gate, 30 fps при нагреве, head-unit server reminder, custom key logging.
- `d1502b9` — удалён bare probe `127.0.0.1:5277`, который блокировал Lite handshake.
- Builds 43–47, 2026-11-16–17 — version tracking, car watch, AAC 256k, auto-reconnect; `944c1fc` rebrand в AionLink Open X.
- README на этом этапе уже описывает ICCOA session, Mirror и Android Auto через Lite, но touch и часть car-proof ещё имеют ограничения.

## 4. Dashboard и native YouTube: builds 48–75

- Build 48 — dashboard album art/progress.
- Builds 49–51 — Apps launcher, on-phone preview, WebView, web dashboard, GPS speed, weather.
- Builds 52–55 — Ferrostar navigation bundle, local dashboard server, OpenFreeMap, YouTube IFrame, auto-mute и responsive layout.
- Builds 57–70 — native YouTube через NewPipeExtractor, Night Map/Ferrostar, плеер, жесты и исправления stall/crash.
- Builds 71–75 — main-branch fixes: local music, Wi-Fi/share gates, geolocation, kids fallback, light/dark/system mode.

Это уже не минимальный client: появились WebView, локальный HTTP server, Ferrostar bundle, NewPipeExtractor, Media3 ExoPlayer/DASH/UI, OkHttp и dashboard assets.

## 5. Mini-apps и embedded shell: builds 76–143

- Builds 76–80 — dashboard sound, capture permission, Bluetooth fallback, maps/POI/voice/keyboard improvements.
- Builds 81–115 — Google Maps/ReVanced YouTube mini-apps сначала через Shizuku, затем dynamic picker, logos, rail, touch и keep-alive.
- Builds 116–143 — embedded-shell branch: pairing с wireless debugging на телефоне, own shell UID 2000, native starter, sound/mini-apps/Bank mode; merge в main `e8b8115`.

Embedded shell использует **wireless debugging телефона**, а не adb автомобиля. Для базового ICCOA/Mirror/Android Auto через Lite он не требуется; для Dashboard mini-apps и shell car sound он стал ключевым компонентом.

## 6. Shell stability, Android Auto theme и mini surface: builds 144–214

- Builds 144–160 — shell pairing, hotspot/Wi-Fi fallback, P2P restart race, удаление неподходящих TCP pin approaches.
- Builds 161–178 — screen-off mini display, Bank mode, shell survival и preview fixes.
- Builds 179–186 — Android Auto home theme, Night Map default, responsive layout и emulator tests.
- Builds 187–214 — binder/loopback experiments, затем `b963a19` полное удаление `tcpip pin-arm`; native shell starter в Build 212; screen-off touch, dynamic mapping, guidance/call voice и performance monitor.

## 7. Финальные builds 215–237

- `0e22e1d`, `3161845` — overlay handshake и CONTROL custom-key events для рулевого колеса.
- `26692ab`–`ea6bcb0` — mini surface parking/restore/heal, z-order и loading state.
- `306769c` — Build 222: car audio privileged capture fix и wheel diagnostics; звук 48 kHz stereo и CONTROL keys подтверждены в отчёте владельца о тесте в машине по README.
- Builds 223–232 — screen-off mini touch, pause media на disconnect, floating toolbar, Gboard, AssistiveTouch, full map, A/V sync и async MOVE injection.
- Builds 233–236 — Samsung DeX toggle, pure full-screen DeX, display size Small/Normal/Zoomed и Preview pure DeX.
- `8caa10b`, 2027-01-02 — **Build 237: live size, DeX mouse, Standard restore**. Исправлены применение размера в Preview, density per display, mouse/primary button для DeX и восстановление Standard settings после DeX.

## Финальное состояние на cutoff

- Версия в `android/app/build.gradle.kts`: `versionCode = 237`, `versionName = "0.42.0.237-research"`.
- README header и CHANGELOG достигают Build 237, но раздел Status всё ещё описывает «current situation (2027-01-01)» для Build 234/235. Для точного cutoff использовать commit `8caa10b` и CHANGELOG, а не только Status section.
- Четыре presentations: **Lite (Android Auto)**, **Mirror**, **Dashboard**, **Samsung DeX beta**.
- ICCOA: BLE → Wi-Fi Direct → AUTH → encrypted CONTROL → RTSP/WFD → H.264/AAC → UIBC/CONTROL.
- Reference vehicle: GAC AION i60 REEV Platinum, firmware `GAC_T51_IDC_S003_260310_0742921_R`; reference phone: Samsung Galaxy S25 Ultra, Android 17.
- По README: ICCOA works на AION с 0.25, Mirror 1920×960/30 fps с AAC с 0.34, Android Auto через Lite с video/audio/touch/reconnect с build 45; Dashboard owner-tested через builds 220–221.
- Не всё подтверждено в машине: screen-off mini touch ещё in progress, DeX car proof pending, auto-reconnect real drop pending, Gboard appearance pending, A/V sync car proof pending.
- Опубликованный артефакт на cutoff — `v0.42.0.236-research`: APK **52 087 362 bytes (52.09 MB)**. Build 237 в исходниках, но `docs/RELEASE_NOTES.md` на cutoff ещё перечисляет его как pending release.

## Что важно для минимального приложения

Базовые ICCOA-модули: `:core`, `:protocol-api`, `:protocol-iccoa`, `:transport-bluetooth`, `:transport-wifi`, `:projection`, `:vehicle-profiles`. `:transport-usb` можно исключить для Wi-Fi-only версии.

Большой вес финального app объясняется не протоколом, а дополнительными dependencies и функциями: NewPipeExtractor, Media3, OkHttp, Shizuku, `libadb-android`, `sun-security-android`, Conscrypt, native shell starter, dashboard WebView/Ferrostar assets и DeX. Для минимальной версии их нужно не включать.

Старый `docs/architecture/SYSTEM_ARCHITECTURE.md` на cutoff описывает ранний stage с pending-модулями; он не соответствует рабочему Build 237 README. Использовать его как актуальную спецификацию нельзя.
