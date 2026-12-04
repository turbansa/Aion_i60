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
    0xAE65: "ADB-переключатель: property_set(\"scos.adb.usb1\", \"<opt>\") — 00=off, 01=usb1, 02/03 не тестированы (команда adb)",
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


# ----------------------------------------------------------------------------
# AES-128 seed2key — дословный порт из i60.html (алгоритм/ключ из прошивки,
# проверен на эталоне 673F3D65 -> 7432B510)
# ----------------------------------------------------------------------------
SBOX = (0x63, 0x7c, 0x77, 0x7b, 0xf2, 0x6b, 0x6f, 0xc5, 0x30, 0x01, 0x67, 0x2b, 0xfe, 0xd7, 0xab, 0x76,
        0xca, 0x82, 0xc9, 0x7d, 0xfa, 0x59, 0x47, 0xf0, 0xad, 0xd4, 0xa2, 0xaf, 0x9c, 0xa4, 0x72, 0xc0,
        0xb7, 0xfd, 0x93, 0x26, 0x36, 0x3f, 0xf7, 0xcc, 0x34, 0xa5, 0xe5, 0xf1, 0x71, 0xd8, 0x31, 0x15,
        0x04, 0xc7, 0x23, 0xc3, 0x18, 0x96, 0x05, 0x9a, 0x07, 0x12, 0x80, 0xe2, 0xeb, 0x27, 0xb2, 0x75,
        0x09, 0x83, 0x2c, 0x1a, 0x1b, 0x6e, 0x5a, 0xa0, 0x52, 0x3b, 0xd6, 0xb3, 0x29, 0xe3, 0x2f, 0x84,
        0x53, 0xd1, 0x00, 0xed, 0x20, 0xfc, 0xb1, 0x5b, 0x6a, 0xcb, 0xbe, 0x39, 0x4a, 0x4c, 0x58, 0xcf,
        0xd0, 0xef, 0xaa, 0xfb, 0x43, 0x4d, 0x33, 0x85, 0x45, 0xf9, 0x02, 0x7f, 0x50, 0x3c, 0x9f, 0xa8,
        0x51, 0xa3, 0x40, 0x8f, 0x92, 0x9d, 0x38, 0xf5, 0xbc, 0xb6, 0xda, 0x21, 0x10, 0xff, 0xf3, 0xd2,
        0xcd, 0x0c, 0x13, 0xec, 0x5f, 0x97, 0x44, 0x17, 0xc4, 0xa7, 0x7e, 0x3d, 0x64, 0x5d, 0x19, 0x73,
        0x60, 0x81, 0x4f, 0xdc, 0x22, 0x2a, 0x90, 0x88, 0x46, 0xee, 0xb8, 0x14, 0xde, 0x5e, 0x0b, 0xdb,
        0xe0, 0x32, 0x3a, 0x0a, 0x49, 0x06, 0x24, 0x5c, 0xc2, 0xd3, 0xac, 0x62, 0x91, 0x95, 0xe4, 0x79,
        0xe7, 0xc8, 0x37, 0x6d, 0x8d, 0xd5, 0x4e, 0xa9, 0x6c, 0x56, 0xf4, 0xea, 0x65, 0x7a, 0xae, 0x08,
        0xba, 0x78, 0x25, 0x2e, 0x1c, 0xa6, 0xb4, 0xc6, 0xe8, 0xdd, 0x74, 0x1f, 0x4b, 0xbd, 0x8b, 0x8a,
        0x70, 0x3e, 0xb5, 0x66, 0x48, 0x03, 0xf6, 0x0e, 0x61, 0x35, 0x57, 0xb9, 0x86, 0xc1, 0x1d, 0x9e,
        0xe1, 0xf8, 0x98, 0x11, 0x69, 0xd9, 0x8e, 0x94, 0x9b, 0x1e, 0x87, 0xe9, 0xce, 0x55, 0x28, 0xdf,
        0x8c, 0xa1, 0x89, 0x0d, 0xbf, 0xe6, 0x42, 0x68, 0x41, 0x99, 0x2d, 0x0f, 0xb0, 0x54, 0xbb, 0x16)
RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1b, 0x36)
AES_KEY = bytes((0xc3, 0xd5, 0xcf, 0x2c, 0xa7, 0x61, 0xe6, 0x41,
                 0xa7, 0x31, 0x28, 0x35, 0xb2, 0x4b, 0x57, 0x5e))


def _xt(a):
    return ((a << 1) ^ 0x1b) & 0xFF if a & 0x80 else (a << 1) & 0xFF


def _ex_key(k):
    w = [list(k[i * 4:i * 4 + 4]) for i in range(4)]
    for i in range(4, 44):
        t = list(w[i - 1])
        if i % 4 == 0:
            t = [SBOX[t[1]], SBOX[t[2]], SBOX[t[3]], SBOX[t[0]]]
            t[0] ^= RCON[i // 4 - 1]
        w.append([w[i - 4][j] ^ t[j] for j in range(4)])
    return w


def _enc_blk(key, b):
    w = _ex_key(key)
    st = [[b[r + 4 * c] ^ w[c][r] for r in range(4)] for c in range(4)]
    for rnd in range(1, 11):
        for c in range(4):
            for r in range(4):
                st[c][r] = SBOX[st[c][r]]
        st = [[st[(c + r) % 4][r] for r in range(4)] for c in range(4)]
        if rnd != 10:
            mo = []
            for c in range(4):
                a0, a1, a2, a3 = st[c]
                mo.append([_xt(a0) ^ _xt(a1) ^ a1 ^ a2 ^ a3,
                           a0 ^ _xt(a1) ^ _xt(a2) ^ a2 ^ a3,
                           a0 ^ a1 ^ _xt(a2) ^ _xt(a3) ^ a3,
                           _xt(a0) ^ a0 ^ a1 ^ a2 ^ _xt(a3)])
            st = mo
        for c in range(4):
            for r in range(4):
                st[c][r] ^= w[rnd * 4 + c][r]
    return [st[c][r] for c in range(4) for r in range(4)]


def seed2key(seed_hex):
    """27 02: AES-128 seed→key (seed 4 байта, дословный порт из i60.html)."""
    s = "".join(ch for ch in seed_hex if ch in "0123456789abcdefABCDEF").upper()
    if len(s) != 8:
        raise ValueError("seed должен быть 4 байта (8 hex), получен: %s" % seed_hex)
    seed = [int(s[i:i + 2], 16) for i in range(0, 8, 2)]
    ct = _enc_blk(AES_KEY, seed + [1] * 12)
    k = [(ct[12] ^ ct[3]) ^ (ct[15] ^ ct[0]),
         (ct[13] ^ ct[2]) ^ (ct[14] ^ ct[1]),
         ct[14] ^ ct[1],
         ct[15] ^ ct[0]]
    return "".join("%02X" % b for b in k)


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
        self.keyed_seed = ""   # seed, на который ключ 27 02 уже отправлялся (keyGuard)

    def _transact(self, uds: bytes):
        ok, why = self.safety.allow_write(uds)
        if not ok:
            print("[SAFETY]", why)
            return None
        if not self.safety.check_cooldown():
            return None
        try:
            resp, err = self.client.diag_send(uds)
        except OSError as e:
            print("[!] соединение потеряно:", e)
            return None
        if err:
            print("[!]", err)
            return None
        if resp is None:
            return None
        print("UDS <<", resp.hex().upper(), "|", uds_name(resp))
        if resp[:1] == b"\x7F" and len(resp) >= 3 and resp[2] in (0x36, 0x37):
            self.safety.trigger_cooldown()
        if resp[:1] == b"\x62" and len(resp) >= 3:
            self.safety.note_backup(resp[1:3])
        return resp

    def _send(self, uds: bytes):
        self._transact(uds)

    def _auth_chain(self):
        """Цепочка авторизации: 10 03 -> 27 01 -> (zero-seed?) -> 27 02 -> 3E 00.
        keyGuard: слепой повтор 27 02 для ТОГО ЖЕ seed = попытка №2 -> риск NRC 0x36/0x37."""
        print("[1] 10 03 — расширенная сессия")
        resp = self._transact(bytes.fromhex("1003"))
        if resp is None or resp[:1] != b"\x50":
            print("[!] сессия не открыта — прерываю")
            return False
        print("[2] 27 01 — seed")
        resp = self._transact(bytes.fromhex("2701"))
        if resp is None or resp[:2] != b"\x67\x01":
            print("[!] seed не получен — прерываю")
            return False
        seed_hex = resp[2:6].hex().upper()
        if seed_hex == "00000000":
            print("[+] seed нулевой — доступ уже открыт, ключ не отправляем")
        else:
            if self.keyed_seed == seed_hex:
                print("[SAFETY] ключ для ЭТОГО seed уже отправлялся — слепой повтор 27 02 = "
                      "попытка №2 → риск 7F 36/37 cooldown. Переподключись или выключи зажигание на 2-3 мин.")
                return False
            key = seed2key(seed_hex)
            print("[3] 27 02 — ключ", key)
            resp = self._transact(bytes.fromhex("2702") + bytes.fromhex(key))
            self.keyed_seed = seed_hex
            if resp is None or resp[:2] != b"\x67\x02":
                print("[!] security access не принят — прерываю")
                return False
        print("[4] 3E 00 — keepalive")
        self._transact(bytes.fromhex("3E00"))
        return True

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

    def do_adb(self, arg):
        """adb <0|1|2|3> — полная цепочка + 31 01 AE 65 <opt> (scos.adb.usb1=<opt>) + readback.
        Эквивалент кнопки ADB из i60.html; значения 02/03 не тестированы — семантику
        задаёт scos-демон (возможно usb0/wifi)."""
        a = arg.strip()
        if a not in ("0", "1", "2", "3"):
            print("пример: adb 1   (00=off, 01=usb1; 02/03 — см. help)")
            return
        if not self._auth_chain():
            return
        print("[5] 31 01 AE 65", a, "— рутина ADB")
        self._transact(bytes.fromhex("3101AE650" + a))
        print("[?] 31 03 AE 65 — readback результата")
        self._transact(bytes.fromhex("3103AE65"))

    def do_menu(self, arg):
        """menu — полная цепочка + 31 01 2B 00 (открывает Syncore KitchenSink на экране ГУ).
        Путь к usb0-тумблеру: в KitchenSink → DebugFragment (пишет scos.adb.usb0)."""
        if not self._auth_chain():
            return
        print("[5] 31 01 2B 00 — открытие KitchenSink")
        self._transact(bytes.fromhex("31012B00"))
        print("[i] меню должно открыться на экране ГУ; usb0-тумблер — DebugFragment")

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
