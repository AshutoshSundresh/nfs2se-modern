#!/usr/bin/env bash
# Build "Need For Speed II SE/nfs2se-modern.exe" from NFSIISE-source and apply the mods in mods/.
# Needs in _toolchain/: mingw32/ (winlibs i686, with yasm and nasm in bin/) and SDL2-2.32.10/.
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
echo "== link"
ld --enable-stdcall-fixup -o "$OUT" -Map="${OUT%.exe}.map" *.o \
   --stack=0x7D00,0x7D00 --heap=0x2000,0x1000 \
   -L"$MINGW/i686-w64-mingw32/lib" -L"$MINGW/lib" -L"$SDL/lib" \
   -lws2_32 -lwinmm -lmingwex -lmsvcrt -lkernel32 -lopengl32 -lSDL2 \
   -subsystem=windows -s -e _start
rm -f *.o

echo "== mods"
cd "$ROOT/mods"
# Order matters: showcase needs roster, new-track needs fullgrid-traffic.
for patch in particles/patch_particles mclaren-colors/patch_mclaren_colors roster/patch_roster \
             showcase/patch_showcase crashfix/patch_crashfix fullgrid-traffic/patch_fullgrid_traffic \
             bigger-grid/patch_bigger_grid new-track/patch_track; do
    python "$patch.py" apply --exe "$OUT"
done
echo "== done: $OUT"
