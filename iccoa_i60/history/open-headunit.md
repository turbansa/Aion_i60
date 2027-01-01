# OpenHeadunit: история до 2027-01-02

## 1. Upstream и начало видимой истории

`bunthoeurndim/open-headunit` унаследовал историю `andreknieriem/open-headunit`, которая начинается 2025-12-03 с Headunit Revived. Original project — `mikereidis/headunit` by Michael Reid.

Первые коммиты посвящены UI, audio playback, buffer/stutter fixes и layout. Далее в 2026 году проект прошёл через releases 3.x и 4.0: USB/wireless transports, Native Android Auto, audio renderer, video decoder, touch/key handling и множество vehicle-specific fixes. Ключевые upstream milestones: `v3.3.0` 2026-09-01, `v3.4.0` 2026-09-18, `v3.5.0` 2026-10-17, `v4.0.0-alpha` 2026-10-24, `v4.0.0-beta2` 2026-11-03. Это не история, написанная специально для AION; AionLink bridge появился только в ноябре 2026.

Upstream `andreknieriem/open-headunit` продолжился после финального коммита fork и имеет коммит `af8089ba58c176ab46f48a2b3da753cd9a1a8019` от 2027-01-01. В нём уже есть более поздние 4.1/4.2 и experimental CarPlay changes. Их нельзя автоматически считать частью `bunthoeurndim/open-headunit` на cutoff.

## 2. AionLink surface bridge

Ключевые коммиты fork:

- `83b2e10d`, 2026-11-06 — experimental AionLink surface bridge. Companion app supplies a video `Surface`; Open Headunit uses it as decoder output. Не virtual display и не privileged activity embedding.
- `d9522394` — request video focus и forward bridge touch.
- `672f0913`, 2026-11-08 — route Android Auto audio через bridge; real-time PCM mix to 48 kHz stereo, initially phone-tested.
- `7c795612`, 2026-11-10 — cycle video focus при повторном attach; без этого Android Auto мог ждать keyframe около 60 s. На телефоне 5/5 reconnect показали видео примерно за 1.6 s.
- `78751dab`, `e6d36e6a` — OpenHeadunit Lite flavor и упрощённый screen.
- `94d1a27f` — stop Android Auto session через 60 s, если client не вернулся; иначе encoder/decoder продолжали работать без зрителя и нагревали телефон.
- `ca50f050` — собственные Lite permission names, чтобы full Open Headunit с другим key мог быть установлен рядом.
- `8af3effb`, `1f24d22e`, `d225a946` — CI build Lite APK, validate shared keystore и finding APK by glob.
- `8be27c55` — trace bridge touches с log tag `OPENHU`.
- `7beaa0da`, 2026-11-16 — README/bridge notes: в car verified screen-off, audio и reconnection; touch ещё под диагностикой.
- `16ac5937` — bridge media keys через `CommManager.sendKey`.
- `3229958d` — companion назывался AionLink Probe (ранее Sonda).
- `d55c9c82`, `721f0cbd`, 2026-11-18 — changelog и Release Lite APK workflow. Это финальный коммит fork до cutoff.

## 3. OpenHeadunit Lite на cutoff

Flavor `lite`:

- `applicationId = org.aionlink.headunit.lite`;
- `permissionPrefix = org.aionlink.headunit.lite`;
- только `arm64-v8a`;
- только English/Spanish resources;
- fixed settings: Self Mode only, 1080p, H.264, 30 fps, landscape, audio sink on, AudioTrack output, no auto-start;
- одна простая screen: safety notice, permissions, status, stop session;
- нет launcher, navigation app, deep-link target, home screen или USB accessory handlers.

Lite и companion AionLink должны быть signed одним key, потому что bridge permission имеет `signature` level. Сначала установить Lite, поскольку она определяет permission. Для single-app AionSonda shared signing key не нужен: bridge становится in-process.

Опубликованный `v4.0.0-beta2-lite` артефакт: `org.aionlink.headunit.lite_4.0.0-beta2-lite_debug-signed.apk`, **17 098 080 bytes (17.10 MB)**.

## 4. Важные caveats

- `docs/AIONLINK_SURFACE_BRIDGE.md` на cutoff говорит, что автомобиль declares **1920×972 touch frame**, тогда как README проекта использует video **1920×960**. Это разные declared frames; не смешивать их без проверки.
- Старая bridge note содержит permission prefix `com.andrerinas.openheadunit.permission.AIONLINK_SURFACE`, а финальный Lite README/manifest uses `org.aionlink.headunit.lite.permission.AIONLINK_SURFACE`. Для установки использовать exact final manifest/Lite README, а не старый префикс из bridge note.
- На 2026-11-16 touch delivery ещё под диагностикой. Более поздний AionLink Open X README сообщает о touch в car начиная с build 45; нужно читать даты и версии, а не считать old note актуальным.
- Lite — не минимальный ICCOA client. Это полноценный Android Auto receiver с shared code, FFmpeg/native decoder и connection stack, хотя и урезанный до arm64/en/es и одной screen.

## Финальный вывод для минимального софта

Lite полезен как reference receiver и как fastest path к Android Auto. Для минимального single APK можно заимствовать только его self-mode, surface/audio bridge, touch/key forwarding и decoder lifecycle, удалив full UI, launcher, USB, CarPlay и другие несвязанные функции. Точный размер после такой prune необходимо измерить сборкой; опубликованные 17.10 MB — не оценка минимума.
