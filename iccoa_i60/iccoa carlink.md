# ICCOA CarLink для GAC Aion i60

## Назначение и текущий вывод

Этот документ объединяет знания трёх открытых проектов, которые подключают международный Android-телефон к штатному **ICCOA CarLink** в GAC Aion i60. Он нужен как точка входа для дальнейшей разработки простого приложения: навигация, музыка, YouTube Music и другие возможности Android Auto на планшете автомобиля.

**Практический вывод:** сначала получать adb или изменять головное устройство не нужно. Самый перспективный путь — Android-клиент на телефоне, который использует штатный приёмник ICCOA CarLink. Телефон обнаруживает автомобиль через BLE, создаёт Wi-Fi Direct, проходит AUTH с шестизначным кодом, получает зашифрованный CONTROL, а затем передаёт видео и звук через Wi-Fi Display/RTSP. Касания возвращаются через UIBC, кнопки рулевого колеса — через CONTROL.

Для Android Auto дополнительно используется Android Auto на телефоне и его **head unit server**. OpenHeadunit Lite принимает Android Auto на телефоне, а AionLink кодирует результат для автомобиля. AionSonda объединяет эти части в одно приложение.

> Все процедуры выполняются при неподвижном автомобиле. Это экспериментальные проекты, а не официальная совместимость GAC/AION. Не изменяйте прошивку, CSC, PKI, AVM-калибровку или системные разделы для этой задачи.

## Целевая прошивка

Локальное исследование репозитория и эталонный автомобиль в AionLink Open X используют одну и ту же строку сборки:

```text
GAC_T51_IDC_S003_260310_0742921_R
```

Это сборка firmware **2603 / S003**, датированная в локальных заметках 10.03.2026. Эталонный телефон в AionLink Open X — международный Samsung Galaxy S25 Ultra с Android 17; эталонный автомобиль — GAC AION i60 REEV Platinum с ADiGO. Это не доказывает совместимость со всеми телефонами, комплектациями или сборками 2603.

Локальные факты о головном устройстве находятся в [../README.md](../README.md), [../ADB.md](../ADB.md) и [../VHAL.md](../VHAL.md).

## Три основных проекта

| Проект | Адрес | Роль | Лицензия | Статус в исследованном снапшоте |
|---|---|---|---|---|
| **AionLink Open X** | https://github.com/bunthoeurndim/aionlink-open-x | Клиент ICCOA на телефоне: BLE, Wi-Fi Direct, AUTH, CONTROL, RTSP, H.264/AAC, UIBC. Также Mirror, Dashboard и Android Auto через Lite. | GPL-3.0-or-later | Research builds. В README заявлена работа ICCOA на AION, Mirror и Android Auto через Lite; многие дополнительные функции ещё ожидают проверки в машине. |
| **OpenHeadunit Lite** | https://github.com/bunthoeurndim/open-headunit | Приёмник Android Auto. Lite получает video surface и audio pipe от AionLink, декодирует Android Auto и возвращает касания и медиаклавиши. | AGPL-3.0 | Fork с AionLink surface bridge. Релиз `v4.0.0-beta2-lite`; ранние заметки fork отдельно отмечали касания как тему для диагностики. |
| **AionSonda** | https://github.com/codepdbh/aionsonda | Одно Android-приложение: AionLink и Open Headunit receiver внутри одного package. Ничего не устанавливается в автомобиль. | AGPL-3.0; встроенный AionLink — GPL-3.0-or-later | Alpha. В README заявлена работа на GAC AION i60, но часть функций звука, рулевого колеса и авто-завершения отмечена как требующая проверки в машине. |

Дополнительные upstream-источники, важные для понимания происхождения кода:

- [codepdbh/aionlink-open](https://github.com/codepdbh/aionlink-open) — более ранняя реализация AionLink.
- [andreknieriem/open-headunit](https://github.com/andreknieriem/open-headunit) — Open Headunit.
- [mikereidis/headunit](https://github.com/mikereidis/headunit) — исходный headunit project.

Полные ссылки на релизы, issues и лицензии собраны в [sources.md](sources.md).

## Какой путь выбрать

### Вариант A — одна программа: AionSonda

Подходит, если нужен минимум установленных компонентов: одна APK на телефоне, Android Auto из Google Play и штатный CarLink в машине. Внутри приложения receiver и AionLink связаны internal bridge, поэтому отдельного общего signing key между двумя приложениями не требуется.

Ограничения: это alpha. В README отдельно отмечены непроверенные в машине моменты для звука, кнопок рулевого колеса и автоматического завершения сессии. Релиз `v1.0.0-alpha11` также упоминает периодические зависания запуска на AION i60.

### Вариант B — две программы: AionLink Open X + OpenHeadunit Lite

Это более подробно документированный путь с отчётами владельцев о работе в автомобиле: Android Auto, звук, касания и reconnect. Нужны две APK и Android Auto.

**Важно:** AionLink Open X и OpenHeadunit Lite должны быть подписаны одним ключом. Bridge использует permission с проверкой подписи:

```text
org.aionlink.headunit.lite.permission.AIONLINK_SURFACE
```

Сначала устанавливается OpenHeadunit Lite, затем AionLink Open X. Не копируйте и не публикуйте signing key или `keystore.jkc`; для локальной сборки используйте собственный ключ и соблюдайте лицензии.

### Что не нужно для базового сценария

- adb на автомобиле;
- root;
- установка APK в головное устройство;
- записи в CAN/UDS/VHAL;
- обход QR/TOTP или engineering menu;
- изменённая или патченная GAC signature;
- туннели, public relay или открытие sandbox services наружу.

## Предварительные условия на телефоне

Общие для обоих вариантов:

1. Android 10 или новее; Android Auto из Google Play, обновлённый.
2. Bluetooth и разрешение nearby devices; Wi-Fi включён.
3. Android Auto developer mode включён: в настройках Android Auto нажать **Version** 10 раз.
4. В Android Auto меню **⋮ → Start head unit server** включено. Повторить после перезагрузки телефона и после обновления Android Auto.
5. Для AionLink Open X дополнительно может потребоваться accessibility service **Car touch** для mirror/touch и разрешение на screen/audio capture в Mirror mode.

Android Auto head unit server — закрытый сервис. Обычное приложение не может просто включить его программно; нужно использовать указанный пользовательский пункт меню.

## Подключение: AionSonda

1. На телефоне открыть Android Auto, принять начальные экраны и включить developer mode.
2. В Android Auto выбрать **⋮ → Start head unit server**.
3. В AionSonda пройти **Before connecting / Primeros pasos**, если приложение показывает незавершённые проверки.
4. При неподвижном автомобиле открыть **CarLink** на экране машины.
5. В AionSonda нажать **Buscar mi coche** → **Conectar**.
6. Ввести шестизначный код, показанный на экране автомобиля.
7. Android Auto должен появиться на экране автомобиля. Звук идёт через динамики машины, касания возвращаются с экрана машины.

## Подключение: AionLink Open X + OpenHeadunit Lite

1. Установить сначала **OpenHeadunit Lite**, открыть один раз, принять safety notice и выдать необходимые разрешения.
2. Установить **AionLink Open X**, подписанную тем же ключом.
3. Включить Android Auto developer mode и **Start head unit server**.
4. При неподвижном автомобиле открыть **CarLink** на экране машины.
5. В AionLink Open X нажать **Find my car**, затем **Connect** рядом с найденным приёмником.
6. При первом сопряжении ввести шестизначный код с экрана машины.
7. Выбрать Lite/Android Auto mode. После первого подключения можно использовать сохранённый QUICK key; если ключ отклонён, приложение удаляет его и показывает обычный PIN dialog как запасной вариант.

Для Mirror mode перед подключением нужно подготовить screen/audio capture; README отдельно предупреждает, что иначе сессия может закрыться примерно через 10 секунд.

## Архитектура Android Auto

```text
Android Auto на телефоне
        │
        │ Android Auto protocol
        │ 127.0.0.1:5277
        ▼
OpenHeadunit Lite / встроенный receiver AionSonda
        │ video surface + audio pipe внутри телефона
        ▼
AionLink: ICCOA AUTH + encrypted CONTROL
        │ Wi-Fi Direct
        │ RTSP / Wi-Fi Display
        │ H.264 1920×960, AAC-LC, MPEG-TS/RTP
        ▼
Штатный ICCOA CarLink приёмник в Aion i60
        │
        ├── экран и динамики автомобиля
        └── касания UIBC + CONTROL keys → телефон
```

В AionSonda surface/audio bridge находится внутри одного приложения. В варианте с двумя приложениями bridge является IPC с защитой по подписи между AionLink и Lite.

## Протокол в кратком виде

Последовательность:

```text
BLE discovery
  → Wi-Fi Direct group formation
  → AUTH over TCP, six-digit code / NORMAL or QUICK
  → ECDH + HKDF-SHA256 session key
  → AES-GCM encrypted confirmation and CONTROL
  → RTSP Wi-Fi Display negotiation
  → H.264 video + AAC audio over RTP/MPEG-TS
  → UIBC touch return and CONTROL steering-wheel/media keys
```

Подробная таблица портов, криптографии и статус доказательств — в [protocol-notes.md](protocol-notes.md). Не следует считать старые static research notes валидированной wire specification для AION: часть UUID, портов и USB AOA формата там явно помечена как кандидат или неподтверждённая автомобилем.

## Что реально проверено, а что только заявлено

Нужно разделять три типа доказательств:

- **Локально проверено в этом репозитории** — факты о firmware 2603, UDS/VHAL и ограничениях ADB; см. [adb-notes.md](adb-notes.md).
- **Отчёты владельцев и проектов** — README и commit messages проектов сообщают о работе на конкретном AION i60. Это ценные отчёты, но не независимая гарантия для вашего автомобиля.
- **Гипотезы и статический анализ** — старые документы о Samsung/CarWith, candidate UUID, USB AOA и порты не для AION. Их нельзя выдавать за захваченный AION traffic.

Есть явное противоречие в AionLink Open X: текущий README содержит новые owner/car отчёты, а старый `docs/compatibility/VEHICLES.md` в том же снапшоте пишет `NOT YET VERIFIED` и `Transportes verificados: ninguno`. Скорее всего, compatibility file отстаёт от README, но это нужно проверять по дате коммита, а не молча игнорировать.

AionSonda README заявляет работу на i60, но одновременно называет проект alpha и отмечает ожидающие in-car проверки части функций. OpenHeadunit fork README на дату 2026-11-15 пишет о screen-off, audio и reconnection, а касания ещё под диагностикой; более поздние AionLink notes сообщают о касаниях в car начиная с build 45. Это история развития, а не противоречие, которое нужно стирать.

## История разработки и выводы

В истории видно типичный итеративный AI-assisted процесс: много small commits, per-build changelogs, owner test reports, регрессии и последующие исправления. В OpenHeadunit/AionSonda встречаются explicit `Co-Authored-By: Claude Opus 5.5`, поэтому можно говорить об AI-assisted development. Нельзя утверждать, что каждый коммит написан ИИ только по этому признаку.

Ключевые уроки:

- не делать bare TCP connect/close к Android Auto `127.0.0.1:5277` как «проверку»: commit `d1502b9` зафиксировал, что это блокирует handshake;
- не считать attach surface достаточным для видео: commit `7c795612` описал чёрный экран до keyframe/focus cycle;
- не оставлять orphaned Android Auto session работающей без клиента: commit `94d1a27f` измерил заметную CPU-нагрузку;
- не усложнять базовый путь shell/adb tcpip/mini-apps/DeX: commits `b963a19`, `d3626b8`, `c505fe6`, `26692ab` показали binder, Wi-Fi и surface lifecycle проблемы;
- не начинать с собственного YouTube player: commits `f08b2d0` и `cc442e0` описывают crashes и stall;
- не забирать audio focus у Android Auto: commit `0d82cdf6` описал паузу музыки;
- не предполагать, что один USB read = один TLS record или что codec type можно заново угадывать после каждого restart: commits `fd9a5db2` и `4ccb9aff`.

Подробные заметки с commit IDs — в [development-lessons.md](development-lessons.md).

## Roadmap для простого собственного софта

Цель — не сразу клонировать весь AionLink, а получить минимальный рабочий путь.

### Этап 1. Минимальная ICCOA сессия

- BLE discovery и Wi-Fi Direct.
- AUTH с шестизначным кодом и зашифрованным CONTROL.
- Логи состояний без записи PIN, ключей, MAC и VIN.
- Проверка на целевой сборке 2603 при неподвижном автомобиле.

### Этап 2. Video/audio/touch

- RTSP/Wi-Fi Display negotiation.
- H.264 + AAC, MPEG-TS/RTP.
- UIBC касания и базовые CONTROL media keys.
- Reconnect и корректное завершение session без orphaned decoder/session.

### Этап 3. Android Auto

- Подключиться к Android Auto head unit server через OpenHeadunit Lite или встроенный receiver.
- Сначала навигация и музыка через штатные Android Auto apps.
- Не добавлять custom YouTube extraction, mini-apps, DeX, Gboard и screen-off shell до стабилизации базового pipeline.

### Этап 4. Только после стабилизации

- Дополнительные приложения и улучшения UI.
- Wired USB/AOA — отдельный экспериментальный проект, не основа текущего плана.
- Установка любого кода в автомобиль остаётся вне объёма без отдельного безопасного и разрешённого решения.

Если будет использоваться чужой исходный код, нужно учитывать GPL-3.0-or-later/AGPL-3.0 и не копировать proprietary или signing материалы.

## Детальная история и минимальный вес

Полный разбор каждого project от upstream до состояния на 2027-01-02 — в [history/README.md](history/README.md). Отдельно описаны:

- [минимальный phone client и вес APK](minimal-phone-app.md): какие modules оставить, какие dependencies исключить и почему финальные research APK весят больше;
- [Dashboard AionLink Open X](dashboard.md): rail, maps, mini-apps, embedded shell и Samsung DeX;
- [история и ошибки](development-lessons.md): ключевые коммиты и неправильные направления.

Для минимального single APK с Android Auto лучший architectural starting point — stripped AionSonda `sonda` с internal bridge. Для абсолютного минимума без Android Auto — stripped AionLink Mirror-only client. Dashboard не следует включать в base version.

## Связанные документы

- [Протокол и порты](protocol-notes.md)
- [История разработки и ошибки](development-lessons.md)
- [Почему ADB пока не решение](adb-notes.md)
- [Источники и релизы](sources.md)
