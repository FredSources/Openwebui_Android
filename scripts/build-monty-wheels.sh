#!/usr/bin/env bash
# build-monty-wheels.sh — cross-build du sandbox Monty (Open WebUI v0.14.0) pour
# Android arm64-v8a :
#   1. pydantic-monty-client (extension PyO3 `_monty`) → wheels/
#   2. pydantic-monty-runtime (binaire worker `monty`, --no-default-features)
#      → extrait dans minidebian/monty (asset embarqué, extrait exécutable par
#      MainActivity et pointé par MONTY_BIN dans android_main.py).
#
# Même outillage que build-wheels.sh (NDK r27c, rustup aarch64-linux-android,
# Python Android PyO3, maturin). Isolation D5 : tout reste dans le projet.
set -euo pipefail
PROJ="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJ"
export TMPDIR="$PROJ/.tmp"
export RUSTUP_HOME="$PROJ/tools/rustup"
export CARGO_HOME="$PROJ/tools/cargo"
export PATH="$CARGO_HOME/bin:$PATH"

PYO3_ROOT="$PROJ/tools/pyo3/prefix"
NDK="$PROJ/tools/android-ndk"
WRAP="$PROJ/tools/ndk-cc"
TARGET=aarch64-linux-android
VERSION=1.6.0
mkdir -p downloads/sdists wheels .tmp "$PROJ/minidebian"

# 0. sdists
for spec in "pydantic-monty-client==$VERSION" "pydantic-monty-runtime==$VERSION"; do
  name="${spec%%==*}"; name="${name//-/_}"
  if ! ls downloads/sdists/"${name}"-*.tar.gz >/dev/null 2>&1; then
    "$PROJ/.venv313/bin/pip" download --quiet --no-deps --no-binary :all: \
      --no-cache-dir -d "$PROJ/downloads/sdists" "$spec" || true
  fi
done

# 1. environnement de cross-compilation (identique à build-wheels.sh)
export ANDROID_NDK_HOME="$NDK"
export PYO3_CROSS_PYTHON_VERSION=3.13
export PYO3_CROSS_LIB_DIR="$PYO3_ROOT"
export CARGO_BUILD_TARGET=$TARGET
export CC_${TARGET//-/_}="$WRAP/aarch64-linux-android24-clang"
export CXX_${TARGET//-/_}="$WRAP/aarch64-linux-android24-clang++"
export AR_${TARGET//-/_}="/data/data/com.termux/files/usr/bin/llvm-ar"
export CARGO_TARGET_AARCH64_LINUX_ANDROID_LINKER="$WRAP/aarch64-linux-android24-clang"
export CARGO_TARGET_AARCH64_LINUX_ANDROID_AR="/data/data/com.termux/files/usr/bin/llvm-ar"
export RUSTFLAGS="-L native=$PYO3_ROOT/lib -L native=$WRAP/lib"
PYO3_CONF="$PROJ/tools/pyo3/pyo3-config.txt"
cat > "$PYO3_CONF" <<EOF
implementation=CPython
version=3.13
shared=true
abi3=true
lib_name=python3.13
lib_dir=$PYO3_ROOT/lib
executable=
pointer_width=64
build_flags=
suppress_build_script_link_lines=false
EOF
export PYO3_CONFIG_FILE="$PYO3_CONF"
export CARGO_TARGET_AARCH64_LINUX_ANDROID_RUSTFLAGS="$RUSTFLAGS -C link-args=-L$PYO3_ROOT/lib -C link-args=-lpython3.13"

# 2. client PyO3
CLIENT_WHL="wheels/pydantic_monty_client-${VERSION}-cp313-cp313-android_24_arm64_v8a.whl"
if [ ! -f "$CLIENT_WHL" ]; then
  CLIENT_DIR="$PROJ/.tmp/build-pydantic_monty_client-${VERSION}"
  rm -rf "$CLIENT_DIR"; mkdir -p "$CLIENT_DIR"
  tar -xzf "$(ls downloads/sdists/pydantic_monty_client-"*.tar.gz | head -1)" -C "$CLIENT_DIR"
  (cd "$CLIENT_DIR/pydantic_monty_client-${VERSION}" && \
    "$PROJ/.venv313/bin/python" -m maturin build --release --target $TARGET --out "$PROJ/.tmp/monty-wheels")
  cp "$PROJ/.tmp/monty-wheels/pydantic_monty_client-${VERSION}-cp313-cp313-android_24_arm64_v8a.whl" "$CLIENT_WHL"
  # maturin nomme le .so `aarch64-android-android` : l'import Android attend
  # le SOABI Chaquopy `aarch64-linux-android` (même correctif que pycrdt).
  "$PROJ/.venv313/bin/python" - "$CLIENT_WHL" <<'PY'
import io, pathlib, sys, zipfile
p = pathlib.Path(sys.argv[1])
with zipfile.ZipFile(p) as z:
    old = [n for n in z.namelist() if n.startswith('pydantic_monty/') and n.endswith('.so')][0]
    new = old.rsplit('/', 1)[0] + '/_monty.cpython-313-aarch64-linux-android.so'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as out:
        for item in z.infolist():
            data = z.read(item.filename)
            if item.filename == old:
                info = zipfile.ZipInfo(new, date_time=item.date_time)
                info.external_attr = item.external_attr
                out.writestr(info, data)
            elif item.filename.endswith('RECORD'):
                out.writestr(item, data.decode().replace(old, new))
            else:
                out.writestr(item, data)
p.write_bytes(buf.getvalue())
print('[monty] .so renommé :', new)
PY
fi

# 3. runtime : binaire worker `monty` → minidebian/monty
if [ ! -f "$PROJ/minidebian/monty" ]; then
  RT_DIR="$PROJ/.tmp/build-pydantic_monty_runtime-${VERSION}"
  rm -rf "$RT_DIR"; mkdir -p "$RT_DIR"
  tar -xzf "$(ls downloads/sdists/pydantic_monty_runtime-"*.tar.gz | head -1)" -C "$RT_DIR"
  (cd "$RT_DIR/pydantic_monty_runtime-${VERSION}" && \
    "$PROJ/.venv313/bin/python" -m maturin build --release --no-default-features \
      --target $TARGET --out "$PROJ/.tmp/monty-wheels")
  RT_WHL=$(ls "$PROJ/.tmp/monty-wheels"/pydantic_monty_runtime-"${VERSION}"-*.whl | head -1)
  "$PROJ/.venv313/bin/python" - "$RT_WHL" "$PROJ/minidebian/monty" <<'PY'
import pathlib, sys, zipfile
whl, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
with zipfile.ZipFile(whl) as z:
    name = [n for n in z.namelist() if n.endswith('/scripts/monty') or n.endswith('scripts/monty')][0]
    out.write_bytes(z.read(name))
out.chmod(0o755)
print('[monty] binaire extrait :', out, out.stat().st_size, 'octets')
PY
fi

# 4. empreinte dans le manifeste minidebian (si présent)
"$PROJ/.venv313/bin/python" - <<'PY'
import hashlib, json, pathlib
mini = pathlib.Path('minidebian')
man = mini / 'manifest.json'
bin_ = mini / 'monty'
if man.is_file() and bin_.is_file():
    d = json.loads(man.read_text(encoding='utf-8'))
    d.setdefault('binaires', {})['monty'] = {
        'sha256': hashlib.sha256(bin_.read_bytes()).hexdigest(),
        'version': '1.6.0',
        'detail': 'worker Monty (Rust, aarch64-linux-android) — sandbox run_program (P217)',
    }
    man.write_text(json.dumps(d, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('[monty] manifest.json : entrée monty mise à jour')
PY
echo "[monty] terminé"
ls -la "$CLIENT_WHL" "$PROJ/minidebian/monty"
