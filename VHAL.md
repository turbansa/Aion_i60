# VHAL: карта vendor-пропов (GAC T51 / Aion i60)

Документ фиксирует property-каталог VHAL-службы — то, что раньше было гипотезой
«1600+ property-строк», теперь извлечено и посчитано: **2650 уникальных vendor-пропов**.

Источник: статический разбор прошивочного компонента ГУ
`android.hardware.automotive.vehicle@2.0-service` (vendor-раздел, stripped ELF aarch64).
`.gnu_debugdata` декодируется штатно (xz → symtab, **842 функции**).
Полный список пропов: **[vhal_props.csv](vhal_props.csv)** (prop_id, число вхождений, адреса в файле).

Важно: сервис содержит реализацию (не только HIDL-обёртку): symtab показывает
`impl::CustomConn` (мост на `vendor.gxatek.hardware.soaadapter.so`, HIDL soahal V1_0) и
`impl::McuComm::mcuUpdate2LibMcu` (связь с MCU платы через `libmcu.so`).
Литералы всех propId видны уже здесь; семантика сигналов — в связке
vehicle-service + soaadapter + libmcu. Обе библиотеки-компаньона уже разобраны —
см. раздел «Два транспорта под VHAL»: под VHAL лежат **два независимых канала**
до машины — CAN (SPI↔MCU-процесс) и Ethernet SOME/IP (SOA-сервисы).

## Как устроены propId

Формат Android Automotive: группа `VENDOR = 0x20000000` | тип области/порта | id.
Все пропы gxatek лежат в `0x21000000…0x21FFFFFF`.

Кластеры (по 2650 уникальных):

| Кластер | Кол-во | Что это |
|---|---|---|
| `0x2140xxxx` | 1069 | Каталог CAN-сигналов: ID идут почти подряд (шаги 1–3), `0x21400103…` |
| `0x217031xx`–`0x217033xx` | 51+118+89 = 258 | **Диагностический мост UDS ↔ VHAL** (см. ниже) |
| `0x2191xxxx` | 73 | Сигналы/состояния (уточняется) |
| `0x2160xxxx` | 70 | Сигналы/состояния (уточняется) |
| `0x2141xxxx` | 65 | Смешанный (в т.ч. `0x21410d0e` — питание USB, см. ниже) |
| прочие `0x210x`–`0x21ff` | ~800 | Дисперсные: датчики, зоны, настройки |

Оговорка метода: это статический скан литералов. Кластеры с последовательными ID —
высокодостоверные; одиночные литералы могут содержать шум (случайные константы,
попавшие в диапазон). Каждому пропу в CSV сопоставлены адреса вхождений — можно проверить.

## Диагностический мост `0x217033xx` (подтверждено с двух сторон)

С одной стороны — дизасм `initDiagReqMessageMap` в diag HAL (7 SID-записей),
с другой — все 24 пропа `0x21703359…0x21703387` присутствуют литерально в vehicle-service.
В сервисе блок шире, чем было известно: **89 пропов** `0x21703300…0x217033c3`.

| Проп(ы) | Роль | Статус |
|---|---|---|
| `0x21703359` | SID 22 (ReadDataById) — запрос | подтверждено дизасмом diag HAL |
| `0x2170335B` | SID 2E (WriteDataById) | подтверждено |
| `0x2170335D` | SID 19 (ReadDTC) | подтверждено |
| `0x2170335F` | SID 28 | подтверждено |
| `0x21703361` | SID 85 | подтверждено |
| `0x21703363` | SID 2F (IO Control) | подтверждено |
| `0x21703365` | SID 31 (Routine Control) | подтверждено |
| `0x2170335A,5C,5E,60,62,64,66` | чётные соседи — **response-канал каждого SID** | **подтверждено access-таблицей: все READ** |
| `0x21703350–58` | соседи SID-блока (пул DID Hunt) | не проверено |
| `0x21703371,72` | пара (назначение неизвестно) | не проверено |
| `0x21703380–86` | AE-DIDs (AE00–AE05, AE3A; тачскрин — sysfs `9-0030`) — **все WRITE = каналы запроса** | подтверждено |
| `0x21703387` | **общий READ-канал ответа AE-блока** (единственный READ среди 80–87) | подтверждено access-таблицей |
| `0x21703388/89 … 96/97` | 8 пар WRITE→READ (запрос/ответ) | access подтверждён, семантика не проверена |
| `0x217033B0–BA, C1–C3` | хвост блока | не проверено |

Соседние подблоки `0x217031xx` (51) и `0x217032xx` (118) — скорее всего тот же мост
для других шин/ЭБУ (enet, DoIP, прочие линейки) — кандидат на разбор после libsensevehicle.so.

### Access-таблица (1513 из 2650 пропов)

В сегменте данных vehicle-service найдена таблица пар `(propId, access)` —
полностью совпадает с Android `VehiclePropertyAccess` (READ=1, WRITE=2, READ_WRITE=3):

- READ **735**, WRITE **405**, RW **373**; остальные 1137 пропов встречаются только в коде
  (константы вызовов), access извлекается из дизасма по мере надобности;
- колонка `access` добавлена в [vhal_props.csv](vhal_props.csv);
- WRITE-пропы = актуаторы (среди них 234 в `0x2140xxxx`, 130 в `0x2170xxxx`, 32 в `0x2141xxxx`),
  READ — телеметрия. Проверка «проп — актуатор?» теперь делается одной строкой по CSV.

## Два транспорта под VHAL (разобрано)

### 1. CAN — через MCU-процесс платы (`impl::McuComm` → `libmcu.so`)

- symtab vehicle-service: `McuComm::start/read/write/sendMessageAsGetAll/mcuUpdate2LibMcu`,
  строки логов `Starting mcu connection`, `Connection terminated on pipe %d` (fd-based связь
  с потоком библиотеки), `heartbeat send to mcu`.
- `libmcu.so` (stripped, ~25 КБ; экспорт `mcuInit/mcuRead/mcuWrite/mcuTerm/mcuUpdate`):
  транспорт — **SPI `/dev/spidev0.0`** (`spi_drv_exchange`, `linkSPIInit`, `spi_req_init`,
  `comm_gpio`), поверх — надёжный PDU-протокол: SYNC-хэндшейк (`send_rd/send_wr/ack`,
  `lost sync` → `resend SYNC`), CRC, счётчики `nRecv/nSend/CRCWrong/sPDU/rPDU/sOver/resend/rDup/rOver/rLarge/queryW/waitW`.
- Отдельный режим `mcuUpdate` — заливка прошивки самого MCU-процесса
  (`MCU firmware is not present!!`, binSize). **Для нас вне рамок** — обновление
  прошивки MCU не трогаем (этика).
- Следствие: диаг-мост `0x217033xx` и CAN-сигналы `0x2140xxxx` физически уходят с ГУ на
  HS-CAN через SPI↔MCU; UDS-логика диагностики живёт в связке vehicle-service + MCU.

### 2. Ethernet SOME/IP — SOA-сервисы (`impl::CustomConn` → `vendor.gxatek.hardware.soaadapter.so`)

- soaadapter = HIDL `soahal V1_0`: `SoaInit::findService`, `SoaConnector::read(int,int)` /
  `write(const VehiclePropValue&)`, `registerSoaMessageCallback` / `registerSoaListener`,
  `InterSoaCommCallback` (+`NoFilterPropConfig`). Под ним — AUTOSAR Adaptive
  (`ara::Runtime`) со стеком Kotei: `libktsomeip.kotei.so`, `libktCommunication.kotei.so`.
- Это мост VHAL ↔ сервис-ориентированные сервисы машины по enet (SOME/IP).
  В коде — **173 именованных сигнала/запроса**: `AVM_*` (камера 360: траектория,
  прозрачное шасси, радары), `CABIN_*` (двери, стёкла, люк, шторки, свет), `SEAT_*`
  (массаж/память/положения), `HVAC_*`, `ACCOUNT_*` (FaceID/NFC-статусы),
  `ASSIST_DRIVE_*`, `NDA_*`, `NEW_ENG_BOOK_CHRG_*` (планирование зарядки),
  `ACU_*`, `ADAS_*`, `GNSS_*`, плюс `CCUVersionJsonReq` (JSON-версии CCU).
- **Подписки моста (конкретика из статического разбора)**:
  - Таблица фильтров подписок — пары `(area/mask, propId)`, 1332 пары, из них **123 vendor-пропа**:
    115 в CAN-кластере `0x2140xxxx`, 5 в `0x2160xxxx`, 2 в `0x2141xxxx`, 1 в `0x2110xxxx`.
    Это пропы, значения которых реально уходят из VHAL в enet-сервисы (бортовые приложения).
    Типовая маска `0x01000000` (area-фильтр); также встречаются битовые маски вида
    `0x1d7d1d7d`, `0x1c911c91` (фильтрация значений/зон).
  - `NoFilterPropConfig` — **21 проп, подписанный без фильтрации** (полный список):
    `0x21400d33, 0x21400d20, 0x21410d36, 0x21400d2a, 0x21400d22, 0x21400d1b, 0x21400d3b,
    0x21400d21, 0x21400d25, 0x21400d3a, 0x21400a62, 0x21410d3c, 0x21410d3d, 0x21102237,
    0x21103379, 0x21402202, 0x21402204, 0x21402236, 0x214006fa, 0x254003c9, 0x214013ba`.
  - В самом коде моста пропов-констант нет вообще (все значения лежат в таблицах данных) —
    обращение к пропам идёт через подписки и колбэки.
- SOME/IP-сервисы: `RCServiceForIDC` (`vOffHandChargeSt`, `vRCEnableDisable`,
  `vAutoChargeEndType`, `vRCAutoChargeConfig` — удалённое управление зарядкой),
  `HornStatusService`, `PS_LightShowService`, `PS_IALFollowMusicService`,
  `VersionInformation`.
- Следствие: enet-шина живая и штатно доступна ГУ (SOME/IP). Для нас — по-прежнему
  только чтение.

### Итоговая схема

```
OBD-разъём → uds_impl (CAN/DoIP + OTA file transfer)
diag HAL ──► VHAL set(0x217033xx)
                 │
         vehicle-service
         ├─ McuComm → libmcu.so → SPI /dev/spidev0.0 → MCU платы → CAN (HS-CAN 6/14)
         └─ CustomConn → soaadapter → ara::Runtime (SOME/IP, Kotei) → enet-сервисы (SOA)
```

## Как вызывать

### Способ 1 — UDS/OBD-разъём (доступен сегодня, read-only)

Это то, что делает OBDReader: diag HAL (`vendor.gxatek.hardware.diag@1.0-impl.so`)
принимает UDS-запрос на тестер-адресе `72B` → транслирует в `VehicleHal::set()` пропа-моста →
VHAL-служба исполняет и возвращает ответ тем же каналом. Доступны **только пропы моста**,
не весь каталог из 2650. Таблица трансляции SID→проп и эталоны DID — в основном
[README](README.md) («Адресация UDS», «Карта VHAL-прокси», разделы OBDReader).

Примеры: `22 F190` (VIN), `22 F18C` (SN ГУ), рутина `2B00 …` (SID 31 → `0x21703365`).

### Способ 2 — HIDL `IVehicle` (нужен shell/app-доступ, пока не открыт)

Штатный путь Android: `android.hardware.automotive.vehicle@2.0::IVehicle.get()/set()`,
из приложения — `CarVendorExtensionManager` (android.car). Формат вызова:

```
set(propId, areaId, status, value{int32Values / stringValue / bytes})
```

Когда появится доступ (ADB/приложение), любой проп из `vhal_props.csv` вызывается этим путём —
это штатный HAL-API, тот же, каким пользуются системные сервисы машины.

У сервиса есть и второй штатный вход — **debug-интерфейс VehicleHalManager** (найден в коде):
`lshal debug android.hardware.automotive.vehicle@2.0::IVehicle` (или dumpsys-эквивалент)
принимает:

```
--list                       # все поддерживаемые propId
--get <PROP1> [PROP2] ...    # значения пропов
--set <PROP> [-i INT ...] [-i64 ...] [-f FLOAT ...] [-s STR] [-b 0xXXXX] [-a AREA_ID]
```

Это готовый «швейцарский нож» по всему каталогу `vhal_props.csv` — доступный сразу,
как только появится любой shell-доступ. Синтаксис вз прямо из строк сервиса.

Прочие найденные входы (штатные):
- `vhal_socket` + protobuf `vhal_proto.EmulatorMessage` — локальный сокет-канал VehicleEmulator;
- `/vendor/etc/vhaloverride/` + `persist.vendor.vhal_init_value_override` — переопределение
  стартовых значений/конфигов пропов JSON-файлами (читается при старте);
- `VehicleEmulator::doGet/doSetProperty` — эмуляторный путь, на машине неактивен.

## PKI-канал ГУ (DID 1052/1053, 0E-блок) — только чтение

Найдено чтением UDS по ГУ (7AB), обслуживается той же VHAL-связкой (в diag HAL этих DIDs нет):

| DID | Что это | Значение (считано 260310) | Статус |
|---|---|---|---|
| `1052` | домен/IP PKI-сервера (ASCII, FF-добивка) | `159.75.189.185` | подтверждено чтением |
| `1053` | порт PKI-сервера (ASCII) | `12443` | подтверждено чтением |
| `0E02` | статус применения сертификата | отвечал ГУ | подтверждено |
| `0E03` | статус сертификата | отвечал ГУ | подтверждено |
| `0E04` | цикл обслуживания сертификата | отвечал ГУ | подтверждено |
| `0E05` | версия PKI SDK (строка, напр. 1.1.14) | отвечал ГУ | подтверждено |

- `159.75.0.0/16` — **Tencent Cloud (Beijing)**: штатный облачный PKI-эндпоинт (сертификаты/подписи),
  не C2 и не диагностический сервер.
- 0E-блок соседей (0E00/0E01/0E06–0E0F) и 1050/1051/1054–105F — пул ожидания, часть отвечает
  мусором-эхом (заглушки на VCU).
- **Этика неизменна**: только чтение. Запись, подмена, MITM, DoIP-пути к этому каналу — запрещены.
  Соответствующие VHAL-пропы (какой из `0x217031xx/32xx` обслуживает 1052/1053) не установлены.

## Подтверждённый сквозной пример: питание USB-портов

Разобран дизасмом `android.hardware.usb.usbext@1.0-service-gxatek` (IUsbext, symtab 72 функции):

- `SetUsbPower(hidl_string port, PortPower power)`:
  - `port` = `fc000000.usb` → индекс **1** (лог-метка USB1), `fc400000.usb` → индекс **2** (USB2);
  - `power` = 0/1 (при >1 значение не пишется);
  - собирает `VehiclePropValue{ propId=0x21410d0e, areaId=0x01000000,
    int32Values=[порт, питание] }` (константа в .rodata @0x5918: `0e 0d 41 21 | 00 00 00 01`)
    и вызывает `IVehicle.set()`; затем кэширует состояние и пишет лог
    `%s done--setpower =%u ,current_portpower: %u`.
- `GetUsbPower(port)` — `IVehicle.get()` того же пропа.
- `IsClCpPort(a, b)` = (a≠0 && b≠0) — признак «порт занят CarPlay/CarLife».

**Вывод**: питание USB-портов — это VHAL-проп `0x21410d0e`, а не прямой gpio.
Тот же класс штатных заводских механизмов, что и AE65-рутина: управляется системным
HAL-вызовом, доступ к нему появится вместе с любым легальным shell/app-доступом.

Роль-свитчи портов (device/host) делает соседний сервис `android.hardware.usb@1.3-service-gxatek`
(`switchRole`/`switchToDrp`/`enableUsbDataSignal`): пишет те же узлы
`/proc/fc000000.usb/mode` и `/proc/fc400000.usb/mode`, что и init-триггеры `scos.adb.usb0/usb1`.

## Чего в этом документе нет (честно)

- Семантики большинства «сигнальных» пропов `0x2140xxxx` (1069 шт.) — она формируется
  в связке vehicle-service (CustomConn/McuComm) + soaadapter + libmcu + конфигурация
  MCU/vendor; SOA-сервисы enet названы (см. выше), CAN-сигналы — пока без имён.
  Прямой привязки «имя сигнала ↔ prop» в компонентах моста нет: 173 имени — метки
  логов обработчиков SOME/IP, а связка имя↔проп строится в момент исполнения матрицей
  сервисов (стек Kotei) и/или конфигами vendor. Частичная конкретика — список из 123
  пропов подписок моста (см. раздел «Ethernet SOME/IP»): это те CAN-пропы, чьи значения
  точно потребляются бортовыми приложениями.
- ~~Проверка чётных пропов `5A–66` как response-канала~~ — подтверждено access-таблицей (все READ).
- Любых GUID'ов по VIN/серийникам — по этике проекта их здесь нет и не будет.

## Этические рамки (неизменны)

Только чтение и штатные механизмы. SID 2E/2F/31 в части записи калибровок (AVM_*),
factory reset (`FE62`), Recovery, замка KitchenSink и обхода подписи GAC — запрещены.
