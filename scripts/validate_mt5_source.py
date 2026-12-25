"""Validate the extracted MT5 binaries before a Wine setup prefix is reused."""
import argparse
from pathlib import Path
import struct
import sys

BINARIES = ("terminal64.exe", "MetaEditor64.exe", "metatester64.exe", "uninstall.exe")


def validate_pe(path, require_x64):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{path.name}: missing or not a regular file")
    size = path.stat().st_size
    with path.open("rb") as stream:
        dos = stream.read(64)
        if len(dos) != 64 or dos[:2] != b"MZ":
            raise ValueError(f"{path.name}: invalid DOS header")
        offset = struct.unpack_from("<I", dos, 60)[0]
        if offset < 64 or offset + 24 > size:
            raise ValueError(f"{path.name}: invalid PE offset")
        stream.seek(offset)
        header = stream.read(24)
        if header[:4] != b"PE\0\0":
            raise ValueError(f"{path.name}: invalid PE header")
        machine, count, _, _, _, optional, flags = struct.unpack("<HHIIIHH", header[4:])
        if not (flags & 2) or not 1 <= count <= 96 or not 2 <= optional <= 4096:
            raise ValueError(f"{path.name}: invalid executable header")
        if machine not in (0x14C, 0x8664) or (require_x64 and machine != 0x8664):
            raise ValueError(f"{path.name}: unexpected architecture")
        if offset + 24 + optional + count * 40 > size:
            raise ValueError(f"{path.name}: truncated section table")
        magic = struct.unpack("<H", stream.read(2))[0]
        if magic != (0x20B if machine == 0x8664 else 0x10B):
            raise ValueError(f"{path.name}: invalid optional header")
        stream.seek(offset + 24 + optional)
        for _ in range(count):
            section = stream.read(40)
            length, start = struct.unpack_from("<II", section, 16)
            if length and (not start or start + length > size):
                raise ValueError(f"{path.name}: truncated executable section")
    return size


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    errors = []
    for name in BINARIES:
        try:
            size = validate_pe(args.source / name, name != "uninstall.exe")
            print(f"{name}: {size} bytes, valid PE")
        except (OSError, ValueError, struct.error) as error:
            errors.append(str(error))
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
