# Aion_i60

## doip.py — DoIP/UDS-инструмент (Aion i60, T51)

DoIP (ISO 13400-2) поверх ENET: ноутбук 10.1.0.1/24, шлюз 10.1.0.79:13400,
tester 0x072B → ГУ 0x07AB. Только stdlib.

```bash
python3 doip.py announce          # UDP-анонсы машины (VIN, логический адрес)
python3 doip.py scan              # TCP-скан подсети 10.1.0.0/24
python3 doip.py shell             # интерактивная UDS-сессия
python3 doip.py backup --did 0100 # бэкап DID
```

Команды shell: `session`, `keepalive`, `sec`, `read`, `routine`, `send`,
`target`, `adb`, `menu`, `quit`.

### adb / menu — полные цепочки одной командой

`adb <0|1|2|3>` и `menu` выполняют цепочку целиком, как кнопки i60.html:

```
10 03 → 27 01 → 27 02 (AES-128 seed2key) → 3E 00 → 31 01 <RID> [opt]
```

- `adb 1` → `31 01 AE 65 01` + readback `31 03 AE 65`:
  diag HAL делает `property_set("scos.adb.usb1", "1")`.
  00=off, 01=usb1; **02/03 не тестированы** — семантику задаёт scos-демон
  (гипотеза: usb0 / ADB-WiFi).
- `menu` → `31 01 2B 00`: открывает Syncore KitchenSink (инженерное меню)
  на экране ГУ. Путь к usb0-тумблеру: KitchenSink → DebugFragment
  (там пишется `scos.adb.usb0`).

### Связка KitchenSink ↔ CAN/DoIP

Кнопка ADB в KitchenSink (DebugFragment) и рутина AE65 — одно и то же
действие на уровне ОС: `setprop`. Кухня пишет `scos.adb.usb0`, рутина AE65
через diag HAL — `scos.adb.usb1`. Оба пропа читает scos-демон. Через UDS
писателя `scos.adb.usb0` нет — только открытие кухни рутиной 2B00 и тумблер
на экране.

### Безопасность (зашито в код)

- машина на «P», зажигание ON; рутины — только белый список
  (2B00, AE65, AEB1), слепой скан запрещён;
- NRC 0x36/0x37 → принудительный cooldown;
- keyGuard: слепой повтор `27 02` для того же seed заблокирован;
- zero-seed (`27 01` вернул 00000000) → ключ не отправляется;
- запись (2E) только после чтения DID в сессии; factory reset, AVM-калибровки,
  config reset, reboot — запрещены навсегда.
