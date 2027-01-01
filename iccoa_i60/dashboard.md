# Dashboard в AionLink Open X

## Что это за режим

Dashboard — собственная phone-side panel в AionLink Open X, отдельная от Android Auto через Lite и от Mirror. В финальном README на cutoff app имеет четыре presentations:

1. **Lite** — Android Auto через OpenHeadunit Lite.
2. **Mirror** — phone screen с touch и sound.
3. **Dashboard** — собственный rail/Home map/media/apps/web panel.
4. **Samsung DeX** — beta, separate full-screen presentation для Samsung.

Dashboard не является минимальным ICCOA client. Он добавляет WebView/local server, maps, media, mini-apps, touch injection, audio capture и embedded shell.

## Функции на 2027-01-02

- Rail, Home map + media, GNav, Media/Radio/Podcast, Apps & Web, Notifications.
- Light/dark/system themes и English/Khmer.
- Home map на Ferrostar/OpenFreeMap; ранее также Google Maps, Leaflet, OSRM/Nominatim и weather.
- YouTube через WebView IFrame и более поздний native player на NewPipeExtractor + Media3; были DASH-first fallback и stall recovery.
- Mini-apps: installed phone apps beside rail, real logos, pin-to-rail, drag reorder, keep-alive, long-press close и dynamic touch mapping.
- AssistiveTouch-style floating button: Back/Home/Keyboard/Close, drag, edge snap, idle fade.
- Car sound через shell audio capture, 48 kHz stereo; steering-wheel next/previous/play-pause через CONTROL.
- Bank mode: wireless debugging на телефоне off в resting state, чтобы banking apps не блокировались; Resume включает её только если shell dead.
- Samsung DeX beta: отдельный full-frame display, без dashboard rail; car proof pending.

## Эволюция Dashboard

- **Builds 48–51:** album art/progress, Apps launcher, phone preview, web dashboard, GPS speed, weather.
- **Builds 52–55:** Ferrostar navigation bundle, local dashboard HTTP server, OpenFreeMap, YouTube IFrame, auto-mute и responsive layout.
- **Builds 57–70:** native YouTube, Night Map, player controls, gestures и fixes для stall/crash.
- **Builds 71–80:** local music, Wi-Fi/share gates, geolocation, themes, dashboard sound и capture permission.
- **Builds 81–115:** mini-apps сначала через Shizuku trusted display, затем dynamic picker, logos, rail и touch.
- **Builds 116–143:** embedded shell replaces Shizuku для mini-apps, sound и Bank mode; native starter daemonizes shell перед JVM.
- **Builds 144–214:** shell stability, P2P/Wi-Fi fixes, Android Auto theme, mini surface lifecycle и performance monitor.
- **Builds 215–237:** CONTROL wheel keys, screen-off mini touch, media pause на disconnect, AssistiveTouch, Gboard, full map, A/V sync, DeX и display size.

Подробный commit-level разбор ошибок — в [history/aionlink-open-x.md](history/aionlink-open-x.md) и [development-lessons.md](development-lessons.md).

## Embedded shell: что это и зачем

AionLink Open X один раз выполняет pairing с **wireless debugging на телефоне**, затем runs own shell UID 2000 service, daemonized native starter перед JVM. Shell используется для:

- launch mini-apps;
- touch injection и keyboard policy;
- car audio capture;
- Bank mode management.

Это не adb автомобиля и не требование root на автомобиле. Но для базового ICCOA/Mirror/Android Auto через Lite embedded shell не требуется. Для Dashboard mini-apps и shell car sound он является центральным и сложным компонентом.

По README на cutoff shell survival подтверждено владельцем примерно на 6.8 и 28.7 часов с Wi-Fi disconnected; restart dead shell всё ещё требует real Wi-Fi once. Shizuku remains legacy fallback.

## Статус доказательств на cutoff

| Функция | Статус в README |
|---|---|
| Dashboard rail/Home/map/media/themes | Owner phone/car tested через builds 220–221 |
| Mini-apps via embedded shell | Emulator/phone proof; не все car scenarios confirmed |
| Shell survival | Owner reports hours with Wi-Fi disconnected |
| Car sound | Proven in car Build 222 по owner report |
| Steering-wheel media keys | Proven in car Build 222; long-press Back removed в Build 229 |
| Screen-off mini-app image + touch | Still in progress; first-lock behavior not owner-proven |
| Samsung DeX | Beta implemented; CI/emulator passed for some builds, car proof pending |
| Display size Small/Normal/Zoomed | Implemented Build 235; car proof pending |
| A/V sync | Implemented offset −650 ms Build 231; car proof pending |
| Gboard on car | In progress; policy readback proven, visible keyboard not confirmed |

## Почему Dashboard не подходит для минимальной первой версии

Dashboard требует screen sharing plus embedded shell for mini-apps/car sound, native shell starter, wireless debugging pairing, WebView/Ferrostar assets, NewPipeExtractor, Media3, Shizuku/libadb/Conscrypt dependencies и complex surface/touch/audio lifecycle. История показывает много регрессий именно здесь: black cards, touch blocking, surface destroy/recreate, screen-off failures, DeX off-screen и audio capture regressions.

Для user goal — simple phone app with navigation, music and possibly YouTube — правильный порядок:

1. Сначала минимальный ICCOA client или Android Auto через Lite.
2. Затем навигация и музыка через штатные Android Auto apps.
3. Dashboard/mini-apps/DeX только как отдельный optional variant после стабилизации base pipeline.

Не начинать с custom YouTube extraction/playback: commits `f08b2d0` и `cc442e0` показали crashes и stall.
