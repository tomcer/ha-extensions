#!/usr/bin/env python3
"""Waveshare Modbus POE ETH Relay (B) — minimal CLI (Modbus RTU over TCP, stdlib only).

Used from Home Assistant (shell_command / command_line). Deploy: /config/scripts/ws_relay.py

  ws_relay.py [--conf PATH] status            -> JSON {"coils":"10000000","ch1":1,...,"di":"00000000"}
  ws_relay.py [--conf PATH] pulse CH SECONDS  -> relay ON, auto-OFF after SECONDS (flash-on, watchdog)
  ws_relay.py [--conf PATH] on CH             -> relay ON permanently (manual tests only)
  ws_relay.py [--conf PATH] off CH            -> relay OFF (also cancels a running pulse)

Config file (default /config/scripts/ws_relay.conf): HOST=..., PORT=4196, SLAVE=1
Exit 0 = OK, 1 = communication/device error, 2 = usage error.
"""
import fcntl
import json
import os
import socket
import tempfile
import struct
import sys

DEFAULT_CONF = "/config/scripts/ws_relay.conf"
TIMEOUT = 3.0
FLASH_ON_BASE = 0x0200  # FC5 on 0x0200+ch0, value = time in 0.1 s


class DeviceError(Exception):
    pass


def crc16(data: bytes) -> bytes:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return struct.pack("<H", crc)


def load_conf(path: str) -> dict:
    conf = {"PORT": "4196", "SLAVE": "1"}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                conf[k.strip()] = v.strip().strip('"')
    if "HOST" not in conf:
        raise DeviceError(f"HOST missing in {path}")
    return conf


def _read_response(s: socket.socket) -> bytes:
    resp = b""
    while True:
        chunk = s.recv(256)
        if not chunk:
            return resp
        resp += chunk
        if len(resp) >= 5 and resp[1] & 0x80:
            return resp  # exception response
        if len(resp) >= 3 and resp[1] in (1, 2) and len(resp) >= 3 + resp[2] + 2:
            return resp
        if len(resp) >= 8 and resp[1] == 5:
            return resp


def transact(conf: dict, pdu: bytes) -> bytes:
    """Send one RTU frame, return response PDU (without slave id and CRC)."""
    slave = int(conf["SLAVE"])
    frame = bytes([slave]) + pdu
    frame += crc16(frame)
    # Module can't handle concurrent TCP sessions -> serialize all callers on this host.
    lock_path = os.path.join(tempfile.gettempdir(), f"ws_relay_{conf['HOST']}.lock")
    try:
        with open(lock_path, "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with socket.create_connection((conf["HOST"], int(conf["PORT"])), timeout=TIMEOUT) as s:
                s.settimeout(TIMEOUT)
                s.sendall(frame)
                resp = _read_response(s)
    except OSError as e:
        raise DeviceError(f"connection failed: {e}") from e
    if len(resp) < 5:
        raise DeviceError(f"short response: {resp.hex(' ')}")
    if crc16(resp[:-2]) != resp[-2:]:
        raise DeviceError(f"bad CRC: {resp.hex(' ')}")
    if resp[0] != slave:
        raise DeviceError(f"wrong slave id: {resp.hex(' ')}")
    if resp[1] & 0x80:
        raise DeviceError(f"modbus exception {resp[2]:#04x} for FC{pdu[0]}")
    return resp[1:-2]


def read_bits(conf: dict, fc: int) -> str:
    pdu = transact(conf, struct.pack(">BHH", fc, 0, 8))
    if pdu[0] != fc or pdu[1] != 1:
        raise DeviceError(f"unexpected FC{fc} response: {pdu.hex(' ')}")
    return format(pdu[2], "08b")[::-1]  # index 0 = CH1


def write_coil(conf: dict, address: int, value: int) -> None:
    req = struct.pack(">BHH", 5, address, value)
    pdu = transact(conf, req)
    if pdu != req:
        raise DeviceError(f"FC5 echo mismatch: {pdu.hex(' ')}")


def parse_ch(arg: str) -> int:
    ch = int(arg)
    if not 1 <= ch <= 8:
        raise ValueError("CH must be 1-8")
    return ch - 1


def main(argv: list) -> int:
    conf_path = DEFAULT_CONF
    if len(argv) >= 2 and argv[0] == "--conf":
        conf_path, argv = argv[1], argv[2:]
    try:
        cmd = argv[0]
        if cmd == "status" and len(argv) == 1:
            action = ("status",)
        elif cmd in ("on", "off") and len(argv) == 2:
            action = (cmd, parse_ch(argv[1]))
        elif cmd == "pulse" and len(argv) == 3:
            sec = float(argv[2])
            if not 0.1 <= sec <= 3276.7:
                raise ValueError("SECONDS must be 0.1-3276.7")
            action = (cmd, parse_ch(argv[1]), int(round(sec * 10)))
        else:
            raise ValueError("bad arguments")
    except (IndexError, ValueError) as e:
        print(f"usage error: {e}\n{__doc__}", file=sys.stderr)
        return 2

    try:
        conf = load_conf(conf_path)
        if action[0] == "status":
            coils = read_bits(conf, 1)
            di = read_bits(conf, 2)
            out = {"coils": coils, "di": di}
            out.update({f"ch{i + 1}": int(c) for i, c in enumerate(coils)})
            print(json.dumps(out))
        elif action[0] == "on":
            write_coil(conf, action[1], 0xFF00)
        elif action[0] == "off":
            write_coil(conf, action[1], 0x0000)
        elif action[0] == "pulse":
            write_coil(conf, FLASH_ON_BASE + action[1], action[2])
    except (DeviceError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
