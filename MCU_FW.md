# MCU ГУ (IDC): разбор прошивки — первый портрет

Источник: файл владельца `mcu.txt` (base64) → бинарник 1 653 760 байт (0x193C00).
Разобрано 11.12.2026, статически, только чтение; разбор не касается того, что договорились не вскрывать (TOTP).

## Контейнер и архитектура

| Смещение | Что там |
|---|---|
| 0x000000 | `SFSF` + `MCEB` — заголовки контейнера |
| 0x000080 | `APPBIN_NOHSE_1024` — метка образа приложения |
| 0x0002C  | `S256` — поле SHA-256 |
| 0x000500 | `IMG0` — заголовок образа: **дата сборки 09.03.2026** (байты 09 03 26 20), размер образа 0x193800 (от 0x400 до конца файла) |
| 0x000520–0x53F | SHA-256 дайджест образа (32 байта) |
| 0x000400 | `5AA55AA5` boot-магия, точка входа 0x00402000 |
| 0x002400 | векторная таблица Cortex-M: SP = 0x20003308, reset = 0x004025A9 (thumb) → **образ загружается по базе 0x00400000** |

Вывод: ARM Cortex-M (Thumb), AUTOSAR-стек (DCM/DEM), ОС с WDT-задачами. Зона строк — 0x187000–0x193C00.

## Кто это: MCU дисплея-комбинации (IDC), хозяин Android-SoC

Строки однозначно опознают: это сопроцессор **ГУ 72B** (IDC = Integrated Display Cluster). Android-сторона в
прошивке зовётся **HUT** (Head Unit Terminal) / **IVI**. MCU управляет питанием и жизнью SoC:

- state machine HUT: `hut_pwron_enter`, `hut_on_enter`, `hut_off_enter Deep Sleep`, `hut_prepare_sleep`,
  `hut_prepare_shutdown`, `hut enter STR` (suspend-to-RAM), таймауты `hut wait for vhal/on/sleep`;
- `soc poweroff` / `soc sleep` / `soc wakeup`, `MCU_WAKEUP = %d`, `WAKEUP64 %08X:%08X` (битовая карта причин wake-up);
- `hut reboot required`, `set SIG_ECReboot %d`, `rebootALL!`, `HUT_FACTORY_WDG_TIMEOUT`, **`HUT ICP mode detected!`**;
- `MCU reset !!!`, `---temp over reboot---`, `PA is dead, reboot now`, `ADSP is dead, reboot now` (внешний аудио-DSP/усилитель на `hutspi`).

Каналы связи MCU↔Android: `hutComm` (PDU+CRC, статистика nRecv/nSend/rDup...), `hutspi`, `hutlog`, `hutset`,
`load hut vhal persist` — MCU читает из Android **vhal** (vehicle HAL) конфигурацию и UUID.

## Прямая связь с нашей DID-картой (DID_FSCAN.md)

MCU сам обслуживает UDS (AUTOSAR DCM) — и строки называют ровно те DID, что мы сканируем:

| Строка в прошивке | Что даёт |
|---|---|
| `F187_udsRead_Vehicle_platform=%d,Vehicle_DMS=%d,Vehicle_Project=%d` | F187 IDC = декомпозиция платформа/DMS/проект |
| `F189_udsRead_Vehicle_platform=...` | F189 — та же тройка |
| `F17F_udsRead_Vehicle_platform=...` | F17F (у 72D это HW-версия; у IDC — конфиг-тройка?) |
| `F195 IVI Version read :%s`, `F195 IVI_VERSION count error` | **F195 ГУ = версия IVI, прочитанная из Android** — наша схема A/B/C получает продолжение: F195 IDC берётся с vhal |
| `F187_vhalRead_...`, `F189_vhalRead_...` | значения F187/F189 также приходят из Android vhal |
| `versioninfo:[%s]` | скорее всего сборка F197 (`GAC_T51_IDC_S003_260310_0742921_R`) |
| `DID_INVALIDdidReadByDID did:%d`, `didWriteByDID...`, `DCM Req ReqDataLen overflow` | полный DCM-обработчик DID, есть и write-путь (нами не используется) |

Сверка с переписью: дата образа MCU **09.03.2026** vs F197 ГУ `...260310_...` (10.03.2026) — соседние сутки,
один пакет сборки IDC. Прогноз для F-скана 72B (ещё не сканировался): ответят F187/F189/F17F/F195, F190 — ждём VIN.

## CAN-хозяйство MCU

- Отладочные теги каналов **[CAA]–[CAN]** — 12 групп сообщений (r/w в каждой).
- Семейство `420`: `[CAN]r:420-<N>` — **33 индекса приёма** (7,8,10–20,29,31,33–71), `[CAN]w:420-<N>` — **44 индекса передачи** (1–44+).
  «420» — вероятно ID/семейство `0x420` (кластерные сообщения); точная расшифровка — после дизассемблирования таблиц.
- Сигналы (выборка): `SIG_BCM_KeySt`, `SIG_CAN0NMActive`, `SIG_INPUT_PIN_ACC/IGN`, `SIG_HUT_IVI_SCREEN_BRIGHTNESS`,
  `SIG_ICM_TFT_BackLightLevel`, `ICM_TPMSDriverResetReq`, `HUT_TRIP_A/B_START_TIME`, `IVI 1kmElecAvg/FuelAvg`,
  топливные кривые (`CONSUMPTION_CURVE`, `Range_OIL`), одометр.
- **Защита одометра**: `Set TotalOdoMeter error: new < old` и `Out 3km` — одометр нельзя уменьшить и нельзя сдвинуть >3 км за раз (persist в EEPROM: `[CAC][EEP] Sleep Write OdoMeter`).

## DTC (DEM) — готовый список неисправностей ГУ

`DTC_Hut_TFT_Temp_Overheat`, `DTC_Hut_TFT_Fault`, `DTC_Hut_TP_Drive_Fault`, `DTC_Hut_SPI_Connect_Fault`,
`DTC_Hut_Connect_Fault`, `DTC_Hut_TFT_backlight_Fault` — каждый с FAILED/PASSED. Это то, что IDC отдаст по `19 02`.

## По ADB — честный итог

Строк `adb`, `adbd`, `telnet`, `shell`, порт `4444`, `/dev/tty*` в прошивке MCU **нет вообще**. MCU не открывает
и не инициирует shell — он только управляет питанием/ребутом Android (`hut reboot`, STR, watchdog) и обменивается
с ним закрытым PDU-протоколом (`hutComm`). Путь к ADB лежит на стороне Android (HUT), не MCU. Интересные зацепки,
оставленные прошивкой: `HUT ICP mode detected!` и `HUT_FACTORY_WDG_TIMEOUT` — у IDC есть заводские режимы загрузки,
но вход в них — это запись/команда (нами не используется).

## Дальше (план)

1. **F-скан 72B** пультом — проверить прогноз (F187/F189/F17F тройка, F195 = IVI, F180/F181/F1B2 по схеме A/B/C, F190 VIN).
2. **Дизассемблирование** (Thumb от 0x00402000/0x00402400): вытащить таблицу DID и CAN-ID матрицу — тогда опросный лист станет точным, а не интервал-гипотезой. Нужен capstone/objdump-arm — проверить в песочнице.
3. Найти в данных прошивки расшифровку `420-<N>` (семейство 0x420?).
4. Связать `WAKEUP64` битмапу с нашим config-окном (0100/0101) ГУ.

## Приватность

VIN/серийников в бинарнике не встречено (строки — отладочные). В файл не вносились полные данные логов владельца.
