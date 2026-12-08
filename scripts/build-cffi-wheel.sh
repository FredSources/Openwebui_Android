#!/usr/bin/env bash
# build-cffi-wheel.sh — cross-build de cffi (C → Android arm64-v8a).
#
# Contexte (2026-12) : le repo de wheels Android de Chaquopy (pypi-13.1) plafonne
# à cffi 1.17.1, alors qu'Open WebUI 0.13.5 (via cryptography 48.0.1) et SearXNG
# HEAD (via curl_cffi 0.17.0) exigent cffi >= 2.0. Aucun wheel Android cffi 2.x
# n'existe sur PyPI. cffi est donc cross-compilé ici :
#
#   1. libffi (3.8.0) est cross-compilé en statique (tools/libffi) — le sdist de
#      cffi n'embarque qu'un libffi Windows (ffi.lib COFF), inutilisable ;
#   2. _cffi_backend est compilé (wrapper clang + sysroot NDK) et lié STATIQUEMENT
#      à libffi — le .so final ne dépend que de libpython3.13 + bionic ;
#   3. le wheel est produit puis re-taggé cp313-cp313-android_24_arm64_v8a.
#
# Usage : bash scripts/build-cffi-wheel.sh
# Prérequis : environnement complet (setup-env.sh) ; clang Termux hôte aarch64.
set -euo pipefail
PROJ="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJ"
[ -f "$PROJ/AGENTS.md" ] || { echo "refus de tourner hors racine projet"; exit 1; }
export TMPDIR="$PROJ/.tmp"

CFFI_VER=2.1.1
LIBFFI_VER=3.8.0
WRAP="$PROJ/tools/ndk-cc"
PYO3="$PROJ/tools/pyo3/prefix"
AR=/data/data/com.termux/files/usr/bin/llvm-ar
RANLIB=/data/data/com.termux/files/usr/bin/llvm-ranlib
PKG_CONFIG=/data/data/com.termux/files/usr/bin/pkg-config

need() { command -v "$1" >/dev/null 2>&1 || { echo "ERREUR : '$1' manquant"; exit 1; }; }
[ -d "$PYO3/include/python3.13" ] || { echo "ERREUR : Python Android (PyO3) absent — lancer setup-env.sh d'abord"; exit 1; }
need "$AR"; need /data/data/com.termux/files/usr/bin/clang
mkdir -p downloads tools wheels .tmp

# ---------------------------------------------------------------- 1. libffi
if [ ! -f "$PROJ/tools/libffi/lib/libffi.a" ]; then
  echo "[cffi] cross-build de libffi $LIBFFI_VER (statique, aarch64-android)…"
  [ -f "$PROJ/downloads/libffi-$LIBFFI_VER.tar.gz" ] || \
    curl -sL -o "$PROJ/downloads/libffi-$LIBFFI_VER.tar.gz" \
      "https://github.com/libffi/libffi/releases/download/v$LIBFFI_VER/libffi-$LIBFFI_VER.tar.gz"
  rm -rf "$PROJ/.tmp/libffi-build"; mkdir -p "$PROJ/.tmp/libffi-build"
  tar -xzf "$PROJ/downloads/libffi-$LIBFFI_VER.tar.gz" -C "$PROJ/.tmp/libffi-build" --strip-components=1
  (
    cd "$PROJ/.tmp/libffi-build"
    export CC="$WRAP/aarch64-linux-android24-clang"
    export CXX="$WRAP/aarch64-linux-android24-clang++"
    export AR="$AR" RANLIB="$RANLIB"
    export LDFLAGS="-L$WRAP/lib"          # libunwind.a (NDK ne l'expédie pas)
    ./configure --host=aarch64-linux-android --disable-shared --enable-static \
      --prefix="$PROJ/tools/libffi" CFLAGS="-fPIC" >/dev/null
    make -j"$(nproc)" >/dev/null
    make install >/dev/null
  )
fi
echo "[cffi] libffi : $PROJ/tools/libffi/lib/libffi.a"

# ---------------------------------------------------------------- 2. cffi
if ls "$PROJ/wheels"/cffi-*-android_24_arm64_v8a.whl >/dev/null 2>&1; then
  echo "[cffi] wheel déjà construit — sauté"
  exit 0
fi
[ -f "$PROJ/downloads/sdists/cffi-$CFFI_VER.tar.gz" ] || \
  curl -sL -o "$PROJ/downloads/sdists/cffi-$CFFI_VER.tar.gz" \
    "https://files.pythonhosted.org/packages/source/c/cffi/cffi-$CFFI_VER.tar.gz"

rm -rf "$PROJ/.tmp/build-cffi"; mkdir -p "$PROJ/.tmp/build-cffi"
tar -xzf "$PROJ/downloads/sdists/cffi-$CFFI_VER.tar.gz" -C "$PROJ/.tmp/build-cffi" --strip-components=1
(
  cd "$PROJ/.tmp/build-cffi"
  export CC="$WRAP/aarch64-linux-android24-clang"
  export CXX="$WRAP/aarch64-linux-android24-clang++"
  export LDSHARED="$WRAP/aarch64-linux-android24-clang -shared"
  export LDFLAGS="-L$PYO3/lib -lpython3.13 -L$WRAP/lib"
  export CFLAGS="-fPIC"
  export PKG_CONFIG_PATH="$PROJ/tools/libffi/lib/pkgconfig"
  export PKG_CONFIG="$PKG_CONFIG"
  # include Python Android en tête (sinon bdist_wheel reprend /usr/include hôte)
  cat > setup.cfg <<EOF
[build_ext]
include_dirs = $PYO3/include/python3.13
EOF
  "$PROJ/.venv313/bin/python" setup.py -q build_ext 2>&1 | tail -3
  "$PROJ/.venv313/bin/python" setup.py -q bdist_wheel --dist-dir "$PROJ/wheels" 2>&1 | tail -3
)

# ------------------------------------------------- 3. re-tag + .so + RECORD
"$PROJ/.venv313/bin/python" - "$PROJ/wheels/cffi-$CFFI_VER-cp313-cp313-linux_aarch64.whl" <<'PY'
import sys, zipfile, hashlib, base64, shutil, os, re
whl = sys.argv[1]
new_whl = whl.replace("linux_aarch64", "android_24_arm64_v8a")
tmp = whl + ".tmp"
entries = []
with zipfile.ZipFile(whl) as z:
    for item in z.infolist():
        name, data = item.filename, z.read(name)
        if name.endswith("-aarch64-linux-gnu.so"):
            name = name.replace("-aarch64-linux-gnu.so", "-aarch64-linux-android.so")
        if name.endswith("WHEEL"):
            t = data.decode().replace("Tag: cp313-cp313-linux_aarch64",
                                      "Tag: cp313-cp313-android_24_arm64_v8a")
            data = t.encode()
        entries.append((name, data))
rec = []
for name, data in entries:
    if name.endswith("RECORD"):
        continue
    h = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
    rec.append(f"{name},sha256={h},{len(data)}")
rec.append(f"cffi-{sys.argv[1].split('-')[1]}.dist-info/RECORD,,")
rec_data = ("\n".join(rec) + "\n").encode()
with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
    for name, data in entries:
        z.writestr(name, rec_data if name.endswith("RECORD") else data)
shutil.move(tmp, new_whl)
os.remove(whl)
print("[cffi]", new_whl)
PY

echo "[cffi] terminé :"
ls -la "$PROJ/wheels"/cffi-*.whl
