#!/usr/bin/env bash
# Build "Need For Speed II SE/nfs2se-modern.exe" from NFSIISE-source and apply the mods in mods/.
# Run setup.sh first.
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MINGW="$ROOT/_toolchain/mingw32"
SDL="$ROOT/_toolchain/SDL2-2.32.10/i686-w64-mingw32"
OUT="${NFS2_DIR:-$ROOT/Need For Speed II SE}/nfs2se-modern.exe"
export PATH="$MINGW/bin:$PATH"

cd "$ROOT/NFSIISE-source/src"
rm -f *.o
echo "== compile"
windres Windows/nfs2se.rc icon.o
gcc -Wall -m32 -std=gnu89 -O2 -mno-sse2 -mno-sse -mno-mmx -I"$SDL/include" -c *.c
yasm -f win32 Asm/NFS2SE.asm -o NFS2SE.Win32.o --prefix=_

# The mods use fixed addresses in the game code. Pad the renderer, which is linked before it, to a fixed size.
objcopy --set-section-alignment .text=32 Glide2x.o
pad() { # section size
    local size=$((0x$(objdump -h Glide2x.o | awk -v s="$1" '$2 == s { print $3 }')))
    if ((size > $2)); then echo "Glide2x.o: $1 is $size bytes, at most $(($2)) fit" >&2; return 1; fi
    echo ".space $(($2 - size))"
}
{
    echo .text; pad .text 0x2C80
    echo '.section .rdata,"dr"'; pad .rdata 0xFE0
    echo .bss; pad .bss 0xC29DC0
} > pad.s
as --32 pad.s -o Glide2x_pad.o
rm pad.s
echo "== link"
ld --enable-stdcall-fixup -o "$OUT" -Map="${OUT%.exe}.map" *.o \
   --stack=0x7D00,0x7D00 --heap=0x2000,0x1000 \
   -L"$MINGW/i686-w64-mingw32/lib" -L"$MINGW/lib" -L"$SDL/lib" \
   -lws2_32 -lwinmm -lmingwex -lmsvcrt -lkernel32 -lopengl32 -lSDL2 \
   -subsystem=windows -s -e _start
rm -f *.o
for address in .text:0x00406930 .data:0x004a9040 .bss:0x010e7e60; do
    grep -q "^ ${address%:*} *${address#*:} .*NFS2SE.Win32.o" "${OUT%.exe}.map" ||
        { echo "The game's ${address%:*} is not at ${address#*:}" >&2; exit 1; }
done

echo "== mods"
cd "$ROOT/mods"
# Order matters: showcase needs roster, new-track needs fullgrid-traffic.
for patch in particles/patch_particles mclaren-colors/patch_mclaren_colors roster/patch_roster \
             showcase/patch_showcase crashfix/patch_crashfix fullgrid-traffic/patch_fullgrid_traffic \
             bigger-grid/patch_bigger_grid new-track/patch_track smooth-motion/patch_smooth_motion; do
    python "$patch.py" apply --exe "$OUT"
done
echo "== done: $OUT"
