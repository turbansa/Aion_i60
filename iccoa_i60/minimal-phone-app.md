# Минимальное phone-приложение для ICCOA

## Короткий ответ

Для минимального веса нужно не брать готовый финальный APK AionLink Open X или AionSonda, а собрать отдельный stripped variant из их исходников.

Есть два разных целевых сценария:

1. **Только ICCOA + Mirror/custom screen:** один AionLink-style client, без OpenHeadunit Lite, Android Auto receiver, Dashboard, DeX, shell и YouTube.
2. **ICCOA + Android Auto:** нужен receiver Android Auto. Минимальная архитектура — один APK на основе AionSonda `sonda`, но с оставленным только self-mode Lite receiver + necessary AionLink modules. Более простой reference path — две программы AionLink Open X + OpenHeadunit Lite, но это не минимальный вес.

## Измеренные размеры артефактов

| Артефакт | Размер | Что это значит |
|---|---:|---|
| AionLink Open X `0.42.0.236-research` research APK | 52 087 362 bytes / 52.09 MB | Финальный research app с Dashboard, YouTube, shell, DeX и многими dependencies. |
| OpenHeadunit Lite `v4.0.0-beta2-lite` debug-signed APK | 17 098 080 bytes / 17.10 MB | Урезанный receiver: arm64, en/es, одна screen; всё ещё full receiver stack. |
| AionSonda `v1.0.0-alpha11` debug APK | 54 876 378 bytes / 54.88 MB | Одна APK, но alpha и full Open Headunit/CarPlay tree. |
| Две опубликованные программы вместе | 69 185 442 bytes / 69.19 MB | AionLink Open X + Lite; fastest reference path, не minimum. |
| Early upstream AionLink 0.1 debug APK | 24 316 558 bytes / 24.32 MB | Историческая точка до dashboard/shell/DeX; не release и не гарантия минимума. |
| Early upstream AionLink 0.34 debug APK | 25 040 909 bytes / 25.04 MB | Ещё до финального growth; полезный baseline для сравнения. |

Размеры относятся к разным типам сборок (debug/release) и не являются контролируемым benchmark. Точный размер stripped release можно получить только сборкой.

## Что оставить для минимального ICCOA client

| Часть | Решение | Причина |
|---|---|---|
| `:core` | Оставить | Session states, discovery, errors, timeouts. |
| `:protocol-api` | Оставить | Peer/transport contracts. |
| `:protocol-iccoa` | Оставить | AUTH framing, ECDH/HKDF/AES-GCM и related codecs. |
| `:transport-bluetooth` | Оставить | BLE discovery/bootstrap. |
| `:transport-wifi` | Оставить | Wi-Fi Direct, AUTH и encrypted CONTROL. |
| `:projection` | Оставить для video | RTSP/WFD, RTP, H.264/AAC и UIBC. |
| `:vehicle-profiles` | Оставить минимально | GAC/AION profile и evidence. |
| `:transport-usb` | Исключить для Wi-Fi-only | AOA experimental и не нужен для текущего path. |
| OpenHeadunit Lite | Исключить для Mirror-only | Нужен только для Android Auto receiver. |
| Dashboard/WebView/Ferrostar | Исключить | Local HTTP server, maps, weather, YouTube and large assets. |
| NewPipeExtractor/Media3/OkHttp YouTube stack | Исключить | Custom YouTube player — отдельная тяжёлая функция. |
| Shizuku/libadb/sun-security/Conscrypt shell stack | Исключить из base | Нужен для embedded shell/mini-apps/car sound, не для base ICCOA. |
| DeX/AssistiveTouch/Gboard/screen-off mini display | Исключить initially | Complex virtual display and input lifecycle. |
| CarPlay/full Open Headunit UI/USB/launcher | Исключить из single minimal variant | Not related to ICCOA Android Auto path. |

## Шаги compact build

1. **Выбрать scenario:** Mirror-only или Android Auto. Не смешивать их в первой версии.
2. **Форкнуть только нужные modules** из AionLink/AionSonda, сохранив GPL-3.0-or-later и AGPL-3.0 notices.
3. **Оставить одну minimal UI:** connect, status, stop; plain Android views вместо full Compose dashboard если это упрощает build.
4. **Реализовать state machine:** BLE → Wi-Fi Direct → AUTH → CONTROL → RTSP → RTP → UIBC/CONTROL. Не переписывать криптографию с нуля; использовать проверенные протокол-модули.
5. **Для Mirror-only:** screen/audio capture и encoder, без Lite и без shell. Touch через accessibility only if actually needed.
6. **Для Android Auto:** использовать in-process Lite receiver из AionSonda или bind к Lite из двух-app variant. Android Auto head unit server включается пользователем через `⋮ → Start head unit server`; bare TCP probe не использовать.
7. **Сборка release:** только `arm64-v8a`, только нужные locales, minify/R8 и resource shrinking где возможно. Не использовать debug APK как доказательство итогового размера.
8. **Измерить результат:** APK bytes, installed size, CPU/temperature и stability на exact phone + firmware 2603, car parked.
9. **Dashboard добавлять отдельным variant позже**, не в base minimal app.

## Какой путь рекомендовать

- **Fastest working reference:** existing AionSonda alpha11 or AionLink Open X + Lite, accepting alpha/research status and larger size.
- **Minimum single APK for Android Auto:** stripped AionSonda `sonda` flavor with internal bridge; best long-term architecture, but requires pruning and fresh car tests.
- **Абсолютный минимум для connection/projection:** stripped AionLink Mirror-only client без Android Auto receiver. Он сам по себе не может показывать native Android Auto apps, но может показывать phone screen/custom content.
- **Dashboard:** separate optional variant, не минимальный путь; detailed в [dashboard.md](dashboard.md).

## Лицензии и границы безопасности

AionLink modules имеют GPL-3.0-or-later; OpenHeadunit/AionSonda — AGPL-3.0. Сохранять source/license notices при reuse кода. Не копировать `keystore.jkc`, private keys, proprietary APK/DEX, credentials, VIN, реальные MAC-адреса или другие private material. Для этого плана не нужны car adb, root, CAN writes, firmware modification или public tunnels.
