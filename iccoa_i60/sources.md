# Источники ICCOA CarLink

## Основные проекты

1. **AionLink Open X**
   https://github.com/bunthoeurndim/aionlink-open-x
   README: https://github.com/bunthoeurndim/aionlink-open-x#readme
   Releases: https://github.com/bunthoeurndim/aionlink-open-x/releases
   License: GPL-3.0-or-later.

2. **OpenHeadunit Lite / Open Headunit fork**
   https://github.com/bunthoeurndim/open-headunit
   README: https://github.com/bunthoeurndim/open-headunit#readme
   Releases: https://github.com/bunthoeurndim/open-headunit/releases
   License: AGPL-3.0.

3. **AionSonda**
   https://github.com/codepdbh/aionsonda
   README: https://github.com/codepdbh/aionsonda#readme
   Releases: https://github.com/codepdbh/aionsonda/releases
   License: AGPL-3.0; встроенный AionLink сохраняет GPL-3.0-or-later.

## Upstream и более ранние реализации

- https://github.com/codepdbh/aionlink-open
- https://github.com/OxOld/aionlink-open
- https://github.com/andreknieriem/open-headunit
- https://github.com/mikereidis/headunit

## Коммиты, использованные как cutoff

- [AionLink Open X Build 237, 2027-01-02](https://github.com/bunthoeurndim/aionlink-open-x/commit/8caa10bc31a127a293706e06d95c66c990c16298)
- [OpenHeadunit Lite final fork commit, 2026-11-18](https://github.com/bunthoeurndim/open-headunit/commit/721f0cbdfd7191444e7bcc625439a75883956a2b)
- [AionSonda final commit, 2026-12-14](https://github.com/codepdbh/aionsonda/commit/5571431c12acc6458edab5ac4421ee84c5706b5d)
- [Upstream AionLink Open final commit, 2026-11-23](https://github.com/codepdbh/aionlink-open/commit/0c999df253dad40d13691f2708908e1d79269dc2)
- [Upstream Open Headunit commit на 2027-01-01](https://github.com/andreknieriem/open-headunit/commit/af8089ba58c176ab46f48a2b3da753cd9a1a8019)

## Релизы в исследованном снапшоте

Эти версии были видны в метаданных и тегах загруженного снапшота; перед установкой нужно проверить актуальный Releases page, потому что README может описывать более новый коммит, чем опубликованный релиз.

| Проект | Tag / artifact |
|---|---|
| AionLink Open X | `v0.42.0.236-research`; APK `aionlink-open-x-0.42.0.236-research.apk`. В README снапшота также упоминаются более поздние research builds. |
| OpenHeadunit Lite | `v4.0.0-beta2-lite`; APK `org.aionlink.headunit.lite_4.0.0-beta2-lite_debug-signed.apk`. |
| AionSonda | `v1.0.0-alpha11`; APK `AionSonda-1.0.0-alpha11-debug.apk`; SHA-256 `79abfac7cc7fef2d5c04f0dd354e5db2528530811898fc46ac726bf9a7e8373a`. |

## Issues и отчёты, полезные для понимания рисков

- [AionSonda issue #1 — Xiaomi 15 и закрытие CarLink при открытии camera](https://github.com/codepdbh/aionsonda/issues/1)
- [AionSonda issue #2 — запрос APK для GAC Aion i60](https://github.com/codepdbh/aionsonda/issues/2)
- [AionLink Open issue #4 — Samsung S24 Ultra + Aion i60 REEV, stall на 80%](https://github.com/codepdbh/aionlink-open/issues/4)
- [Видео AionSonda на YouTube](https://youtu.be/T-HhDr9PS3w)

## Другие проекты, проверенные и отвергнутые как основной путь

- https://github.com/PiggyBackBayonet/MiAuto — car-side receiver, требует установки в головное устройство; не проверен на production AION.
- https://github.com/opencarlink-cmd/OpenCarLink — ранний project; source не опубликован, stable release отсутствует.
- https://github.com/caidi1224/iccoa2-carlink — ICCOA 2.0/3.0 receiver с USB AOA; не проверен на AION i60.
- https://github.com/zhzhming/AionAssistant — другой Aion/model и platform-signed installation, не подходит для i60.
- https://github.com/DottoreTozzi/BYD-ADB-Unlock — BYD, требуется первоначальный adb, другая платформа.
- https://github.com/yash-srivastava/Overdrive-release — BYD/Overdrive, требуется первоначальный adb и network tunneling; не переносить на GAC.

## Локальные материалы этого репозитория

- [README](../README.md) — общие сведения об Aion i60.
- [ADB.md](../ADB.md) — разбор ADB, AE65, wireless properties и ограничения.
- [VHAL.md](../VHAL.md) — VHAL properties.
- [MCU_FW.md](../MCU_FW.md) — MCU/firmware заметки.
- [CONFIG_DIDS.md](../CONFIG_DIDS.md) — DID/config notes.

## Лицензии и приватные материалы

При reuse кода нужно сохранять соответствующие license notices:

- AionLink: GPL-3.0-or-later.
- OpenHeadunit Lite: AGPL-3.0.
- AionSonda: AGPL-3.0, с сохранением GPL-3.0-or-later notices для AionLink files.

В этот репозиторий не копировались `keystore.jkc`, private keys, proprietary APK/DEX, credentials, VIN, реальные MAC-адреса или другие приватные материалы. В исследованном source archive AionSonda присутствовал `keystore.jkc`; он намеренно не включён в документацию и не должен попасть в коммиты.
