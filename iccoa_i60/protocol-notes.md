# Протокол ICCOA CarLink: заметки

## Статус доказательств

В проектах смешаны три вида материалов:

1. **Работающий клиент на телефоне** — текущий код AionLink/AionSonda и отчёты владельцев в README.
2. **Статический разбор Samsung/CarWith** — ранние research notes; это не захват трафика AION.
3. **Гипотезы** — candidate UUID, отдельные порты и USB AOA framing, которые ещё не подтверждены конкретным автомобилем.

Поэтому таблица ниже не является универсальной спецификацией ICCOA. Перед реализацией нужно проверять каждый пункт против целевого AION i60 и сохранять различие между наблюдаемыми данными, реализацией и предположениями.

## Последовательность подключения

```text
1. CarLink открыта на экране автомобиля
2. Телефон находит ICCOA receiver через BLE
3. BLE/ServerInfo сообщает параметры сети и AUTH endpoint
4. Формируется Wi-Fi Direct group
5. Телефон подключается к AUTH на TCP 57209
6. NORMAL: пользователь вводит шестизначный код с экрана автомобиля
   QUICK: телефон использует сохранённый long-term key после первого pairing
7. ECDH + HKDF-SHA256 создают session key
8. AES-GCM подтверждает сессию; открывается encrypted CONTROL
9. CONTROL: heartbeats, media/sensor и события рулевого колеса
10. RTSP Wi-Fi Display согласует video/audio
11. H.264 video + AAC audio передаются в MPEG-TS/RTP
12. UIBC возвращает касания; CONTROL возвращает кнопки
```

В текущем исходном коде AionLink AUTH использует TCP `57209`, CONTROL listener — `57219`, MEDIA — `57229`, SENSOR — `57239`. Это порты, реализованные в проекте; не все они независимо подтверждены захватом трафика AION.

## Порты и каналы

| Порт / идентификатор | Назначение в проекте | Статус доказательств |
|---|---|---|
| BLE | Обнаружение и начальный обмен | AionLink/AionSonda заявляют работу с AION i60; точный GATT UUID в старых заметках не подтверждён. |
| TCP `57209` | AUTH endpoint | Используется текущим исходным кодом AionLink; в отчётах проекта есть успешный AUTH на AION. |
| TCP `57219` | Слушатель encrypted CONTROL | Используется текущим исходным кодом; заголовки открытые, тела находятся в session envelope согласно комментариям проекта. |
| TCP `57229` | MEDIA channel / passive server | Есть в текущем исходном коде; не считать независимо подтверждённым для каждого AION. |
| TCP `57239` | SENSOR channel / passive server | Есть в текущем исходном коде; статус такой же. |
| TCP `57249` | CERT / cert-related channel в ранних research notes | Кандидат/legacy; не использовать как подтверждённый порт AION без захвата трафика. |
| TCP `57259` | VIDEO / additional channel в ранних заметках | Кандидат; текущий рабочий путь использует RTSP/WFD, а не предположение об этом порте. |
| TCP `7236` | RTSP Wi-Fi Display | Реализован `WfdSource`; в отчётах проекта есть видео на AION. |
| TCP `4321` | UIBC touch listener | Реализован `Uibc`; capability объявляет `port=4321`. |
| RTP `15550` | WFD stream sink в ранних/USB заметках | Кандидат или наблюдение в материалах проекта; не основа нового клиента без проверки. |
| `127.0.0.1:5277` | Android Auto head unit server на телефоне | Локальный Android Auto endpoint, не порт ICCOA/автомобиля. Не делать bare connect/close probe. |

### Кандидат UUID — не использовать напрямую

Ранний `ICCOA_RESEARCH.md` упоминает:

```text
2abcc850-9935-4f8a-ba84-123456789100
```

Документ прямо говорит, что это константа из проанализированной Samsung APK, а не подтверждённый UUID автомобиля AION. Не нужно использовать его как гарантированный фильтр или ключ подключения.

## AUTH и криптография

Текущая реализация AionLink описывает:

- ECDH для согласования session secret;
- HKDF-SHA256;
- salt `SHA-256(local nonce || peer nonce)`;
- info `session_key`;
- AES/GCM/NoPadding для confirmation и encrypted control envelopes.

Первое подключение использует шестизначный код с экрана автомобиля. После успешного NORMAL pairing AionLink может сохранить long-term key для QUICK reconnect. Если сохранённый ключ отклонён, проект удаляет его и возвращается к обычному PIN flow.

Не записывать в документацию или логи private keys, session keys, PIN, tokens, VIN или MAC-адреса. Это не нужно для понимания протокола и запрещено правилами репозитория.

## Video, audio и touch

Рабочий pipeline проекта:

```text
Android Auto / phone content
  → OpenHeadunit Lite receiver
  → video surface + PCM audio pipe
  → AionLink encoder
  → H.264 1920×960, 30 fps
  → AAC-LC audio, 48 kHz
  → MPEG-TS over RTP
  → RTSP / Wi-Fi Display to car
```

Обратный канал:

- UIBC передаёт касания с экрана автомобиля;
- CONTROL custom-key events передают next/previous/play-pause и другие кнопки;
- AionLink Open X использует accessibility `Car touch` для Mirror и shell injection для части Dashboard/DeX режимов. Для базового Android Auto через Lite shell не требуется.

Важно: `1920×960` — заявленное для reference car/project разрешение, а не универсальное требование для всех ICCOA автомобилей.

## Android Auto head unit server

Android Auto на телефоне предоставляет локальный head unit server на `127.0.0.1:5277`. OpenHeadunit Lite подключается к нему и принимает интерфейс Android Auto.

После перезагрузки телефона или обновления Android Auto нужно снова включить:

```text
Android Auto → ⋮ → Start head unit server
```

Не следует реализовывать проверку готовности как обычный TCP connect с немедленным закрытием. Commit `d1502b9` в AionLink Open X и технические заметки AionSonda описывают, что такой probe может оставить single-client server без ответа на VERSION. AionSonda вместо этого читает notification Android Auto; также возможен клиент с proper protocol.

## USB AOA — отдельная экспериментальная история

Ранний `USB_AOA_OBSERVED.md` описывает статический кандидат формата:

- 8-byte multiplex header: `uint32` big-endian channel и `uint32` big-endian length;
- channel 1 control payload длиной 10 bytes;
- начальные requests для RTSP `7236` и UIBC `4321`.

Документ прямо говорит, что это кандидат формата, требующий проверки на реальном приёмнике. Обычный phone ADB host не является Android Open Accessory, а AOA не отменяет AUTH и не гарантирует projection.

Текущий README AionLink Open X называет wired USB/AOA экспериментальным и отмечает отсутствие аутентификации с AION. Поэтому USB/AOA не должен быть основным путём для первой версии.

## Связанные локальные заметки

- [ADB notes](adb-notes.md) — почему wireless adb не найден и не нужен для этого пути.
- [../ADB.md](../ADB.md) — полный локальный разбор MCU/VHAL.
- [../VHAL.md](../VHAL.md) — локальная таблица VHAL properties.
