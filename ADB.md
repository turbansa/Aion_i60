# ADB на ГУ Aion i60 — полный разбор (итог сессии)

Статус: анализ завершён. Бинарные артефакты (.dex/.sfs/.so) удалены из репо, все выводы сохранены здесь.
Данные получены дизассемблированием `vendor.gxatek.hardware.diag@1.0-impl.so` (AArch64), `mcu_ota.sfs` (Cortex-M, THUMB), декомпиляцией `EmbeddedKitchenSinkApp` (classes.dex, classes8.dex). Проверено на live-системе (build.prop, selinux, init rc).

---

## 1. Архитектура adb на ГУ

```
CAN (72B -> 7AB)  --UDS 31-->  MCU DCM (таблица рутин @0x55B0A8)
                                   |  VHAL prop WRITE (5610013xx)
                                   v
                        DiagVhalProxy (vendor.gxatek.hardware.diag@1.0-impl.so)
                                   |  onPropertyEvent -> DiagRoutineControl
                                   v
                        property_set("scos.adb.usb1", "<dec>")
                                   |
                                   v
                        init.x66.rc: usb1=1 -> /proc/fc000000.usb/mode device
                                    + sys.usb.config adb + start adbd  (ПРОВОДНОЙ adb)

Wireless (TCP 5555): триггеры scos.adb.wiress=1 (init.x66.rc:146)
                     и persist.internet_adb_enable=1 (init.rk30board.rc:113)
                     Пишутся ТОЛЬКО из APK: DebugFragment -> SystemProperties.set
                     Через CAN/UDS wireless недостижим (в MCU ровно один adb-RID: AE65)
```

Сборка: `ro.build.type=user`, `ro.secure=1`, `ro.adb.secure=1`, **`ro.debuggable=1`**
-> после поднятия проводного adb доступен `adb root` (официальная функция debuggable-сборки).
При `sys.boot_completed=1` всегда `sys.usb.config adb`.

SELinux: `scos.adb.usb0/usb1/wiress` = `system_gxatek_public_prop` (public-контекст).

## 2. Рутина AE65 — ADB INTERFACE (единственный adb-RID)

Дизасм `DiagRoutineControl` (impl.so):

- `startAdbRoutineRequest` @0x27ae0: `ldrb w4,[x8]` (первый байт payload) -> `snprintf(buf,3,"%d",w4)`
  -> `property_set("scos.adb.usb1", buf)`. Ответ `71 01 AE 65 <00=ok / 01=property_set error>`.
  Лог: `DiagRoutineControl::%s adb switch:%d`. Значение — десятичная строка ЛЮБОГО байта 0–255,
  но init реагирует только на точные строки "1"/"0".
- `startAdbRoutineResultsRequest` @0x27ccc: `property_get("scos.adb.usb1")` -> текущее значение байтом
  (команда `31 03 AE 65`).
- Всего в HAL 10 property_set (persist.avm.datamining.errcount/sc, persistvehicle.cfg.*,
  ro.scos.total_storage, sys.avm.datamining.eq/eyew, **scos.adb.usb1** — единственный adb).
  Строк `wiress`/`tcp`/`5555`/`internet_adb_enable` в бинарнике НЕТ.
- MCU-обработчик: запись в очередь к VHAL, таймаут ответа **1000 мс**, при таймауте — **NRC 0x22**
  (conditionsNotCorrect).

Команды по CAN (блок 72B, цепочка: 1003 -> securityAccess 2701/2702 -> 3E -> рутина):
```
31 01 AE 65 01   # включить проводной adb (usb1)
31 01 AE 65 00   # выключить
31 03 AE 65      # прочитать состояние
```

## 3. Полная таблица рутин MCU (13 RID, таблица @0x55B0A8, записи 24 байта)

Имена — из заводского enum `SyncoreVehicleProperty` (EmbeddedKitchenSinkApp, classes.dex):

| RID  | Заводское имя | Назначение | start/results | Зона |
|------|---------------|------------|---------------|------|
| 1104 | DIAG_31_1104_ETH_COM_MODE | запись в `phy_mode` PHY Ethernet | start+results | писать осторожно |
| 1107 | DIAG_31_1107_ETH_TEST_MODE | запись в `phy_test_mode` (IEEE-тесты PHY) | start+results | **рвёт Ethernet-магистраль** |
| 110B | DIAG_31_110B_READ_CABIN_DIAG | чтение `phy_ready_status` (кабельная диагностика) | только results | безопасно |
| 2B00 | DIAG_31_2B00_ENGINEERINGMODE_MSG | запуск инженерки (KitchenSink) | start+results | штатно |
| FE61 | DIAG_31_FE61_PF_CONTROL | Packet Filter Control | только results | — |
| 3801 | DIAG_31_3801_AVM_ENTER_CALIBRATION | вход в калибровку AVM | start+results | калибровки — запрет |
| 3802 | DIAG_31_3802_AVM_CALIBRATION_PRE_CHECK | предпроверка калибровки | start+results | запрет |
| 3803 | DIAG_31_3803_AVM_START_CALIBRATION | запуск калибровки AVM | start+results | запрет |
| 3806 | DIAG_31_3806_AVM_CALIBRATION_CHECK | проверка результата | start+results | запрет |
| 380D | DIAG_31_380D_AVM_READ_FAIL_REASON | причина отказа калибровки | start+results | чтение |
| AE65 | DIAG_31_AE65_ADB_INTERFACE | ADB usb1 вкл/выкл/чтение | start+results | штатно |
| AEB1 | DIAG_31_AEB1_REQUEST_UPGRADE | запрос USB-обновления | start+results | прошивки — запрет |
| AEB2 | DIAG_31_AEB2_REQUEST_PROGRESS_UPGRADE | прогресс обновления | только results | запрет |

ETH-рутины работают с нодами:
`/sys/devices/platform/fe1b0000.ethernet/mdio_bus/stmmac-0/stmmac-0:01/{phy_mode, phy_test_mode, phy_ready_status}`.
Payload ≤ 1 байт, пишется в ноду как десятичная ASCII-строка.

В enum есть и рутины, которых НЕТ в таблице MCU (обслуживаются не блоком 72B):
`1101` ETH_COM_STATE (читает `phy_link_mode`+`phy_sqi_status`, только SOC),
`FE04` Play USB Music, `FE20` BT Discovery, `FE24` BT AutoPairing,
`FE30` WiFi ConnectAP, `FE63` Import Log + generic `DIAG_31_ROUTINE_CONTROL`.
Кандидаты для F-скана других блоков (70E, 710, 718, 719, 71F, 720, 724, 727, 72B).

## 4. VHAL-каналы диагностики

Запросы (WRITE): `0x21703359/335B/335D/335F/3361/3363/3365` = `561001305/307/309/311/313/315/317`.
База (READ): `0x21703387` = `561001351`.
Ответы (тунки @0x1deec–0x1df68 impl.so): 561001354 general, 561001356 EthComState,
561001358 SetEthTestMode, 561001360 ReadEthComState, 561001362 ReadCableDiagnostic,
561001364 PacketFilterControl, **561001366 = AE65 response**, **561001368 = AE65 results response**.
2B00: запрос 561001315, ответ 561001316.
onPropertyEvent диспетчерит также 0x21703126 (persistvehicle.cfg.head.data), 0x21703128,
0x2170234A/B, 0x21410D18, 0x21700D05.

## 5. KitchenSink (EmbeddedKitchenSinkApp) — почему кнопки ADB «не видно»

- Экран ADB: класс `com.google.android.car.kitchensink.debug.DebugFragment` (classes8.dex).
  Три свитча: `sw_adb_u2` (usb0), `sw_adb_u3` (usb1), `sw_wiress_adb` + текст `wiress_ip`.
  Действие свитчей — напрямую `SystemProperties.set("scos.adb.usb0/usb1/wiress","1"/"0")`
  (никакого SOME/IP для включения не нужно; ktsomeip SetADB/IHBCADBFunctionInfo — канал
  синхронизации состояния в MCU).
- **Wiress-свитч деактивирован на user-сборке**: в `initView` —
  `if ("user".equals(SystemProperties.get("ro.build.type"))) wiress.setEnabled(false);`
- **Меню фильтруется**: `KitchenSinkActivity.onCreate` —
  `if ("user".equals(ro.build.type)) menuEntries = mUserEntries; else menuEntries = mDebugEntries;`
  Полный список 37 пунктов (с «ADB» и «原生设置») живёт только в `mDebugEntries` (eng/userdebug).
  На user-сборке показывается усечённый `mUserEntries` (версия, USB升级, логи, версии APP/CCU,
  EOL-конфиг, VHAL属性, приборка, питание, BT/WiFi/сеть/камеры/дисплей/3D/экран/тач/GNSS/радио/
  аудио/запись/память/температуры/свойства/TBOX/USB-медиа/USB-аутентификация/ассистент/сенсоры/
  DTC/EOL) — **без пункта ADB**.
- Заводской UI сам дёргает AE65 (константы `DIAG_31_AE65_*` — это VHAL-проперти enum'а).
- SYBtCallHmi (classes2.dex) тоже умеет `SetADB`, но пишет только usb0/usb1, wiress — нет.

## 6. Итог по wireless

- Через CAN wireless включить НЕЛЬЗЯ (три уровня доказательств: список рутин MCU,
  строки/коды HAL, декомпил APK). Не возобновлять.
- Единственный писатель `scos.adb.wiress` в системе — свитч DebugFragment, заблокированный
  на user-сборке. Обход патчем APK = за границей.
- Рабочий маршрут: проводной adb (AE65) -> `adb root` -> `setprop scos.adb.wiress 1`.

## 7. Чек-лист проводного adb (по фактам от владельца)

Отчёт владельца: AE65 выполняется, но устройство на хосте не появляется.
Гипотезы (проверены не полностью):

1. **Не тот физический порт**: рутина переключает только контроллер `fc000000.usb` (usb1).
   Порт usb0 (`scos.adb.usb0`) через CAN недоступен — его переключает только DebugFragment
   (скрыт на user-сборке). Проверить ОБА физических порта.
2. **Диалог авторизации**: `ro.adb.secure=1` — на экране ГУ должен появиться запрос;
   без принятия выглядит как «не срабатывает».
3. **UsbTfFailSafe**: поток HAL (`UsbTfFailSafe`) может сбрасывать режим; проверка —
   `31 03 AE 65` через минуту: проп ещё "1"?

## 8. Границы (неизменные)

Чтение 22 xx; 31 — только по инициативе владельца; 2E не используется; калибровки (3801–3806),
обновления (AEB1/AEB2), factory reset — запрещены; TOTP/AES_KEY не вскрываются;
патчинг APK/переподпись/обход криптографии — нет; DiagExternalDev/dtbocfg — не трогать.
