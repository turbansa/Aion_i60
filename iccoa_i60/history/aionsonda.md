# AionSonda: история до 2027-01-02

## 1. Начало и происхождение

Видимая история `codepdbh/aionsonda` начинается 2025-12-03 с импортированного Open Headunit/Headunit Revived, как и у `bunthoeurndim/open-headunit`. До появления AionSonda в дереве уже были Android Auto receiver, USB/wireless transports, audio/video stack и много upstream fixes.

AionLink bridge и Lite появились в ноябре 2026 через те же коммиты, что и в OpenHeadunit fork: `83b2e10d`, `672f0913`, `7c795612`, `78751dab`, `94d1a27f`, `ca50f050` и последующие.

## 2. Превращение в одно приложение

- `0b089c34`, 2026-11-23 — forward car keys от AionLink к Android Auto.
- `fcffbbbd` — pause playback перед ending abandoned AionLink session.
- `dc82700e`, 2026-11-28 — **AionSonda: one app with AionLink and the Android Auto receiver**. Flavor `sonda` объединяет `:aionlink` и Lite receiver; `AionLinkSurfaceService` становится internal bound service, поэтому нет второго приложения и shared signing key.
- `1d1cb63a` — завершение Android Auto session когда car session ends.
- `0d82cdf6` — receiver never takes phone audio focus; playback focus mode `NEVER`, static focus off. Это исправляет паузу music app.
- `7dc85eb8`, 2026-11-29 — переписывание README для AionSonda.

## 3. Upstream merges и CarPlay

После single app проект продолжил принимать upstream Open Headunit:

- Декабрь 2026 — Open Headunit 4.1 и первая CarPlay integration; в истории появились native CarPlay, USB NCM, Bluetooth iAP2, AirPlay и связанный crypto/protocol code.
- `835ce7bf`, 2026-12-14 — **Merge Open Headunit 4.2.0 into AionSonda**.
- `1b56be40`, `0ceb3e05`, `7f716ba8`, `d9733423`, `5571431c` — Conscrypt/test/navigation/onboarding fixes для Sonda editions.
- Финальный коммит до cutoff: `5571431c12acc6458edab5ac4421ee84c5706b5d`, 2026-12-14.

Это важно для веса: финальное дерево AionSonda содержит не только ICCOA + Lite, но и full Open Headunit 4.2.0/CarPlay code и dependencies. Нельзя описывать её как minimal ICCOA app.

## 4. Финальное состояние исходников

В `app/build.gradle.kts` flavor `sonda`:

- `applicationId = codepdbh.aionsonda.unit`;
- `versionCode = 12`, `versionName = "1.0.0-alpha12"`;
- `minSdk = 29`;
- только `arm64-v8a`;
- English/Spanish resources;
- release build имеет `isMinifyEnabled = true` и `isShrinkResources = true`.

Опубликованный на cutoff артефакт — ранее `v1.0.0-alpha11`: `AionSonda-1.0.0-alpha11-debug.apk`, **54 876 378 bytes (54.88 MB)**. Alpha12 в исходниках, но подтверждённого release alpha12 в исследованном снапшоте нет. Debug APK и release с R8/resource shrinking не следует сравнивать как одинаковые сборки. Release notes alpha11 отдельно указывают intermittent startup stalls на 80% на AION i60 и требуют in-car test.

## 5. Заявленные возможности и ограничения

README заявляет для GAC AION i60:

- BLE + Wi-Fi Direct connection;
- six-digit authentication;
- Android Auto video 1920×960, 30 fps;
- звук через динамики автомобиля (проверено на телефоне);
- touch с экрана автомобиля;
- phone screen off/locked во время projecting.

При этом music focus fix, steering-wheel buttons и auto-close помечены как требующие in-car проверки. GAC AION UT pairing ещё в процессе; другие ICCOA модели не проверены.

Есть противоречие документации: `AIONSONDA.md` на cutoff пишет «Experimental. Built and unit-tested; not yet verified in a car», а README содержит более поздние заявления об i60. Нужно хранить обе записи и не выдавать alpha за стабильный продукт.

## 6. Преимущество и цена single app

Преимущество: одна APK, internal bridge, нет shared signing key и нет второго установленного receiver.

Цена: full Open Headunit/CarPlay code, BouncyCastle, protobuf, FFmpeg/native decoder, Shizuku/libsu и другие dependencies в дереве/зависимостях. Для минимального phone app это хорошая архитектурная основа, но требуется агрессивная чистка до self-mode Lite receiver + необходимых AionLink модулей.

Dashboard в AionSonda не является его основной функцией. Dashboard с rail, mini-apps, WebView/Ferrostar и embedded shell — функция **AionLink Open X**, описанная в [../dashboard.md](../dashboard.md).
