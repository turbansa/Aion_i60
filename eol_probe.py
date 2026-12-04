#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
eol_probe.py — read-only клиент заводского EOL-канала ГУ (Aion i60, T51).

EOL (End Of Line) — приёмочная станция в конце конвейера: заводской ПК
опросает ГУ по простому JSON-протоколу поверх UDP. Машина сама держит
слушающий порт и отвечает на стандартные проверочные запросы.

Этот скрипт — тот же опрос, только с ноутбука, и только чтение:
    {"msgType":"request","testCode":"6.5"}   ->  {"test-code":"6.5","msg-type":"response",
                                                  "msg-seq":"1","msg-param-size":"7",
                                                  "dev-status":{"01":"...","02":"...",...}}

Подключение:
  1. Ноутбук — статический IP 172.16.0.50, маска 255.255.255.0, на интерфейс,
     смотрящий в ГУ (обычный Ethernet, патч-корд).
  2. В инженерном меню ГУ открыть экран EOL и оставить его на переднем плане
     (канал живёт, пока открыт этот экран). Там же есть поле IP — можно вписать
     адрес ноутбука, если 172.16.0.50 неудобен.
  3. Машина на «P», зажигание ON.
  4. sudo python3 eol_probe.py             # авто-поиск ГУ в 172.16.0.0/24
     sudo python3 eol_probe.py 172.16.0.33 # или с известным IP ГУ

Только чтение. Записывающих кодов (SN/UUID, recovery, прошивки MCU,
сбросы обслуживания) в наборе нет и не должно быть.
"""

import datetime
import socket
import sys

HU_PORT = 9090

# Разрешённые коды: только диагностические запросы состояния.
SAFE = {
    "6.5":    "версии ПО (система/QNX/приборка/MCU/DSP)",
    "6.6":    "информация об изделии",
    "6.8":    "USB",
    "6.10.1": "Bluetooth",
    "6.10.2": "Wi-Fi",
    "6.12":   "GPS",
    "6.19":   "Ethernet (скорость линии)",
    "6.24":   "RTC (часы)",
    "6.25":   "температуры",
    "6.26":   "T-Box",
    "6.28":   "CAN",
}


def ts() -> str:
    return datetime.datetime.now().strftime("%H:%M:%S")


def ask(sock: socket.socket, ip: str, code: str, wait: float = 8.0) -> bool:
    req = '{"msgType":"request","testCode":"%s"}' % code
    print(f"[{ts()}] -> {ip}  {code}  ({SAFE.get(code, '?')})")
    try:
        sock.sendto(req.encode(), (ip, HU_PORT))
    except OSError as e:
        print(f"[{ts()}]    ошибка отправки: {e}")
        return False
    sock.settimeout(wait)
    got = False
    # Ответ может прийти не сразу (до ~3 с) и не одним пакетом — слушаем всё окно.
    while True:
        try:
            data, addr = sock.recvfrom(2048)
        except socket.timeout:
            break
        text = data.decode(errors="replace")
        print(f"[{ts()}] <- {addr[0]}:{addr[1]}  {text}")
        got = True
    if not got:
        print(f"[{ts()}]    ответа нет")
    return got


def discover(sock: socket.socket) -> str | None:
    """Перебор заводской подсети: ГУ отвечает на 6.19 быстрее всех."""
    print(f"[{ts()}] поиск ГУ в 172.16.0.0/24 ...")
    for i in range(1, 255):
        ip = f"172.16.0.{i}"
        try:
            sock.sendto('{"msgType":"request","testCode":"6.19"}'.encode(), (ip, HU_PORT))
        except OSError:
            continue
        sock.settimeout(0.15)
        try:
            data, addr = sock.recvfrom(2048)
            print(f"[{ts()}] найден ГУ: {addr[0]}  {data.decode(errors='replace')}")
            return addr[0]
        except socket.timeout:
            continue
    return None


def main() -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.bind(("0.0.0.0", HU_PORT))
    except OSError as e:
        print(f"не удалось занять UDP {HU_PORT}: {e}")
        print("(порт нужен, чтобы ГУ адресовал ответы на этот ноутбук)")
        sys.exit(1)

    print(f"[{ts()}] слушаю UDP {HU_PORT}; IP ноутбука должен быть 172.16.0.50/24")

    target = sys.argv[1] if len(sys.argv) > 1 else discover(sock)
    if not target:
        print("ГУ не найден. Проверь кабель и IP, или укажи IP аргументом:")
        print("  sudo python3 eol_probe.py <ip_гу>")
        sys.exit(1)

    print(f"[{ts()}] === опрос ГУ {target}, только чтение ===")
    ok = 0
    for code in SAFE:
        if ask(sock, target, code):
            ok += 1
        print()

    print(f"[{ts()}] готово: ответили {ok}/{len(SAFE)}")


if __name__ == "__main__":
    main()
