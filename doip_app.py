#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
doip_app.py — веб-панель поверх DoIP-ядра (doip.py).

Запуск:   python3 doip_app.py
Потом:    браузер -> http://localhost:8090

Всё без зависимостей (stdlib). Ядро протокола и правила безопасности — в doip.py.
"""

import contextlib
import io
import json
import os
import socket
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

import doip as core

HTML_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "doip.html")
PORT_HTTP = 8090

# ----------------------------------------------------------------------------
# Общий лог (кольцевой буфер) + состояние
# ----------------------------------------------------------------------------
class Log:
    def __init__(self, size=2000):
        self.size = size
        self.items = []           # [{"t":..., "k":kind, "m":text}]
        self.lock = threading.Lock()

    def add(self, kind, text):
        with self.lock:
            self.items.append({"t": time.strftime("%H:%M:%S"), "k": kind,
                               "m": str(text).rstrip()})
            if len(self.items) > self.size:
                del self.items[: len(self.items) - self.size]

    def since(self, idx):
        with self.lock:
            return self.items[idx:], len(self.items)

LOG = Log()

STATE = {
    "client": None,
    "safety": core.Safety(),
    "connected": False,
    "activated": False,
    "scanning": False,
    "announcing": False,
    "last_scan": [],
}
BIG_LOCK = threading.Lock()   # одна операция с машиной за раз


def run_captured(fn, *a, **kw):
    """Выполняет функцию ядра, перехватывая её print() в лог панели."""
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            result = fn(*a, **kw)
    except Exception as e:
        LOG.add("err", "ошибка: %r" % e)
        return None
    out = buf.getvalue()
    if out.strip():
        LOG.add("info", out.rstrip())
    return result


# ----------------------------------------------------------------------------
# Обёртки-операции
# ----------------------------------------------------------------------------
def op_announce(seconds=8.0):
    if STATE["announcing"]:
        LOG.add("warn", "анонсы уже идут")
        return
    STATE["announcing"] = True
    LOG.add("info", "слушаю UDP 13400 (анонсы машины) %s c ..." % seconds)

    def work():
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((core.LAPTOP_IP, core.DOIP_PORT))
            s.settimeout(1.0)
            try:
                s.sendto(core.doip_frame(core.PT_VEHICLE_IDENT_REQ, b""),
                         ("255.255.255.255", core.DOIP_PORT))
            except OSError as e:
                LOG.add("warn", "broadcast не отправился: %s" % e)
            end = time.time() + seconds
            while time.time() < end:
                try:
                    data, addr = s.recvfrom(4096)
                except socket.timeout:
                    continue
                frames, _ = core.parse_frames(data)
                for pt, pl in frames:
                    if pt == core.PT_VEHICLE_IDENT_RESP and len(pl) >= 21:
                        vin = pl[:17].decode("ascii", "replace")
                        la = struct.unpack_from("!H", pl, 17)[0]
                        ip = ".".join(str(b) for b in pl[19:23])
                        LOG.add("ok", "АНОНС: %s  VIN=%s  лог.адрес=0x%04X  DoIP=%s:%d"
                                % (addr[0], vin, la, ip, core.DOIP_PORT))
                    else:
                        LOG.add("info", "UDP %s: %s" % (addr[0], core.frame_info(pt, pl)))
            s.close()
        except Exception as e:
            LOG.add("err", "announce: %r" % e)
        finally:
            STATE["announcing"] = False
            LOG.add("info", "прослушивание анонсов завершено")
    threading.Thread(target=work, daemon=True).start()


def op_scan(ports=None):
    if STATE["scanning"]:
        LOG.add("warn", "скан уже идёт")
        return
    STATE["scanning"] = True
    LOG.add("info", "скан %s начат (порты %s) — примерно минута..."
            % (core.SUBNET, ports or core.SCAN_PORTS))

    def work():
        try:
            hits = core.scan_subnet(ports=ports)
            STATE["last_scan"] = hits
            if not hits:
                LOG.add("warn", "скан: открытых портов не найдено")
            else:
                LOG.add("ok", "скан завершён: %d открытых портов" % len(hits))
                adb = [h for h in hits if h[1] in (5555, 22)]
                if adb:
                    LOG.add("ok", "!!! НАЙДЕНЫ ОТЛАДОЧНЫЕ ПОРТЫ: %s" % adb)
        except Exception as e:
            LOG.add("err", "scan: %r" % e)
        finally:
            STATE["scanning"] = False
    threading.Thread(target=work, daemon=True).start()


def op_connect():
    if STATE["connected"]:
        LOG.add("warn", "уже подключены")
        return
    LOG.add("info", "подключаюсь к %s:%d ..." % (core.GATEWAY_IP, core.DOIP_PORT))
    try:
        c = core.DoIPClient(host=core.GATEWAY_IP, verbose=False)
        c.connect()
        ok, why = c.routing_activation()
        STATE["client"] = c
        STATE["connected"] = True
        STATE["activated"] = ok
        LOG.add("ok" if ok else "err",
                "routing activation: %s" % why + ("" if ok else " — UDS-команды не примутся"))
    except Exception as e:
        STATE["connected"] = False
        LOG.add("err", "подключение не удалось: %r" % e)


def op_disconnect():
    c = STATE["client"]
    if c:
        try:
            c.close()
        except Exception:
            pass
    STATE["client"] = None
    STATE["connected"] = False
    STATE["activated"] = False
    LOG.add("info", "отключено")


def op_uds(uds_hex, label=None):
    c = STATE["client"]
    if not c or not STATE["activated"]:
        LOG.add("err", "нет активной сессии — сначала «Подключить»")
        return
    try:
        uds = bytes.fromhex(uds_hex)
    except ValueError:
        LOG.add("err", "hex некорректен: %r" % uds_hex)
        return
    ok, why = STATE["safety"].allow_write(uds)
    if not ok:
        LOG.add("safety", "ЗАПРЕЩЕНО: %s" % why)
        return
    if not STATE["safety"].check_cooldown():
        LOG.add("safety", "cooldown активен — команда не отправлена")
        return
    LOG.add("tx", ">> %s  %s" % (uds.hex().upper(), label or ""))
    try:
        resp, err = c.diag_send(uds, timeout=6.0)
    except Exception as e:
        LOG.add("err", "соединение потеряно: %r" % e)
        STATE["connected"] = False
        STATE["activated"] = False
        return
    if err:
        LOG.add("err", "<< %s" % err)
        return
    LOG.add("rx", "<< %s  |  %s" % (resp.hex().upper(), core.uds_name(resp)))
    if resp[:1] == b"\x7F" and len(resp) >= 3 and resp[2] in (0x36, 0x37):
        STATE["safety"].trigger_cooldown()
    if resp[:1] == b"\x62" and len(resp) >= 3:
        STATE["safety"].note_backup(resp[1:3])


def op_backup(did_hex, out="backup_did.json"):
    c = STATE["client"]
    if not c or not STATE["activated"]:
        LOG.add("err", "нет активной сессии — сначала «Подключить»")
        return
    try:
        did = bytes.fromhex(did_hex)
    except ValueError:
        LOG.add("err", "DID некорректен: %r" % did_hex)
        return
    LOG.add("tx", ">> 22 %s (бэкап DID)" % did_hex.upper())
    try:
        resp, err = c.diag_send(bytes.fromhex("22") + did, timeout=10.0)
    except Exception as e:
        LOG.add("err", "соединение потеряно: %r" % e)
        return
    if err or resp is None or resp[:1] != b"\x62":
        LOG.add("err", "бэкап не удался: %s" % (err or (resp.hex() if resp else "нет ответа")))
        return
    rec = {"did": did_hex, "hex": resp[3:].hex().upper(),
           "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    mode = "a" if os.path.exists("backup_did.json") else "w"
    with open(out, mode) as f:
        f.write(json.dumps(rec) + "\n")
    STATE["safety"].note_backup(did)
    LOG.add("ok", "бэкап DID %s: %d байт -> %s" % (did_hex.upper(), len(resp) - 3, out))


# ----------------------------------------------------------------------------
# HTTP-сервер
# ----------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # тихий

    def _json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path in ("/", "/index.html"):
            try:
                with open(HTML_PATH, "rb") as f:
                    body = f.read()
            except OSError:
                self._json({"error": "doip.html не найден"}, 500)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif u.path == "/api/log":
            q = parse_qs(u.query)
            since = int(q.get("since", ["0"])[0])
            items, total = LOG.since(since)
            self._json({"items": items, "total": total, "state": self._state()})
        elif u.path == "/api/status":
            self._json(self._state())
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        if urlparse(self.path).path != "/api":
            self._json({"error": "not found"}, 404)
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            req = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            self._json({"error": "bad json"}, 400)
            return
        action = req.get("action", "")
        with BIG_LOCK:
            if action == "announce":
                op_announce(float(req.get("seconds", 8)))
                self._json({"ok": True})
            elif action == "scan":
                op_scan()
                self._json({"ok": True})
            elif action == "connect":
                op_connect()
                self._json({"ok": True})
            elif action == "disconnect":
                op_disconnect()
                self._json({"ok": True})
            elif action == "uds":
                op_uds(req.get("hex", ""), req.get("label"))
                self._json({"ok": True})
            elif action == "backup":
                op_backup(req.get("did", "0100"))
                self._json({"ok": True})
            elif action == "preset":
                self._preset(req.get("preset", ""))
                self._json({"ok": True})
            else:
                self._json({"error": "unknown action"}, 400)

    def _preset(self, name):
        presets = {
            "session3":  ("1003", "расширенная сессия"),
            "keepalive": ("3E00", "keepalive"),
            "sec1":      ("2701", "запрос seed"),
            "engmenu":   ("31012B00", "инженерное меню"),
            "adb_on":    ("3101AE6501", "ADB usb1 ВКЛ"),
            "adb_off":   ("3101AE6500", "ADB usb1 ВЫКЛ"),
            "usbupdate": ("3101AEB101", "USB Update"),
        }
        if name in presets:
            h, label = presets[name]
            op_uds(h, label)
        else:
            LOG.add("err", "неизвестный preset: %s" % name)

    def _state(self):
        c = STATE["client"]
        return {
            "connected": STATE["connected"],
            "activated": STATE["activated"],
            "scanning": STATE["scanning"],
            "announcing": STATE["announcing"],
            "gateway": core.GATEWAY_IP,
            "target": "0x%04X" % (c.target if c else core.TARGET_ADDR),
            "cooldown": max(0.0, STATE["safety"].cooldown_until - time.time()),
            "backed_up": sorted(h.hex().upper() for h in STATE["safety"].backed_up),
            "last_scan": STATE["last_scan"],
        }


def main():
    print("Панель: http://localhost:%d   (ядро: doip.py)" % PORT_HTTP)
    print("МАШИНА НА «P». Правила безопасности — в коде doip.py.")
    srv = ThreadingHTTPServer(("127.0.0.1", PORT_HTTP), Handler)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        op_disconnect()


if __name__ == "__main__":
    main()
