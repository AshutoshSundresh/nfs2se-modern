#!/usr/bin/env bash
# Check the game folder and get everything else the build needs. Safe to run again: finished steps are skipped.
set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
GAME="${NFS2_DIR:-$ROOT/Need For Speed II SE}"
TOOLS="$ROOT/_toolchain"
SOURCE="$ROOT/NFSIISE-source"
NFSIISE=66cbaf4
SDL=SDL2-2.32.10

fail() { echo "setup: $*" >&2; exit 1; }

# get <url> <sha256> <folder in the zip> <destination>
get() {
    [ -d "$4" ] && return
    local tmp="$TOOLS/tmp"
    rm -rf "$tmp" && mkdir -p "$tmp"
    echo "== download ${1##*/}"
    curl -fL --retry 3 -o "$tmp/file.zip" "$1" || fail "download failed: $1"
    echo "$2 *$tmp/file.zip" | sha256sum -c --quiet - || fail "wrong checksum: $1"
    echo "== unpack"
    unzip -q "$tmp/file.zip" -d "$tmp"
    mv "$tmp/$3" "$4"
    rm -rf "$tmp"
}

echo "== check the game"
missing=
for f in FEDATA/PC/ART/{MAIN,MAC,HISMAC}.QFS FEDATA/PC/ART/SLIDES/SLDMAC.QFS \
         FEDATA/PC/ART/TRACK/{OZINFO,OZREC}.QFS FEDATA/PC/AUDIO/ENGLISH/ENGLISH.VIV FEDATA/PC/MOVIES FEDATA/PC/STATS/PRH \
         GAMEDATA/CarModel/pc/PMCF1.DAT GAMEDATA/Sim/CarData/{CARDATA.VIV,PMCF1.DAT,PMCF1.QDA,PESPR.DAT} \
         GAMEDATA/AUDIO/SFX/PC/{SIDCALA,OIDCALA,TRAMB02}.BNK GAMEDATA/RENDER/PC/OUTLOAD.QFS \
         GAMEDATA/TRACKS/{DATA/PC/SM02.DES,PC/TR02.HRZ,SE/TR02.TRK,SE/SKY.FSH,SPEEDS}; do
    [ -e "$GAME/$f" ] || missing="$missing    $f"$'\n'
done
[ -z "$missing" ] || fail "copy FEDATA and GAMEDATA from the Special Edition CD to \"$GAME\". Missing:"$'\n'"$missing"

echo "== check Python"
python -c "import sys; sys.exit(sys.version_info < (3, 9))" 2>/dev/null || fail "install Python 3.9 or newer from python.org"
python -c "import numpy, scipy, PIL" 2>/dev/null || python -m pip install numpy scipy pillow

get "https://github.com/brechtsanders/winlibs_mingw/releases/download/16.2.0posix-23.1.3-14.0.0-ucrt-r3/winlibs-i686-posix-dwarf-gcc-16.2.0-mingw-w64ucrt-14.0.0-r3.zip" \
    27a564478b5642553d28e60afcf1e370543aa4b9751ec1deb7bbfbf2920d902d mingw32 "$TOOLS/mingw32"
get "https://github.com/libsdl-org/SDL/releases/download/release-2.32.10/SDL2-devel-2.32.10-mingw.zip" \
    f15cff5fca62ec9381a016ef1d42a95c638cd72d2f226ba5781c76fe43dbd1ac $SDL "$TOOLS/$SDL"

if [ ! -f "$SOURCE/src/Wrapper.c" ]; then
    echo "== download NFSIISE"
    tmp="$TOOLS/tmp"
    rm -rf "$tmp"
    git clone -q -c core.autocrlf=false https://github.com/zaps166/NFSIISE "$tmp"
    git -C "$tmp" checkout -q $NFSIISE
    git -C "$tmp" apply "$ROOT/mods/renderer/nfsiise.patch"
    rm -rf "$tmp/.git"
    cp -rn "$tmp/." "$SOURCE/"      # -n keeps this repo's own files
    rm -rf "$tmp"
fi

echo "== add the files the exe needs next to it"
mkdir -p "$GAME/GAMEDATA/TMPTRK"
for f in install.win nfs2se.conf.template text.{eng,fre,ger,ita,spa,swe}; do
    [ -e "$GAME/$f" ] || cp "$SOURCE/Need For Speed II SE/$f" "$GAME/$f"
done
dll="$TOOLS/$SDL/i686-w64-mingw32/bin/SDL2.dll"
if ! cmp -s "$dll" "$GAME/SDL2.dll"; then
    [ ! -e "$GAME/SDL2.dll" ] || mv "$GAME/SDL2.dll" "$GAME/SDL2.dll.bak"
    cp "$dll" "$GAME/SDL2.dll"
fi
echo "== done. Next: python mods/install_data.py"
