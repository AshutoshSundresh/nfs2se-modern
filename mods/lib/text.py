"""The game's text files (text.eng): numbered 12-byte records, then the strings."""
import struct


def _offsets(data):
    count = struct.unpack_from("<I", data, 8)[0] // 12
    return [struct.unpack_from("<I", data, i * 12 + 8)[0] for i in range(count)]


def get(data, number):
    at = _offsets(data)[number]
    return data[at:data.index(b"\0", at)].decode("latin1")


def find(data, string):
    """Number of the last record with this text."""
    for number in reversed(range(len(_offsets(data)))):
        if get(data, number) == string:
            return number
    raise SystemExit(f'"{string}" is not in the text file')


def put(data, number, string):
    """Change a record's text."""
    if get(data, number) == string:
        return data
    data, offsets = bytearray(data), _offsets(data)
    raw = string.encode("latin1") + b"\0"
    at = next((o for i, o in enumerate(offsets) if get(data, i) == string), None)
    if at is None:
        at = offsets[number]
        if len(raw) <= data.index(b"\0", at) + 1 - at and offsets.count(at) == 1:
            data[at:at + len(raw)] = raw
            return bytes(data)
        at = len(data)
        data += raw
    struct.pack_into("<I", data, number * 12 + 8, at)
    return bytes(data)


def append(data, string, like):
    """Add a record at the end, with the screen position of record `like`, unless the text is there already."""
    offsets = _offsets(data)
    if any(get(data, number) == string for number in range(len(offsets))):
        return data
    table = bytearray(data[:len(offsets) * 12] + data[like * 12:like * 12 + 12])
    for i, at in enumerate(offsets):
        struct.pack_into("<I", table, i * 12 + 8, at + 12)
    struct.pack_into("<I", table, len(offsets) * 12 + 8, len(data) + 12)
    return bytes(table) + data[len(offsets) * 12:] + string.encode("latin1") + b"\0"
