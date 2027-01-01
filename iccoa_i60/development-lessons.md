# История разработки ICCOA-проектов и уроки ошибок

## Что видно в истории

В исследованных клонах:

- `aionlink-open-x`: 361 коммит, начало 2026-11-15, затем импорт upstream `codepdbh/aionlink-open`; последний наблюдаемый коммит от 2027-01-02.
- `open-headunit`: 2770 коммитов, включая upstream историю; последний наблюдаемый коммит от 2026-11-18.
- `aionsonda`: 3120 коммитов, также с импортированной upstream историей; последний наблюдаемый коммит от 2026-12-14.

Количество коммитов не равно количеству оригинальной работы. Виден итеративный процесс: маленькие изменения, changelogs по сборкам, отчёты владельцев, регрессии и исправления. В `0d82cdf6` есть `Co-Authored-By: Claude Opus 5.5`, поэтому можно говорить об AI-assisted development, но не доказать, что всё написано ИИ.

## Главные уроки

- `d1502b9`: проверка порта `5277` обычным TCP подключением блокировала head-unit server. Не использовать connect/close probe.
- `36cb3aa`: добавлен QUICK reconnect с сохранённым ключом и fallback на PIN. Сначала нужен нормальный pairing, затем quick reconnect.
- `fed2fc9` и `1358701`: касания требуют правильного кадра автомобиля, handshake и reconnect для UIBC.
- `7c795612`: повторный attach surface мог давать чёрный экран из-за ожидания keyframe. Нужно обновлять video focus и запрашивать keyframe.
- `94d1a27f`: после отключения клиента Android Auto и decoder продолжали работать; добавлена остановка через 60 секунд. Нужно закрывать session при потере клиента.
- `ca50f050` и `1f24d22e`: разные fork'и не должны смешивать package, permission и signing identity.
- `0d82cdf6`: receiver не должен забирать audio focus у Android Auto и music app; иначе музыка останавливается.
- `84c230a1`: тяжёлую криптографию и startup work нельзя выполнять на main thread.
- `fd9a5db2`: один USB read не равен одному TLS record; нужен буфер и обработка `BUFFER_UNDERFLOW`.
- `4ccb9aff`: после restart decoder нельзя заново угадывать codec по NAL heuristic; нужно закрепить тип и ограничить restart loop.
- `b963a19`: `tcpip pin-arm` перезапускал adbd и рвал binder; также открывал unencrypted ADB listener. Этот подход не использовать.
- `d3626b8`: P2P и wireless debugging restart race делают shell-based approach нестабильным.
- `c505fe6` и `26692ab`: mini-apps и parking surface вызывают проблемы с touch, чёрным экраном и lifecycle.
- `f08b2d0` и `cc442e0`: custom YouTube player даёт crashes и stall; для первой версии использовать приложения Android Auto.
- `46756b0`: CI, unit tests и emulator полезны, но не заменяют проверку на автомобиле.

## Направления, которые лучше не повторять

1. Wireless adb через CAN/AE65: локальный разбор показывает запись только в `scos.adb.usb1`.
2. Hidden engineering menu, QR/TOTP bypass и изменения PKI/CSC: вне правил проекта.
3. MiAuto как no-install решение: нужна установка в head unit, production AION не проверен.
4. OpenCarLink как готовый stable release: source не опубликован, stable release отсутствует.
5. BYD-ADB-Unlock, Overdrive и AionAssistant для i60: другая платформа, часто нужен initial adb или platform signature.
6. Custom YouTube, mini-apps, DeX, Gboard и screen-off shell до стабилизации базового video/audio/touch.
7. Public tunnels, relays и proxies: запрещены sandbox boundary.

## Что стоит перенять

Малые коммиты с отдельной car test, отдельные состояния протокола, anonymized diagnostics без PIN/key/MAC/VIN, proper stream framing, ограниченный reconnect и остановка orphaned sessions. CI и emulator дополняют, но не заменяют car test.
