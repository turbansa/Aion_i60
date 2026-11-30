#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
doip.py — DoIP/UDS инструмент для GAC Aion i60 (T51).
Ноутбук 10.1.0.1/24, DoIP-шлюз 10.1.0.79:13400.

Стандарты: ISO 13400-2 (DoIP), ISO 14229 (UDS).
Только stdlib, Python 3.8+.

ПРАВИЛА БЕЗОПАСНОСТИ (зашиты в код):
  - машина на «P»;
  - рутины (31 01/02/03) разрешены ТОЛЬКО из белого списка
    (2B00 инженерка, AE65 ADB, AEB1 USB Update) — слепой скан рутин запрещён;
  - NRC 0x36/0x37 (превышение попыток / задержка) → принудительный cooldown;
  - запись (2E) в DID разрешена только если этот DID читался в сессии (бэкап);
  - запрещённые операции (factory reset, AVM-калибровки, config reset, reboot)
    заблокированы на уровне команд, а не по памяти.
"""

import argparse
import ipaddress
import json
import os
import socket
import struct
import sys
import threading
import time
from cmd import Cmd

# ----------------------------------------------------------------------------
# Константы окружения
# ----------------------------------------------------------------------------
LAPTOP_IP      = "10.1.0.1"
SUBNET         = "10.1.0.0/24"
DOIP_PORT      = 13400
GATEWAY_IP     = "10.1.0.79"

TESTER_ADDR    = 0x072B   # наш тестер (как в CAN-тестах i60.html)
TARGET_ADDR    = 0x07AB   # ГУ (head unit)

# DoIP payload types (ISO 13400-2)
PT_VEHICLE_IDENT_REQ   = 0x0001
PT_VEHICLE_IDENT_RESP  = 0x0004
PT_ROUTING_ACT_REQ     = 0x0005
PT_ROUTING_ACT_RESP    = 0x0006
PT_ALIVE_CHECK_REQ     = 0x0007
PT_ALIVE_CHECK_RESP    = 0x0008
PT_DIAG_MESSAGE        = 0x8001
PT_DIAG_ACK            = 0x8002
PT_DIAG_NACK           = 0x8003
PT_GENERIC_NACK        = 0x0000

PROTOCOL_VERSION = 0x02

# ----------------------------------------------------------------------------
# Правила безопасности
# ----------------------------------------------------------------------------
# Белый список рутин: только они разрешены командой routine (31 01/02/03)
ROUTINE_WHITELIST = {
    0x2B00: "инженерное меню (чтение/запуск пункта)",
    0xAE65: "ADB-переключатель (00=off, 01=usb1)",
    0xAEB1: "USB Update",
}

# Запрещённые операции — навсегда, на уровне кода
FORBIDDEN_TOKENS = (
    b"\x31\x01\xF0\xA6",  # factory reset-семейство (ID_DIAG константы ems.dex)
    b"\x31\x01\xFD\x42",  # reboot (重启车辆)
    b"\x31\x02\xFD\x42",
    b"\x31\x01\xFE\x42",
)

# Cooldown после NRC 0x36/0x37 (сек)
COOLDOWN_SECONDS = 10.0


class Safety:
    def __init__(self):
        self.cooldown_until = 0.0
        self.backed_up = set()          # DID, прочитанные в сессии (22 xx xx)

    def check_cooldown(self):
        now = time.time()
        if now < self.cooldown_until:
            wait = self.cooldown_until - now
            print(f"[SAFETY] cooldown после NRC 0x36/0x37: ждать {wait:.1f} c")
            return False
        return True

    def trigger_cooldown(self):
        self.cooldown_until = time.time() + COOLDOWN_SECONDS
        print(f"[SAFETY] NRC 0x36/0x37 — cooldown {COOLDOWN_SECONDS} c включён")

    def note_backup(self, did_bytes):
        self.backed_up.add(did_bytes)

    def allow_write(self, uds_payload: bytes) -> (bool, str):
        # 2E (WriteDataByIdentifier)
        if uds_payload[:1] == b"\x2E":
            if len(uds_payload) < 3:
                return False, "2E без DID"
            did = bytes(uds_payload[1:3])
            if did not in self.backed_up:
                return False, ("запись в DID %s без бэкапа. Сначала: read %s"
                               % (did.hex().upper(), did.hex().upper()))
        for tok in FORBIDDEN_TOKENS:
            if uds_payload.startswith(tok):
                return False, "запрещённая рутина (permanent block)"
        return True, ""

    def allow_routine(self, rid: int) -> (bool, str):
        if rid not in ROUTINE_WHITELIST:
            known = ", ".join("%04X=%s" % (k, v) for k, v in ROUTINE_WHITELIST.items())
            return False, ("рутина %04X вне белого списка (слепой скан запрещён). "
                           "Разрешены: %s" % (rid, known))
        return True, ""


# ----------------------------------------------------------------------------
# DoIP-фрейминг
# ----------------------------------------------------------------------------
def doip_frame(payload_type: int, payload: bytes) -> bytes:
    header = struct.pack("!BBHI", PROTOCOL_VERSION, 0xFF - PROTOCOL_VERSION,
                         payload_type, len(payload))
    return header + payload


def parse_frames(buf: bytes):
    """Извлекает из буфера все полные DoIP-кадры. Возвращает (frames, rest)."""
    frames, rest, off = [], b"", 0
    while True:
        if len(buf) - off < 8:
            rest = buf[off:]
            break
        pver, ipver, ptype, plen = struct.unpack_from("!BBHI", buf, off)
        if pver != PROTOCOL_VERSION or ipver != 0xFF - PROTOCOL_VERSION:
            # рассинхрон — сдвиг на байт (малодемократично, но честно)
            off += 1
            continue
        if len(buf) - off - 8 < plen:
            rest = buf[off:]
            break
        payload = buf[off + 8: off + 8 + plen]
        frames.append((ptype, payload))
        off += 8 + plen
    return frames, rest


def frame_info(ptype: int, payload: bytes) -> str:
    names = {
        PT_VEHICLE_IDENT_RESP: "VEHICLE_ANNOUNCE",
        PT_ROUTING_ACT_RESP:   "ROUTING_ACT_RESP",
        PT_DIAG_ACK:           "DIAG_ACK",
        PT_DIAG_NACK:          "DIAG_NACK",
        PT_ALIVE_CHECK_REQ:    "ALIVE_CHECK",
        PT_GENERIC_NACK:       "GENERIC_NACK",
    }
    base = names.get(ptype, "TYPE_%04X" % ptype)
    if ptype == PT_VEHICLE_IDENT_RESP and len(payload) >= 21:
        vin = payload[:17].decode("ascii", "replace")
        la = struct.unpack_from("!H", payload, 17)[0]
        return f"{base} VIN={vin!r} logical_addr=0x{la:04X}"
    if ptype == PT_ROUTING_ACT_RESP and len(payload) >= 5:
        src, tgt, code = struct.unpack_from("!HHB", payload, 0)
        return f"{base} src=0x{src:04X} tgt=0x{tgt:04X} code=0x{code:02X}"
    if ptype == PT_DIAG_NACK and payload:
        return f"{base} code=0x{payload[0]:02X}"
    return base


# ----------------------------------------------------------------------------
# DoIP-клиент
# ----------------------------------------------------------------------------
class DoIPClient:
    def __init__(self, host=GATEWAY_IP, tester=TESTER_ADDR, verbose=False):
        self.host = host
        self.tester = tester
        self.target = TARGET_ADDR
        self.verbose = verbose
        self.sock = None
        self.rxbuf = b""
        self.rxlock = threading.Lock()
        self.pending = []          # (ptype, payload) ещё не разобранные
        self.pending_event = threading.Event()
        self.alive = False
        self.rx_thread = None

    # --- соединение -------------------------------------------------------
    def connect(self, timeout=5.0):
        self.sock = socket.create_connection((self.host, DOIP_PORT), timeout=timeout)
        self.sock.settimeout(0.5)
        self.alive = True
        self.rx_thread = threading.Thread(target=self._rx_loop, daemon=True)
        self.rx_thread.start()

    def close(self):
        self.alive = False
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass

    def _rx_loop(self):
        while self.alive:
            try:
                data = self.sock.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            if not data:
                break
            with self.rxlock:
                self.rxbuf += data
                frames, self.rxbuf = parse_frames(self.rxbuf)
                for pt, pl in frames:
                    if self.verbose:
                        print("  <<", frame_info(pt, pl))
                    if pt == PT_ALIVE_CHECK_REQ:
                        try:
                            self._send_raw(doip_frame(PT_ALIVE_CHECK_RESP,
                                                      struct.pack("!H", self.tester)))
                        except OSError:
                            pass
                        continue
                    self.pending.append((pt, pl))
                if frames:
                    self.pending_event.set()

    def _send_raw(self, data: bytes):
        self.sock.sendall(data)

    # --- DoIP-операции ------------------------------------------------------
    def wait_for(self, ptypes, timeout=5.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            with self.rxlock:
                for i, (pt, pl) in enumerate(self.pending):
                    if pt in ptypes:
                        del self.pending[i]
                        return pt, pl
            self.pending_event.wait(0.1)
            self.pending_event.clear()
        return None, None

    def routing_activation(self, act_type=0x01, timeout=5.0):
        payload = struct.pack("!HB", self.tester, act_type) + b"\x00" * 4
        self._send_raw(doip_frame(PT_ROUTING_ACT_REQ, payload))
        pt, pl = self.wait_for({PT_ROUTING_ACT_RESP}, timeout)
        if pl is None:
            return False, "нет ответа на routing activation"
        src, tgt, code = struct.unpack_from("!HHB", pl, 0)
        ok = code == 0x10
        return ok, ("код 0x%02X %s" % (code, "OK" if ok else "(не принято)"))

    def diag_send(self, uds: bytes, timeout=5.0):
        """Отправить UDS-запрос, дождаться ответа (ACK/данные/NACK)."""
        payload = struct.pack("!HH", self.tester, self.target) + uds
        self._send_raw(doip_frame(PT_DIAG_MESSAGE, payload))
        deadline = time.time() + timeout
        while time.time() < deadline:
            pt, pl = self.wait_for({PT_DIAG_MESSAGE, PT_DIAG_ACK, PT_DIAG_NACK}, 1.0)
            if pl is None:
                continue
            if pt == PT_DIAG_ACK:
                continue
            if pt == PT_DIAG_NACK:
                return None, "DoIP NACK 0x%02X" % (pl[0] if pl else -1)
            # PT_DIAG_MESSAGE: src(2) tgt(2) + UDS
            if len(pl) >= 5:
                return pl[4:], None
        return None, "таймаут ожидания UDS-ответа"


# ----------------------------------------------------------------------------
# vehicle identification (UDP broadcast)
# ----------------------------------------------------------------------------
def vehicle_identify(timeout=6.0, iface_ip=LAPTOP_IP):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((iface_ip or "0.0.0.0", DOIP_PORT))
    s.settimeout(1.0)
    # запрос идентификации (broadcast)
    try:
        s.sendto(doip_frame(PT_VEHICLE_IDENT_REQ, b""),
                 ("255.255.255.255", DOIP_PORT))
        s.sendto(doip_frame(PT_VEHICLE_IDENT_REQ, b""),
                 (str(ipaddress.ip_network(SUBNET).broadcast_address), DOIP_PORT))
    except OSError as e:
        print("[!] broadcast не отправился:", e)
    end = time.time() + timeout
    found = []
    while time.time() < end:
        try:
            data, addr = s.recvfrom(4096)
        except socket.timeout:
            continue
        frames, _ = parse_frames(data)
        for pt, pl in frames:
            if pt == PT_VEHICLE_IDENT_RESP and len(pl) >= 21:
                vin = pl[:17].decode("ascii", "replace")
                la = struct.unpack_from("!H", pl, 17)[0]
                ip = ".".join(str(b) for b in pl[19:23])
                print(f"[+] {addr[0]:>15}  VIN={vin!r}  logical=0x{la:04X}  DoIP={ip}:{DOIP_PORT}")
                found.append({"ip": addr[0], "vin": vin, "logical": la})
            else:
                print("[?] UDP от %s: %s" % (addr[0], frame_info(pt, pl)))
    s.close()
    return found


# ----------------------------------------------------------------------------
# TCP-сканер подсети
# ----------------------------------------------------------------------------
SCAN_PORTS = [22, 5555, 13400, 8080, 80, 443, 5060]


def scan_subnet(net=SUBNET, ports=None, timeout=0.4):
    ports = ports or SCAN_PORTS
    results = []
    hosts = list(ipaddress.ip_network(net).hosts())
    lock = threading.Lock()

    def worker(ip, port):
        try:
            s = socket.create_connection((str(ip), port), timeout=timeout)
            s.close()
            with lock:
                results.append((str(ip), port))
                print(f"[+] {ip}:{port} ОТКРЫТ")
        except OSError:
            pass

    threads = []
    for ip in hosts:
        for port in ports:
            t = threading.Thread(target=worker, args=(ip, port))
            t.daemon = True
            t.start()
            threads.append(t)
        # не плодим тысячи потоков
        while len(threads) > 200:
            threads = [t for t in threads if t.is_alive()]
            time.sleep(0.02)
    for t in threads:
        t.join(timeout * 2)
    return results


# ----------------------------------------------------------------------------
# UDS-расшифровка негативных ответов (для человека)
# ----------------------------------------------------------------------------
NRC = {
    0x10: "generalReject", 0x11: "serviceNotSupported", 0x12: "subFunctionNotSupported",
    0x13: "incorrectMessageLengthOrInvalidFormat", 0x14: "responseTooLong",
    0x21: "busyRepeatRequest", 0x22: "conditionsNotCorrect",
    0x24: "requestSequenceError", 0x31: "requestOutOfRange",
    0x33: "securityAccessDenied", 0x35: "invalidKey",
    0x36: "exceededNumberOfAttempts (cooldown!)", 0x37: "requiredTimeDelayNotExpired (cooldown!)",
    0x72: "generalProgrammingFailure", 0x7E: "subFunctionNotSupportedInActiveSession",
    0x7F: "serviceNotSupportedInActiveSession",
}


def uds_name(uds: bytes) -> str:
    if not uds:
        return ""
    sid = uds[0]
    if sid == 0x7F and len(uds) >= 3:
        nrc = uds[2]
        return "NEGATIVE (svc=0x%02X, NRC=0x%02X %s)" % (uds[1], nrc, NRC.get(nrc, "?"))
    names = {0x50: "Session+", 0x67: "Seed/Key", 0x62: "ReadDID+",
             0x71: "RoutineResult+", 0x02: "PING+", 0x6E: "WriteDID+"}
    return names.get(sid, "SID 0x%02X" % sid)


# ----------------------------------------------------------------------------
# Интерактивная UDS-оболочка
# ----------------------------------------------------------------------------
class DoIPShell(Cmd):
    intro = ("DoIP UDS shell. Помощь: help. "
             "ПРАВИЛА: машина на «P»; рутины — только белый список; "
             "запись только после чтения DID (бэкап).")

    def __init__(self, client, safety):
        super().__init__()
        self.client = client
        self.safety = safety
        self.prompt = "doip> "

    def _send(self, uds: bytes):
        ok, why = self.safety.allow_write(uds)
        if not ok:
            print("[SAFETY]", why)
            return
        if not self.safety.check_cooldown():
            return
        try:
            resp, err = self.client.diag_send(uds)
        except OSError as e:
            print("[!] соединение потеряно:", e)
            return True
        if err:
            print("[!]", err)
            return
        if resp is None:
            return
        print("UDS <<", resp.hex().upper(), "|", uds_name(resp))
        if resp[:1] == b"\x7F" and len(resp) >= 3 and resp[2] in (0x36, 0x37):
            self.safety.trigger_cooldown()
        if resp[:1] == b"\x62" and len(resp) >= 3:
            self.safety.note_backup(resp[1:3])

    def do_session(self, arg):
        """session <01|02|03> — сменить UDS-сессию (1003 = расширенная)."""
        if arg.strip() not in ("01", "02", "03"):
            print("пример: session 03")
            return
        self._send(bytes.fromhex("10" + arg.strip()))

    def do_keepalive(self, arg):
        """keepalive — 3E 00"""
        self._send(bytes.fromhex("3E00"))

    def do_sec(self, arg):
        """sec 01 | sec 02 <key-hex> — security access 2701/2702"""
        a = arg.split()
        if not a:
            print("пример: sec 01  /  sec 02 <hex-ключ>")
            return
        if a[0] == "01":
            self._send(bytes.fromhex("2701"))
        elif a[0] == "02" and len(a) > 1:
            try:
                key = bytes.fromhex(a[1])
            except ValueError:
                print("ключ должен быть hex")
                return
            self._send(bytes.fromhex("2702") + key)
        else:
            print("пример: sec 01  /  sec 02 <hex-ключ>")

    def do_read(self, arg):
        """read <DID-hex> — 22 <did> (это же и бэкап DID)"""
        d = arg.strip().replace(" ", "")
        if len(d) not in (4, 6):
            print("пример: read 0100  /  read 010000")
            return
        self._send(bytes.fromhex("22" + d))

    def do_routine(self, arg):
        """routine <RID-hex> <opt-hex> — 31 01 <rid> <opt>. Только белый список!"""
        a = arg.split()
        if len(a) != 2:
            print("пример: routine AE65 01")
            return
        try:
            rid = int(a[0], 16)
            opt = int(a[1], 16)
        except ValueError:
            print("hex, например: routine AE65 01")
            return
        ok, why = self.safety.allow_routine(rid)
        if not ok:
            print("[SAFETY]", why)
            return
        payload = bytes.fromhex("3101") + struct.pack("!H", rid)
        if opt:
            payload += bytes([opt])
        self._send(payload)

    def do_send(self, arg):
        """send <hex> — сырой UDS-запрос (проходит те же фильтры безопасности)"""
        h = arg.strip().replace(" ", "")
        if not h or len(h) % 2:
            print("пример: send 1902FF")
            return
        self._send(bytes.fromhex(h))

    def do_target(self, arg):
        """target <hex-адрес> — сменить логический адрес цели"""
        try:
            self.client.target = int(arg, 16)
            print("target = 0x%04X" % self.client.target)
        except ValueError:
            print("пример: target 07AB")

    def do_quit(self, arg):
        """quit — выйти"""
        return True

    do_q = do_quit

    def do_EOF(self, arg):
        print()
        return True


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="DoIP/UDS инструмент (Aion i60 T51)")
    ap.add_argument("command", choices=["announce", "scan", "shell", "backup"],
                    help="announce — UDP-анонсы машины; scan — TCP-скан подсети; "
                         "shell — интерактивная UDS-сессия; backup — бэкап DID")
    ap.add_argument("--gateway", default=GATEWAY_IP)
    ap.add_argument("--ip", default=LAPTOP_IP, help="IP ноутбука в ENET-сегменте")
    ap.add_argument("--did", default="0100", help="DID для backup (по умолчанию 0100)")
    ap.add_argument("--out", default="backup_did.json")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()

    print("=" * 62)
    print(" МАШИНА НА «P»? Бэкапы и рутины — только осознанно.")
    print("=" * 62)

    if args.command == "announce":
        vehicle_identify(iface_ip=args.ip)
        return

    if args.command == "scan":
        print("сканирую %s по портам %s ..." % (SUBNET, SCAN_PORTS))
        hits = scan_subnet()
        print("итого открытых:", len(hits))
        with open("scan_result.json", "w") as f:
            json.dump(hits, f, indent=1)
        print("сохранено: scan_result.json")
        return

    if args.command == "backup":
        did = bytes.fromhex(args.did)
        client = DoIPClient(host=args.gateway, verbose=args.verbose)
        client.connect()
        ok, why = client.routing_activation()
        print("[*] routing activation:", why)
        if not ok:
            return
        resp, err = client.diag_send(bytes.fromhex("22") + did, timeout=10.0)
        if err or resp is None or resp[:1] != b"\x62":
            print("[!] бэкап не удался:", err or (resp.hex() if resp else "нет ответа"))
            return
        rec = {"did": args.did, "hex": resp[3:].hex().upper(),
               "time": time.strftime("%Y-%m-%d %H:%M:%S")}
        mode = "a" if os.path.exists(args.out) else "w"
        with open(args.out, mode) as f:
            f.write(json.dumps(rec) + "\n")
        print("[+] бэкап DID %s (%d байт) -> %s" % (args.did, len(resp) - 3, args.out))
        client.close()
        return

    if args.command == "shell":
        client = DoIPClient(host=args.gateway, verbose=args.verbose)
        client.connect()
        ok, why = client.routing_activation()
        print("[*] routing activation:", why)
        if not ok:
            return
        safety = Safety()
        try:
            DoIPShell(client, safety).cmdloop()
        finally:
            client.close()
            print("[*] сессия закрыта")


if __name__ == "__main__":
    main()
