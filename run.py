#!/usr/bin/env python3
"""
Un solo comando: servidor Logan + túnel trycloudflare.
Muestra la URL para Meta y el token del .env. Ctrl+C detiene ambos.
"""

from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com", re.IGNORECASE)


def find_cloudflared() -> str | None:
    w = shutil.which("cloudflared")
    if w:
        return w
    la = os.environ.get("LOCALAPPDATA", "")
    pattern = os.path.join(la, "Microsoft", "WinGet", "Packages", "Cloudflare.cloudflared*", "cloudflared.exe")
    matches = glob.glob(pattern)
    return matches[0] if matches else None


def read_verify_token() -> str:
    try:
        from dotenv import dotenv_values
    except ImportError:
        return "(sin python-dotenv)"
    env = dotenv_values(ROOT / ".env")
    t = (env.get("WHATSAPP_VERIFY_TOKEN") or "").strip()
    return t if t else "(vacío: edita WHATSAPP_VERIFY_TOKEN en .env)"


def main() -> None:
    os.chdir(ROOT)
    cf_bin = find_cloudflared()
    if not cf_bin:
        print("No encuentro cloudflared. Instala: winget install Cloudflare.cloudflared", file=sys.stderr)
        sys.exit(1)

    token = read_verify_token()
    print("=" * 64)
    print("  Logan – servidor + túnel (una sola ventana)")
    print("  Ctrl+C detiene túnel y servidor.")
    print("=" * 64)

    uv = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(ROOT),
    )
    time.sleep(2)
    if uv.poll() is not None:
        print("Uvicorn no arrancó (¿puerto 8000 ocupado?). Cierra otras ventanas de Logan.", file=sys.stderr)
        sys.exit(1)

    cf = subprocess.Popen(
        [cf_bin, "tunnel", "--url", "http://127.0.0.1:8000"],
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    meta_banner_printed = False

    def stop_all() -> None:
        cf.terminate()
        uv.terminate()
        try:
            cf.wait(timeout=5)
        except subprocess.TimeoutExpired:
            cf.kill()
        try:
            uv.wait(timeout=5)
        except subprocess.TimeoutExpired:
            uv.kill()

    try:
        assert cf.stdout is not None
        for line in cf.stdout:
            sys.stdout.write(line)
            sys.stdout.flush()
            if not meta_banner_printed and (m := URL_RE.search(line)):
                url = m.group(0)
                meta_banner_printed = True
                print("\n" + "=" * 64)
                print("  META – Callback URL (pegar tal cual):")
                print(f"    {url}")
                print("  META – Token de verificación (solo el valor, o línea .env):")
                print(f"    {token}")
                print("=" * 64 + "\n")
    except KeyboardInterrupt:
        print("\nCerrando…", file=sys.stderr)
    finally:
        stop_all()


if __name__ == "__main__":
    main()
