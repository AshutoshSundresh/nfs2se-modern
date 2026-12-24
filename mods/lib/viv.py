"""EA .VIV archives (BIGF): an ordered list of (name, bytes)."""
import struct


def read(path):
    d = path.read_bytes()
    if d[:4] != b"BIGF":
        raise SystemExit(f"{path.name} is not a BIGF archive")
    out, at = [], 16
    for _ in range(struct.unpack_from(">I", d, 8)[0]):
        off, size = struct.unpack_from(">2I", d, at)
        end = d.index(b"\0", at + 8)
        out.append((d[at + 8:end].decode("latin1"), d[off:off + size]))
        at = end + 1
    return out


def write(path, members, align=1):
    head = 16 + sum(9 + len(name) for name, _ in members)
    table, body, at = b"", bytearray(), head + -head % align
    for name, data in members:
        table += struct.pack(">2I", at, len(data)) + name.encode("latin1") + b"\0"
        body += bytes(at - head - len(body)) + data
        at += len(data) + -len(data) % align
    path.write_bytes(b"BIGF" + struct.pack(">3I", head + len(body), len(members), head) + table + body)


def replace(members, new):
    """Replace members by name (any case), keeping their order; new names go last."""
    new = {k.lower(): (k, v) for k, v in new.items()}
    out = [(name, new.pop(name.lower())[1] if name.lower() in new else data) for name, data in members]
    return out + list(new.values())
