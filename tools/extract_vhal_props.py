#!/usr/bin/env python3
import argparse
import csv
import struct
import sys

from elftools.elf.elffile import ELFFile

ACCESS = {0: "UNDEFINED", 1: "READ", 2: "WRITE", 3: "READ_WRITE"}
GROUP = {1: "SYSTEM", 2: "VENDOR"}
AREA = {1: "GLOBAL", 2: "WINDOW", 3: "ZONE", 4: "MIRROR", 5: "SEAT", 6: "DOOR", 7: "WHEEL"}
TYPE = {0x10: "STRING", 0x20: "BOOLEAN", 0x30: "BYTES", 0x40: "INT32", 0x50: "INT64", 0x60: "FLOAT", 0x70: "MIXED"}


def valid_prop(v):
    if (v & 0x70000000) not in (0x10000000, 0x20000000):
        return False
    return (v & 0x0F000000) in (0x01000000, 0x02000000, 0x03000000, 0x04000000, 0x05000000, 0x06000000, 0x07000000)


def extract(path):
    with open(path, "rb") as f:
        elf = ELFFile(f)
        ro = elf.get_section_by_name(".rodata")
        data = ro.data()
        base = ro["sh_addr"]
    runs = []
    cur = []
    for i in range(len(data) // 8):
        prop, access = struct.unpack_from("<II", data, i * 8)
        if valid_prop(prop) and access <= 3:
            cur.append((prop, access, base + i * 8))
        else:
            if len(cur) >= 8:
                runs.append(cur)
            cur = []
    if len(cur) >= 8:
        runs.append(cur)
    return runs


def main():
    ap = argparse.ArgumentParser(description="Extract VHAL prop config table from an ELF VHAL service")
    ap.add_argument("binary")
    ap.add_argument("-o", "--output", default="-")
    args = ap.parse_args()

    runs = extract(args.binary)
    merged = {}
    for run in runs:
        for prop, access, addr in run:
            merged.setdefault(prop, set()).add(access)

    out = sys.stdout if args.output == "-" else open(args.output, "w", newline="")
    w = csv.writer(out)
    w.writerow(["prop_hex", "prop_dec", "access", "group", "area", "type", "table_addr"])
    for prop in sorted(merged):
        type_byte = (prop >> 16) & 0xFF
        type_name = TYPE.get(type_byte, f"CUSTOM_0x{type_byte:02X}")
        addr = min(a for run in runs for p, _, a in run if p == prop)
        w.writerow([
            f"0x{prop:08X}",
            prop,
            "/".join(sorted(ACCESS[a] for a in merged[prop])),
            GROUP.get(prop >> 28, f"0x{prop >> 28:X}"),
            AREA.get((prop >> 24) & 0xF, "UNKNOWN"),
            type_name,
            f"0x{addr:X}",
        ])
    if out is not sys.stdout:
        out.close()
    print(f"props: {len(merged)} (from {len(runs)} tables)", file=sys.stderr)


if __name__ == "__main__":
    main()
