#!/usr/bin/env python3
"""Build dist/typingCoachAT-26.1.nvda-addon (a plain zip of addon/).

Pure Python standard library; works on Windows, macOS and Linux:
    python build_addon.py
"""
import os
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "addon")
OUT_DIR = os.path.join(ROOT, "dist")
OUT = os.path.join(OUT_DIR, "typingCoachAT-26.1.nvda-addon")


def iter_files():
    for dirpath, dirnames, filenames in os.walk(SRC):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        for name in filenames:
            if name.endswith(".pyc"):
                continue
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, SRC).replace(os.sep, "/")
            yield full, rel


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    files = sorted(iter_files(), key=lambda item: item[1])
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zf:
        for full, rel in files:
            zf.write(full, rel)
    print("built " + OUT)


if __name__ == "__main__":
    main()
