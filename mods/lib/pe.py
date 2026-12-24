"""Read and patch a 32-bit PE exe, plus the apply/revert/status command line the exe mods share."""
import argparse
import re
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

from lib.paths import EXE, ROOT

CODE_SECTION = 0xE0000040       # initialized data, executable, readable, writable
BSS_SECTION = 0xC0000080        # uninitialized data, readable, writable


def u32(v):
    return struct.pack("<I", v & 0xFFFFFFFF)


def rel32(at, target):
    """Operand of a 5-byte jmp/call located at `at`."""
    return struct.pack("<i", target - (at + 5))


def jmp(at, target, length=5):
    """`jmp target`, padded with nops to `length` bytes."""
    return b"\xE9" + rel32(at, target) + b"\x90" * (length - 5)


def call(at, target):
    return b"\xE8" + rel32(at, target)


class PE:
    def __init__(self, data):
        self.d = bytearray(data)
        head = struct.unpack_from("<I", self.d, 0x3C)[0]
        if self.d[head:head + 4] != b"PE\0\0":
            raise SystemExit("not a PE file")
        self.count_at = head + 6
        self.opt = head + 24
        self.table = self.opt + struct.unpack_from("<H", self.d, head + 20)[0]
        self.image_base, self.sec_align, self.file_align = struct.unpack_from("<3I", self.d, self.opt + 28)

    def sections(self):
        out = []
        for i in range(struct.unpack_from("<H", self.d, self.count_at)[0]):
            o = self.table + i * 40
            vsz, va, rsz, rptr = struct.unpack_from("<4I", self.d, o + 8)
            out.append({"header": o, "name": bytes(self.d[o:o + 8]).rstrip(b"\0"), "va": self.image_base + va,
                        "vsz": vsz, "rsz": rsz, "rptr": rptr, "flags": struct.unpack_from("<I", self.d, o + 36)[0]})
        return out

    def has_section(self, name):
        return any(s["name"] == name for s in self.sections())

    def off(self, va):
        for s in self.sections():
            if s["rptr"] and s["va"] <= va < s["va"] + s["rsz"]:
                return va - s["va"] + s["rptr"]
        raise SystemExit(f"address {va:#x} is not in the file")

    def va(self, off):
        for s in self.sections():
            if s["rptr"] and s["rptr"] <= off < s["rptr"] + s["rsz"]:
                return off - s["rptr"] + s["va"]
        raise SystemExit(f"file offset {off:#x} is not in a section")

    def read(self, va, n):
        o = self.off(va)
        return bytes(self.d[o:o + n])

    def u32(self, va):
        return struct.unpack("<I", self.read(va, 4))[0]

    def write(self, va, new, old=None):
        """Write bytes; `old` is what must be there now."""
        if old is not None and self.read(va, len(old)) != old:
            raise SystemExit(f"unexpected bytes at {va:#x}: {self.read(va, len(old)).hex()} (wanted {old.hex()})")
        o = self.off(va)
        self.d[o:o + len(new)] = new

    def fill(self, va, new):
        """Write into unused (zero) space."""
        self.write(va, new, bytes(len(new)))

    def find(self, sig, what="signature"):
        """Address of the only match. `sig` is bytes, or a list where None matches any byte."""
        if not isinstance(sig, (bytes, bytearray)):
            pattern = b"".join(b"." if b is None else re.escape(bytes([b])) for b in sig)
        else:
            pattern = re.escape(bytes(sig))
        hits = [m.start() for m in re.finditer(b"(?=" + pattern + b")", self.d, re.S)]
        if len(hits) != 1:
            raise SystemExit(f"{what}: expected one match, found {len(hits)}")
        return self.va(hits[0])

    def next_va(self):
        """Address the next added section will get."""
        last = max(self.sections(), key=lambda s: s["va"])
        return self._align(last["va"] + last["vsz"], self.sec_align)

    @staticmethod
    def _align(v, a):
        return (v + a - 1) // a * a

    def add_section(self, name, payload, flags=CODE_SECTION, size=None):
        """Append a section and return its address. With payload=None it takes `size` bytes of memory, none on disk."""
        secs = self.sections()
        va = self.next_va()
        at = self.table + len(secs) * 40
        if at + 40 > min(s["rptr"] for s in secs if s["rptr"]):
            raise SystemExit("no room for another section header")
        vsz, rsz, rptr = size, 0, 0
        if payload is not None:
            vsz, rsz = len(payload), self._align(len(payload), self.file_align)
            rptr = self._align(max(s["rptr"] + s["rsz"] for s in secs), self.file_align)
            self.d += bytes(rptr - len(self.d)) + payload + bytes(rsz - vsz)
        struct.pack_into("<8s4I", self.d, at, name, vsz, va - self.image_base, rsz, rptr)
        struct.pack_into("<4I", self.d, at + 24, 0, 0, 0, flags)
        struct.pack_into("<H", self.d, self.count_at, len(secs) + 1)
        struct.pack_into("<I", self.d, self.opt + 56, self._align(va - self.image_base + vsz, self.sec_align))
        return va


def assemble(source, **defines):
    """Assemble a flat binary with nasm; the defines become -DNAME=value."""
    nasm = shutil.which("nasm") or ROOT / "_toolchain/mingw32/bin/nasm.exe"
    with tempfile.TemporaryDirectory() as t:
        out = Path(t) / "out.bin"
        subprocess.run([str(nasm), "-f", "bin", *(f"-D{k}={v}" for k, v in defines.items()), "-o", str(out), str(source)],
                       check=True)
        return out.read_bytes()


def symbol(exe, name):
    """Address of a C symbol, from the linker map next to the exe."""
    m = re.search(rf"0x([0-9a-fA-F]{{8,16}})\s+_?{re.escape(name)}\s*$", exe.with_suffix(".map").read_text(errors="replace"), re.M)
    if not m:
        raise SystemExit(f"{name} is not in {exe.with_suffix('.map').name}")
    return int(m.group(1), 16)


def run(mod, patch, patched, exe=EXE):
    """Command line of an exe mod: patch(pe, exe path) edits the exe, patched(pe) tells if it already did.

    The backup is the whole exe as it was just before this mod, so reverting also drops every mod applied after it.
    """
    ap = argparse.ArgumentParser(description=f"{mod} mod")
    ap.add_argument("action", choices=("apply", "revert", "status"))
    ap.add_argument("--exe", type=Path, default=exe)
    a = ap.parse_args()
    if not a.exe.exists():
        raise SystemExit(f"not found: {a.exe}")
    backup = a.exe.with_name(f"{a.exe.name}.{mod}.bak")
    pe = PE(a.exe.read_bytes())
    if a.action == "status":
        print(f"{mod}: {'installed' if patched(pe) else 'not installed'}")
    elif a.action == "apply":
        if patched(pe):
            print(f"{mod}: already installed")
            return
        patch(pe, a.exe)
        shutil.copyfile(a.exe, backup)
        a.exe.write_bytes(pe.d)
        print(f"{mod}: installed")
    elif not patched(pe) or not backup.exists():
        print(f"{mod}: nothing to revert")
    else:
        shutil.move(backup, a.exe)
        print(f"{mod}: reverted")


def run_edits(mod, files):
    """Command line of a mod made of plain byte edits: files = [(path, [(address, stock bytes, new bytes)])]."""
    ap = argparse.ArgumentParser(description=f"{mod} mod")
    ap.add_argument("action", choices=("apply", "revert", "status"))
    swap_edits(mod, ap.parse_args().action, files)


def swap_edits(mod, action, files):
    exes = [(path, PE(path.read_bytes()), edits) for path, edits in files]
    installed = all(pe.read(va, len(new)) == new for _, pe, edits in exes for va, _, new in edits)
    if action == "status":
        print(f"{mod}: {'installed' if installed else 'not installed'}")
    elif installed == (action == "apply"):
        print(f"{mod}: nothing to do")
    else:
        for path, pe, edits in exes:
            for va, stock, new in edits:
                pe.write(va, *((new, stock) if action == "apply" else (stock, new)))
        for path, pe, _ in exes:
            path.write_bytes(pe.d)
        print(f"{mod}: {'installed' if action == 'apply' else 'reverted'}")
