#!/usr/bin/env python3
"""fix-android-wheel.py — re-tag d'un wheel cross-buildé vers Android arm64.

Contexte (2026-12, cross-build cffi/msgspec/cryptography/lxml…) : les wheels
natifs cross-compilés avec le wrapper clang (--target aarch64-linux-android24)
sont produits par ``bdist_wheel`` avec le tag HÔTE ``linux_aarch64`` et un
``.so`` au SOABI hôte ``cpython-313-aarch64-linux-gnu``. Chaquopy attend le tag
``android_24_arm64_v8a`` et le SOABI ``cpython-313-aarch64-linux-android``.

Ce script, appliqué à un tel wheel, fait les trois corrections + la régénération
du RECORD (hashes sha256 recalculés, contrairement à la normalisation inline de
build-wheels.sh qui ne touchait que le tag) :

  1. renomme les ``*.so`` ``-aarch64-linux-gnu.so`` → ``-aarch64-linux-android.so`` ;
  2. réécrit la ligne ``Tag:`` du fichier WHEEL ;
  3. renomme le fichier wheel ``linux_aarch64`` → ``android_24_arm64_v8a`` ;
  4. régénère ``*.dist-info/RECORD`` (fichiers supprimés = Faux, plus de hash périmé).

Usage : .venv313/bin/python3 scripts/fix-android-wheel.py <wheel>.whl
        (le wheel est modifié en place ; un ``*.whl.tmp`` transitoire est utilisé)
"""
import sys
import os
import re
import base64
import hashlib
import shutil
import zipfile


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    whl = sys.argv[1]
    if not os.path.isfile(whl):
        print(f"absent : {whl}", file=sys.stderr)
        return 2

    new_whl = whl.replace("linux_aarch64", "android_24_arm64_v8a")
    tmp = whl + ".tmp"

    entries = []  # (name, data)
    with zipfile.ZipFile(whl) as z:
        for item in z.infolist():
            name = item.filename
            data = z.read(name)
            if name.endswith("-aarch64-linux-gnu.so"):
                name = name.replace("-aarch64-linux-gnu.so", "-aarch64-linux-android.so")
            if name.endswith("WHEEL"):
                text = data.decode()
                text = re.sub(r"Tag: cp313-cp313-linux_aarch64",
                              "Tag: cp313-cp313-android_24_arm64_v8a", text)
                text = re.sub(r"(Tag: .*)-linux_(aarch64|arm64)",
                              r"\1-android_24_arm64_v8a", text)
                data = text.encode()
            entries.append((name, data))

    # dist_info : dérivé d'un FICHIER du wheel (les wheels n'ont pas d'entrée
    # de répertoire `*.dist-info/`) — sinon RECORD écrirait `None/RECORD`.
    dist_info = next((n.rsplit("/", 1)[0] for n, _ in entries
                      if n.endswith(".dist-info/METADATA")), None)
    if dist_info is None:
        raise SystemExit("wheel sans *.dist-info/METADATA : " + whl)

    # RECORD : hash sha256 de chaque fichier (sauf RECORD lui-même), chemin final.
    rec = []
    for name, data in entries:
        if name.endswith("RECORD"):
            continue
        h = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        rec.append(f"{name},sha256={h},{len(data)}")
    rec.append(f"{dist_info}/RECORD,,")
    rec_data = ("\n".join(rec) + "\n").encode()

    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries:
            z.writestr(name, rec_data if name.endswith("RECORD") else data)
    shutil.move(tmp, new_whl)
    if new_whl != whl:
        os.remove(whl)
    print(new_whl)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
