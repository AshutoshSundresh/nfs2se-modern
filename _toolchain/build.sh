#!/usr/bin/env bash
# Build NFSIISE (nfs2se.exe) with the local winlibs i686 toolchain.
# Output goes to nfs2se-modern.exe so the user's working exe is never clobbered.
set -e
TC="/c/Users/ashut/Ashutosh-ZenbookDuo2020Transfer/Documents/NFS 2 SE Online Multiplayer/_toolchain"
MINGW="$TC/mingw32"
SDL="$TC/SDL2-2.32.10/i686-w64-mingw32"
SRC="/c/Users/ashut/Ashutosh-ZenbookDuo2020Transfer/Documents/NFS 2 SE Online Multiplayer/NFSIISE-source/src"
GAMEDIR="/c/Users/ashut/Ashutosh-ZenbookDuo2020Transfer/Documents/NFS 2 SE Online Multiplayer/Need For Speed II SE"
OUT="$GAMEDIR/nfs2se-modern.exe"
export PATH="$MINGW/bin:$PATH"

CF="-Wall -m32 -std=gnu89 -O2 -mno-sse2 -mno-sse -mno-mmx"

cd "$SRC"
echo "== clean =="
rm -f *.o
echo "== windres (icon) =="
windres Windows/nfs2se.rc icon.o || { echo "windres failed (continuing without icon)"; rm -f icon.o; }
echo "== gcc compile C (*.c) =="
gcc $CF -I"$SDL/include" -c *.c
echo "== yasm assemble game (NFS2SE.asm) =="
yasm -f win32 Asm/NFS2SE.asm -o NFS2SE.Win32.o --prefix=_
echo "== link -> $OUT =="
ld --enable-stdcall-fixup -o "$OUT" -Map="$GAMEDIR/nfs2se-modern.map" *.o \
   --stack=0x7D00,0x7D00 --heap=0x2000,0x1000 \
   -L"$MINGW/i686-w64-mingw32/lib" -L"$MINGW/lib" -L"$SDL/lib" \
   -lws2_32 -lwinmm -lmingwex -lmsvcrt -lkernel32 -lopengl32 -lSDL2 \
   -subsystem=windows -s -e _start
rm -f *.o
# == RETIRED: FZR 2000 colour palette (mods/fzr-colors) ==
# Superseded by the McLaren patch, which repoints the FZR 2000's real player-picker table entry
# (0x4ADD2F car14) to the Isdera Commendatore's palette slots 72..76. The old fzr-colors patch only
# reskinned garage-black slot 88, which the FZR no longer uses, so it is no longer run.
echo "== post-build: tyre particle effects (smoke/dust/snow) =="
# The freshly-linked exe IS the baseline, so drop any stale cross-build .partbak first --
# otherwise patch_particles.py would restore the old backup over this build (clobbering the
# newly-assembled asm) before applying the particle bytes.
rm -f "$OUT.partbak"
python "$SRC/../../mods/particles/patch_particles.py" apply --exe "$OUT" || echo "WARN: particles patch failed"
echo "== post-build: McLaren F1 35 factory colours =="
# fresh build is the baseline; drop stale .mcbak so the backup reflects THIS build's
# pre-patch bytes (the patch never restores it, but keep it consistent with .partbak).
rm -f "$OUT.mcbak"
python "$SRC/../../mods/mclaren-colors/patch_mclaren_colors.py" apply --exe "$OUT" || echo "WARN: mclaren-colours patch failed"
echo "== post-build: add 16th car (McLaren clone in slot 15) via car-list string + code table =="
rm -f "$OUT.rosterbak"
python "$SRC/../../mods/roster/patch_roster.py" apply --exe "$OUT" || echo "WARN: roster patch failed"
echo "== post-build: wire the Vector M12 into the Showcase (car #12) =="
rm -f "$OUT.showbak"
python "$SRC/../../mods/showcase/patch_showcase.py" apply --exe "$OUT" || echo "WARN: showcase patch failed"
echo "== post-build: guard track-node AI vs null array (pre-existing race-load crash) =="
rm -f "$OUT.cfixbak"
python "$SRC/../../mods/crashfix/patch_crashfix.py" apply --exe "$OUT" || echo "WARN: crashfix patch failed"
echo "== post-build: allow traffic in full-grid (class) races as a live menu toggle =="
rm -f "$OUT.ftbak"
python "$SRC/../../mods/fullgrid-traffic/patch_fullgrid_traffic.py" apply --exe "$OUT" || echo "WARN: fullgrid-traffic patch failed"
echo "== post-build: real traffic cars in full-grid bonus/Class-D races (bonus-traffic-fix) =="
rm -f "$OUT.btfbak"
python "$SRC/../../mods/bonus-traffic-fix/patch_bonus_traffic_fix.py" apply --exe "$OUT" || echo "WARN: bonus-traffic-fix patch failed"
echo "== post-build: bigger full grid (12 cars) + enlarged texture arena =="
rm -f "$OUT.biggridbak"
python "$SRC/../../mods/bigger-grid/patch_bigger_grid.py" apply --exe "$OUT" || echo "WARN: bigger-grid patch failed"
# == M12 physics tunes (GAME DATA, not the exe) ==
# These edit CARDATA.VIV / PM12.DAT, not $OUT, and each re-tunes from a stable clean baseline (.pm12bak
# / .m12datbak), so DON'T drop those backups here (unlike the exe-patch steps above). They need the M12
# already installed (install_m12.py); on a game without it they warn and skip. Order matters:
# tune_pfile sets mass/torque in the P-file, then handling_esprit overlays the Esprit handling onto it.
echo "== post-build: M12 base physics (redline + 5-speed gear spacing) =="
python "$SRC/../../mods/m12-car/tune_physics.py" apply || echo "WARN: m12 tune_physics failed"
echo "== post-build: M12 engine (real Diablo V12 torque curve + mass) =="
python "$SRC/../../mods/m12-car/tune_pfile.py" apply || echo "WARN: m12 tune_pfile failed"
echo "== post-build: M12 handling (Lotus Esprit V8 grip/steering/brakes) =="
python "$SRC/../../mods/m12-car/handling_esprit.py" apply || echo "WARN: m12 handling_esprit failed"
echo "== post-build: bridge M12 data (accel + top speed) into the exe caves =="
python "$SRC/../../mods/m12-car/bridge_perf.py" apply --exe "$OUT" || echo "WARN: m12 bridge_perf failed"
# Raceway also changes game files (text.eng, MAIN.QFS, SKY.FSH): "revert" restores those from their
# .trk9bak backups so they are not extended twice. Drop the exe backup first, it is from the last build.
echo "== post-build: Raceway as track 9 =="
rm -f "$OUT.trk9bak"
TRACK9="$SRC/../../mods/new-track"
{ python "$TRACK9/install_track.py" "$GAMEDIR" "$APPDATA/.nfs2se" revert \
  && python "$TRACK9/install_track.py" "$GAMEDIR" "$APPDATA/.nfs2se" "$TRACK9/raceway" --no-traffic; } || echo "WARN: track 9 install failed"
echo "== DONE: $(stat -c %s "$OUT" 2>/dev/null) bytes =="
